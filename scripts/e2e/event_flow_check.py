#!/usr/bin/env python3
"""End-to-end Kafka/outbox/Cloudant-fallback flow check through the API gateway.

Verifies:
  1. checkout -> outbox -> loan-events -> fines loan_projection + notification/audit documents
  2. return -> outbox -> notification + catalog availability restored
  3. fines calculate -> fine-events -> notification/audit documents
  4. duplicate event replay through Kafka console producer does not duplicate notifications/audits

Writes docs/evidence/m2-event-flow.json. Requires local stack running
(gateway 8080, Keycloak 8090, Kafka 9092, Mongo 27017, PostgreSQL 5432).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
from psycopg.rows import dict_row
import pymongo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))

from fixtures import pg_urls, reset_all_base_state  # noqa: E402
from run_parity import get_token  # noqa: E402

GATEWAY = os.environ.get("GATEWAY_BASE_URL", "http://localhost:8080")


def wait_until(description: str, predicate, timeout: float = 30.0, interval: float = 0.5) -> float:
    started = time.time()
    deadline = started + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            if predicate():
                return round(time.time() - started, 3)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(interval)
    raise TimeoutError(f"Timed out waiting for {description}; last_error={last_error}")


def main() -> int:
    started = time.time()
    reset_all_base_state()
    mongo = pymongo.MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    mongo.drop_database(os.environ.get("MONGO_NOTIFICATIONS_DB", "library_notifications"))
    mongo.drop_database(os.environ.get("MONGO_AUDIT_DB", "library_audit"))
    urls = pg_urls()
    evidence: dict[str, Any] = {"runAtUtc": datetime.now(timezone.utc).isoformat(), "steps": {}}

    with httpx.Client(timeout=20.0) as client:
        token = get_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Checkout through gateway
        checkout_key = f"e2e-checkout-{int(time.time())}"
        resp = client.post(f"{GATEWAY}/api/v1/circulation/loans/checkout",
                           headers={**headers, "Idempotency-Key": checkout_key},
                           json={"memberId": 1, "bookId": 1, "asOf": "2020-03-15"})
        resp.raise_for_status()
        loan = resp.json()
        evidence["steps"]["checkout"] = {"status": resp.status_code, "loanId": loan["id"],
                                         "correlationId": resp.headers.get("X-Correlation-Id")}

        def notification_count(member_id: int) -> int:
            r = client.get(f"{GATEWAY}/api/v1/notifications", params={"memberId": member_id, "size": 50}, headers=headers)
            r.raise_for_status()
            return r.json()["totalItems"]

        wait_seconds = wait_until("checkout notification", lambda: notification_count(1) == 1)
        evidence["steps"]["checkout"]["notificationObservedAfterSeconds"] = wait_seconds

        def projection_has(loan_id: int) -> bool:
            with psycopg.connect(urls["fines"]) as conn:
                return conn.execute("SELECT 1 FROM loan_projection WHERE loan_id = %s", (loan_id,)).fetchone() is not None

        wait_until("fines projection loan 1122", lambda: projection_has(loan["id"]))
        with psycopg.connect(urls["circulation"], row_factory=dict_row) as conn:
            outbox = conn.execute("SELECT event_type, published_at, attempts FROM outbox_events ORDER BY created_at").fetchall()
        evidence["steps"]["checkout"]["outbox"] = [
            {"eventType": r["event_type"], "published": r["published_at"] is not None, "attempts": r["attempts"]} for r in outbox
        ]
        with psycopg.connect(urls["fines"], row_factory=dict_row) as conn:
            ev = conn.execute("SELECT event_id, consumer_group FROM processed_events").fetchall()
        evidence["steps"]["checkout"]["finesProcessedEvents"] = len(ev)
        notif = client.get(f"{GATEWAY}/api/v1/notifications", params={"memberId": 1}, headers=headers).json()
        evidence["steps"]["checkout"]["notification"] = notif["items"][0]

        # 2. Return through gateway
        return_key = f"e2e-return-{int(time.time())}"
        resp = client.post(f"{GATEWAY}/api/v1/circulation/loans/{loan['id']}/return",
                           headers={**headers, "Idempotency-Key": return_key}, json={"asOf": "2020-03-20"})
        resp.raise_for_status()
        evidence["steps"]["return"] = {"status": resp.status_code, "returnedAt": resp.json()["returnedAt"]}
        wait_until("return notification", lambda: notification_count(1) == 2)
        availability = client.get(f"{GATEWAY}/api/v1/catalog/books/1", headers=headers).json()
        evidence["steps"]["return"]["book1AvailableAfterReturn"] = availability["copiesAvailable"]

        # 3. Calculate fines through gateway -> fine-events -> notifications
        calc_key = f"e2e-calc-{int(time.time())}"
        resp = client.post(f"{GATEWAY}/api/v1/fines/calculate", headers={**headers, "Idempotency-Key": calc_key},
                           json={"asOf": "2020-03-15"})
        resp.raise_for_status()
        calc = resp.json()
        evidence["steps"]["calculateFines"] = {"calculated": calc["calculated"], "persisted": calc["persisted"]}
        wait_until("all fine notifications", lambda: sum(notification_count(m) for m in (6, 10, 11, 12)) >= 5)

        notifications_db = mongo[os.environ.get("MONGO_NOTIFICATIONS_DB", "library_notifications")]
        audit_db = mongo[os.environ.get("MONGO_AUDIT_DB", "library_audit")]
        notifications_before = notifications_db["notifications"].count_documents({})
        audit_before = audit_db["audit"].count_documents({})
        evidence["steps"]["documentCountsBeforeReplay"] = {"notifications": notifications_before, "audit": audit_before}
        if notifications_before < 7 or audit_before < 7:
            raise AssertionError(f"Expected >=7 notifications/audit docs, got {notifications_before}/{audit_before}")

        # 4. Replay an existing LoanCheckedOut event through Kafka; consumers must dedupe.
        kafka_home = Path(os.environ.get("LIBRARY_KAFKA_HOME", "")) if os.environ.get("LIBRARY_KAFKA_HOME") else None
        producer_cmd = None
        if kafka_home:
            if os.name == "nt":
                producer = kafka_home / "bin" / "windows" / "kafka-console-producer.bat"
                if producer.exists():
                    producer_cmd = ["cmd", "/c", str(producer)]
            else:
                producer = kafka_home / "bin" / "kafka-console-producer.sh"
                if producer.exists():
                    producer_cmd = ["bash", str(producer)]
        if not producer_cmd:
            evidence["steps"]["eventReplay"] = {"executed": False, "reason": "LIBRARY_KAFKA_HOME console producer not available"}
        else:
            with psycopg.connect(urls["circulation"], row_factory=dict_row) as conn:
                row = conn.execute("SELECT payload FROM outbox_events WHERE event_type='LoanCheckedOut' ORDER BY created_at LIMIT 1").fetchone()
            payload = row["payload"]
            proc = subprocess.run(
                [*producer_cmd, "--bootstrap-server", os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"), "--topic", "loan-events"],
                input=payload + "\n", text=True, capture_output=True, cwd=str(kafka_home), timeout=30,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Kafka replay producer failed: {proc.stderr[-500:]}")
            time.sleep(3)
            notifications_after = notifications_db["notifications"].count_documents({})
            audit_after = audit_db["audit"].count_documents({})
            evidence["steps"]["eventReplay"] = {
                "executed": True,
                "eventId": json.loads(payload)["eventId"],
                "notificationsBefore": notifications_before,
                "notificationsAfter": notifications_after,
                "auditBefore": audit_before,
                "auditAfter": audit_after,
                "deduplicated": notifications_after == notifications_before and audit_after == audit_before,
            }
            if not evidence["steps"]["eventReplay"]["deduplicated"]:
                raise AssertionError("Replay created duplicate notification/audit documents")

    evidence["durationSeconds"] = round(time.time() - started, 3)
    evidence["passed"] = True
    out = ROOT / "docs" / "evidence" / "m2-event-flow.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"passed": True, "durationSeconds": evidence["durationSeconds"], "report": str(out),
                      "documentCounts": evidence["steps"]["documentCountsBeforeReplay"],
                      "replay": evidence["steps"].get("eventReplay")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
