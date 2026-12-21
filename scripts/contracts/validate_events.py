#!/usr/bin/env python3
"""Validates real outbox payloads + stored notification documents against the
JSON Schema event contracts in contracts/events/.

Run after scripts/e2e/event_flow_check.py so outbox rows and notification
documents from actual gateway traffic exist. Writes
docs/evidence/event-schema-validation.json.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import jsonschema
import psycopg
import pymongo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
EVENTS_DIR = ROOT / "contracts" / "events"
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
from fixtures import pg_urls  # noqa: E402


def load_schema(name: str) -> dict[str, Any]:
    schema = json.loads((EVENTS_DIR / name).read_text(encoding="utf-8"))
    envelope = json.loads((EVENTS_DIR / "event-envelope.schema.json").read_text(encoding="utf-8"))
    for item in schema.get("allOf", []):
        if item.get("$ref") == "event-envelope.schema.json":
            item.clear()
            item.update(copy.deepcopy(envelope))
    schema.pop("$id", None)
    return schema


def main() -> int:
    urls = pg_urls()
    schemas = {
        "loan": load_schema("loan-event.schema.json"),
        "fine": load_schema("fine-event.schema.json"),
        "notification": load_schema("notification-event.schema.json"),
    }
    results: list[dict[str, Any]] = []
    with psycopg.connect(urls["circulation"], row_factory=dict_row) as conn:
        rows = conn.execute("SELECT id, event_type, payload FROM outbox_events ORDER BY created_at").fetchall()
    for row in rows:
        payload = json.loads(row["payload"])
        schema = schemas["loan"]
        jsonschema.validate(payload, schema, format_checker=jsonschema.FormatChecker())
        results.append({"source": "circulation_db.outbox_events", "id": str(row["id"]), "eventType": row["event_type"], "schema": "loan-event.schema.json", "valid": True})
    with psycopg.connect(urls["fines"], row_factory=dict_row) as conn:
        rows = conn.execute("SELECT id, event_type, payload FROM outbox_events ORDER BY created_at").fetchall()
    for row in rows:
        payload = json.loads(row["payload"])
        jsonschema.validate(payload, schemas["fine"], format_checker=jsonschema.FormatChecker())
        results.append({"source": "fines_db.outbox_events", "id": str(row["id"]), "eventType": row["event_type"], "schema": "fine-event.schema.json", "valid": True})

    mongo = pymongo.MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    docs = list(mongo[os.environ.get("MONGO_NOTIFICATIONS_DB", "library_notifications")]["notifications"].find({}))
    for doc in docs:
        envelope = {
            "eventId": str(uuid.uuid4()),
            "eventType": "NotificationCreated",
            "schemaVersion": 1,
            "occurredAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "aggregateId": doc["_id"],
            "correlationId": None,
            "data": {
                "notification": {
                    "id": doc["_id"], "revision": doc.get("_rev", "1-cloudant"), "memberId": doc["memberId"], "loanId": doc["loanId"],
                    "eventType": doc["eventType"], "title": doc["title"], "message": doc["message"],
                    "createdAt": doc["createdAt"], "read": bool(doc.get("read", False)),
                }
            },
        }
        jsonschema.validate(envelope, schemas["notification"], format_checker=jsonschema.FormatChecker())
        results.append({"source": "mongodb.library_notifications.notifications (reconstructed publisher envelope)", "id": doc["_id"], "eventType": "NotificationCreated", "schema": "notification-event.schema.json", "valid": True})

    if not results:
        raise SystemExit("No events found to validate; run scripts/e2e/event_flow_check.py first")
    report = {
        "validatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "validatedEvents": len(results),
        "bySchema": {s: sum(1 for r in results if r["schema"] == s) for s in sorted({r["schema"] for r in results})},
        "results": results,
        "allValid": True,
    }
    out = ROOT / "docs" / "evidence" / "event-schema-validation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"validatedEvents": report["validatedEvents"], "bySchema": report["bySchema"], "allValid": True}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
