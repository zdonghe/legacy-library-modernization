#!/usr/bin/env python3
"""Resets backend state to the deterministic base seed before E2E tests.

Resets legacy_db + modern service DBs and drops local notification/audit Mongo
databases. Does not restart Kafka; existing events are already consumed by
running consumers before reset.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pymongo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
from fixtures import reset_all_base_state  # noqa: E402


def main() -> int:
    counts = reset_all_base_state()
    mongo = pymongo.MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    mongo.drop_database(os.environ.get("MONGO_NOTIFICATIONS_DB", "library_notifications"))
    mongo.drop_database(os.environ.get("MONGO_AUDIT_DB", "library_audit"))
    try:
        import psycopg

        with psycopg.connect(os.environ.get("AI_DB_URL", "postgresql://postgres@localhost:5432/ai_db"), autocommit=True) as conn:
            conn.execute("TRUNCATE TABLE ai_artifacts")
    except Exception:
        pass
    print(counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
