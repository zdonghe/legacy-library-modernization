#!/usr/bin/env python3
"""Local resilience experiments with measured evidence:

1. Catalog service outage: gateway returns RFC 7807 503 for catalog while other
   services stay up; catalog restart restores traffic.
2. Kafka broker outage: checkout still succeeds because events are written to the
   transactional outbox; after broker restart the outbox publisher drains and the
   notification consumer catches up.

Writes docs/evidence/m3-resilience.json. Requires local stack running.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pymongo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))

from fixtures import pg_urls, reset_all_base_state  # noqa: E402
from run_parity import get_token  # noqa: E402

GATEWAY = os.environ.get("GATEWAY_BASE_URL", "http://localhost:8080")
STACK = [sys.executable, str(ROOT / "scripts" / "dev" / "stack.py")]
PID_FILE = ROOT / "runtime" / "pids.json"


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True)
    else:
        os.kill(pid, 15)


def listener_pid(port: int) -> int | None:
    if os.name == "nt":
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess"],
            text=True,
        ).strip()
        return int(out) if out.isdigit() else None
    return None


def wait_until(description: str, predicate, timeout: float = 60.0, interval: float = 0.5) -> float:
    start = time.time()
    while time.time() - start < timeout:
        if predicate():
            return round(time.time() - start, 3)
        time.sleep(interval)
    raise TimeoutError(f"Timed out waiting for {description}")


def run_stack(*args: str) -> None:
    env = os.environ.copy()
    proc = subprocess.run(STACK + list(args), cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"stack.py {' '.join(args)} failed: {proc.stdout[-800:]} {proc.stderr[-800:]}")


def main() -> int:
    started = time.time()
    evidence: dict[str, Any] = {"runAtUtc": datetime.now(timezone.utc).isoformat(), "tests": {}}
    with httpx.Client(timeout=20.0) as client:
        token = get_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        # --- 1. Catalog outage ------------------------------------------------
        pids = json.loads(PID_FILE.read_text(encoding="utf-8"))
        catalog_pid = int(pids["catalog-service"])
        kill_tree(catalog_pid)
        down_wait = wait_until("catalog port closed", lambda: not port_open(8081), timeout=20)
        outage_response = client.get(f"{GATEWAY}/api/v1/catalog/books?q=Modernization&field=title", headers=headers)
        try:
            outage_body = outage_response.json()
        except ValueError:
            outage_body = {"raw": outage_response.text[:300]}
        restart_started = time.time()
        run_stack("start-services")
        recovery_health = wait_until("catalog health", lambda: _health_ok(client, "http://localhost:8081/actuator/health"), timeout=90)
        recovered = client.get(f"{GATEWAY}/api/v1/catalog/books?q=Modernization&field=title", headers=headers)
        restart_total = round(time.time() - restart_started, 3)
        evidence["tests"]["catalogOutage"] = {
            "killedPid": catalog_pid,
            "portClosedAfterSeconds": down_wait,
            "gatewayStatusDuringOutage": outage_response.status_code,
            "gatewayProblemCodeDuringOutage": outage_body.get("code"),
            "gatewayProblemContentType": outage_response.headers.get("content-type"),
            "catalogRestartAndRecoverySeconds": restart_total,
            "gatewayStatusAfterRecovery": recovered.status_code,
            "passed": outage_response.status_code == 503 and outage_body.get("code") == "UPSTREAM_UNAVAILABLE" and recovered.status_code == 200,
        }

        # --- 2. Kafka broker outage ------------------------------------------
        reset_all_base_state()
        mongo = pymongo.MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
        mongo.drop_database(os.environ.get("MONGO_NOTIFICATIONS_DB", "library_notifications"))
        mongo.drop_database(os.environ.get("MONGO_AUDIT_DB", "library_audit"))
        kafka_pid = listener_pid(9092)
        if kafka_pid is None:
            raise RuntimeError("Could not find Kafka listener PID on port 9092")
        kill_tree(kafka_pid)
        kafka_down = wait_until("kafka port closed", lambda: not port_open(9092), timeout=30)
        time.sleep(2)
        checkout_key = f"resilience-kafka-{int(time.time())}"
        checkout = client.post(
            f"{GATEWAY}/api/v1/circulation/loans/checkout",
            headers={**headers, "Idempotency-Key": checkout_key},
            json={"memberId": 1, "bookId": 1, "asOf": "2020-03-15"},
        )
        loan_id = checkout.json().get("id") if checkout.status_code == 201 else None

        def outbox_rows() -> list[dict[str, Any]]:
            with psycopg.connect(pg_urls()["circulation"], row_factory=dict_row) as conn:
                return conn.execute(
                    "SELECT event_type, published_at, attempts FROM outbox_events WHERE aggregate_id = %s ORDER BY created_at",
                    (str(loan_id),),
                ).fetchall()

        wait_until("outbox row visible", lambda: len(outbox_rows()) >= 1, timeout=10)
        time.sleep(2)
        unpublished_during_outage = [
            {"eventType": r["event_type"], "published": r["published_at"] is not None, "attempts": r["attempts"]}
            for r in outbox_rows()
        ]
        kafka_restart_started = time.time()
        run_stack("start-infra")
        drain_seconds = wait_until(
            "outbox published and notification consumed",
            lambda: all(r["published_at"] is not None for r in outbox_rows()) and _notification_count(client, headers, 1) >= 1,
            timeout=90,
        )
        kafka_restart_total = round(time.time() - kafka_restart_started, 3)
        evidence["tests"]["kafkaOutage"] = {
            "killedPid": kafka_pid,
            "kafkaDownAfterSeconds": kafka_down,
            "checkoutStatusDuringKafkaOutage": checkout.status_code,
            "loanId": loan_id,
            "outboxDuringOutage": unpublished_during_outage,
            "kafkaRestartAndDrainSeconds": kafka_restart_total,
            "outboxAfterRecovery": [
                {"eventType": r["event_type"], "published": r["published_at"] is not None, "attempts": r["attempts"]}
                for r in outbox_rows()
            ],
            "notificationsForMember1AfterRecovery": _notification_count(client, headers, 1),
            "passed": checkout.status_code == 201 and any(not r["published"] for r in unpublished_during_outage)
                      and all(r["published_at"] is not None for r in outbox_rows()) and _notification_count(client, headers, 1) >= 1,
        }

    evidence["durationSeconds"] = round(time.time() - started, 3)
    evidence["passed"] = all(t["passed"] for t in evidence["tests"].values())
    evidence["command"] = "python scripts/resilience/run_resilience.py"
    out = ROOT / "docs" / "evidence" / "m3-resilience.json"
    out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"passed": evidence["passed"], "durationSeconds": evidence["durationSeconds"],
                      "catalogOutage": evidence["tests"]["catalogOutage"],
                      "kafkaOutage": {k: v for k, v in evidence["tests"]["kafkaOutage"].items() if k != "outboxAfterRecovery"}}, indent=2))
    return 0 if evidence["passed"] else 1


def _health_ok(client: httpx.Client, url: str) -> bool:
    try:
        return client.get(url, timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


def _notification_count(client: httpx.Client, headers: dict[str, str], member_id: int) -> int:
    try:
        r = client.get(f"{GATEWAY}/api/v1/notifications", params={"memberId": member_id, "size": 50}, headers=headers)
        return r.json().get("totalItems", 0) if r.status_code == 200 else 0
    except Exception:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
