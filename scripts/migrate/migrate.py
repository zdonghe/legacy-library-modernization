#!/usr/bin/env python3
"""Idempotent legacy -> modern data migration with checksum reconciliation.

Sources: legacy_db (books, members, loans, fines, legacy_audit)
Targets:
  catalog_db.books
  circulation_db.members, circulation_db.loans
  fines_db.loan_projection, fines_db.fines
  MongoDB library_audit.audit (local fallback) or IBM Cloudant library_audit
  documents when DOCUMENT_STORE_MODE=cloudant and credentials/URL are set.

The script only upserts; it never drops or truncates data. Re-running it leaves
row counts and business-column checksums unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))

from fixtures import pg_urls, read_legacy, reset_legacy_db  # noqa: E402


def _norm(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def canonical_row(row: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    return {k: _norm(row.get(k)) for k in keys}


def checksum(rows: list[dict[str, Any]], keys: list[str], id_key: str) -> str:
    ordered = sorted((canonical_row(r, keys) for r in rows), key=lambda r: str(r.get(id_key)))
    lines = [json.dumps(r, sort_keys=True, separators=(",", ":")) for r in ordered]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def compare_table(name: str, source: list[dict[str, Any]], target: list[dict[str, Any]],
                  keys: list[str], id_keys: list[str]) -> dict[str, Any]:
    def row_id(row: dict[str, Any]) -> str:
        return "|".join(str(_norm(row.get(k))) for k in id_keys)

    def normalized(row: dict[str, Any]) -> dict[str, Any]:
        return {k: _norm(row.get(k)) for k in keys}

    src_map = {row_id(r): normalized(r) for r in source}
    tgt_map = {row_id(r): normalized(r) for r in target}
    missing = sorted(set(src_map) - set(tgt_map))
    extra = sorted(set(tgt_map) - set(src_map))
    mismatches = []
    for key in sorted(set(src_map) & set(tgt_map)):
        if src_map[key] != tgt_map[key]:
            mismatches.append({"id": key, "source": src_map[key], "target": tgt_map[key]})
    src_checksum = checksum(source, keys, id_keys[0])
    tgt_checksum = checksum(target, keys, id_keys[0])
    return {
        "name": name,
        "sourceCount": len(source),
        "targetCount": len(target),
        "countMatch": len(source) == len(target),
        "sourceChecksum": src_checksum,
        "targetChecksum": tgt_checksum,
        "checksumMatch": src_checksum == tgt_checksum,
        "missingIds": missing[:20],
        "extraIds": extra[:20],
        "missingCount": len(missing),
        "extraCount": len(extra),
        "sampleMismatches": mismatches[:5],
        "mismatchCount": len(mismatches),
        "matched": not missing and not extra and not mismatches and src_checksum == tgt_checksum,
    }


BOOK_KEYS = ["book_id", "isbn", "title", "author", "published_year", "copies_total", "copies_available"]
MEMBER_KEYS = ["member_id", "full_name", "email", "status", "joined_on"]
LOAN_KEYS = ["loan_id", "member_id", "book_id", "book_title", "checked_out_at", "due_at", "returned_at", "renewal_count", "status"]
FINE_KEYS = ["loan_id", "member_id", "book_id", "days_overdue", "fine_cents", "as_of_date"]
AUDIT_KEYS = ["audit_id", "event_type", "entity_id", "member_id", "message", "created_at"]


def upsert_postgres(urls: dict[str, str], src: dict[str, list[dict[str, Any]]]) -> None:
    with psycopg.connect(urls["catalog"], autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO books (book_id, isbn, title, author, published_year, copies_total, copies_available) "
                "VALUES (%(book_id)s, %(isbn)s, %(title)s, %(author)s, %(published_year)s, %(copies_total)s, %(copies_available)s) "
                "ON CONFLICT (book_id) DO UPDATE SET isbn=EXCLUDED.isbn, title=EXCLUDED.title, author=EXCLUDED.author, "
                "published_year=EXCLUDED.published_year, copies_total=EXCLUDED.copies_total, copies_available=EXCLUDED.copies_available",
                src["books"],
            )
        conn.commit()
    with psycopg.connect(urls["circulation"], autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO members (member_id, full_name, email, status, joined_on) "
                "VALUES (%(member_id)s, %(full_name)s, %(email)s, %(status)s, %(joined_on)s) "
                "ON CONFLICT (member_id) DO UPDATE SET full_name=EXCLUDED.full_name, email=EXCLUDED.email, "
                "status=EXCLUDED.status, joined_on=EXCLUDED.joined_on",
                src["members"],
            )
            cur.executemany(
                "INSERT INTO loans (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) "
                "VALUES (%(loan_id)s, %(member_id)s, %(book_id)s, %(book_title)s, %(checked_out_at)s, %(due_at)s, "
                "%(returned_at)s, %(renewal_count)s, %(status)s) "
                "ON CONFLICT (loan_id) DO UPDATE SET member_id=EXCLUDED.member_id, book_id=EXCLUDED.book_id, "
                "book_title=EXCLUDED.book_title, checked_out_at=EXCLUDED.checked_out_at, due_at=EXCLUDED.due_at, "
                "returned_at=EXCLUDED.returned_at, renewal_count=EXCLUDED.renewal_count, status=EXCLUDED.status",
                src["loans"],
            )
        max_loan = max((l["loan_id"] for l in src["loans"]), default=1000)
        conn.execute("SELECT setval('loan_id_seq', GREATEST((SELECT COALESCE(MAX(loan_id), 0) + 1 FROM loans), %s), false)",
                     (max_loan + 1,))
        conn.commit()
    with psycopg.connect(urls["fines"], autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO loan_projection (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) "
                "VALUES (%(loan_id)s, %(member_id)s, %(book_id)s, %(book_title)s, %(checked_out_at)s, %(due_at)s, "
                "%(returned_at)s, %(renewal_count)s, %(status)s) "
                "ON CONFLICT (loan_id) DO UPDATE SET member_id=EXCLUDED.member_id, book_id=EXCLUDED.book_id, "
                "book_title=EXCLUDED.book_title, checked_out_at=EXCLUDED.checked_out_at, due_at=EXCLUDED.due_at, "
                "returned_at=EXCLUDED.returned_at, renewal_count=EXCLUDED.renewal_count, status=EXCLUDED.status",
                src["loans"],
            )
            cur.executemany(
                "INSERT INTO fines (loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date) "
                "VALUES (%(loan_id)s, %(member_id)s, %(book_id)s, %(days_overdue)s, %(fine_cents)s, %(as_of_date)s) "
                "ON CONFLICT (loan_id, as_of_date) DO UPDATE SET member_id=EXCLUDED.member_id, book_id=EXCLUDED.book_id, "
                "days_overdue=EXCLUDED.days_overdue, fine_cents=EXCLUDED.fine_cents",
                src["fines"],
            )
        conn.commit()


def audit_docs(src: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    docs = []
    for row in src["audit"]:
        docs.append({
            "audit_id": row["audit_id"],
            "doc_id": f"legacy-audit-{row['audit_id']}",
            "type": "audit",
            "eventId": f"legacy-audit-{row['audit_id']}",
            "eventType": row["event_type"],
            "entityId": row["entity_id"],
            "memberId": row["member_id"],
            "message": row["message"],
            "createdAt": _norm(row["created_at"]),
            "correlationId": None,
        })
    return docs


def export_audit_mongo(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from pymongo import MongoClient

    client = MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    coll = client[os.environ.get("MONGO_AUDIT_DB", "library_audit")]["audit"]
    for doc in docs:
        mongo_doc = {
            "_id": doc["doc_id"],
            "_rev": "1-cloudant",
            "type": "audit",
            "eventId": doc["eventId"],
            "eventType": doc["eventType"],
            "memberId": doc["memberId"],
            "entityId": doc["entityId"],
            "message": doc["message"],
            "createdAt": doc["createdAt"],
            "correlationId": doc["correlationId"],
        }
        coll.update_one({"_id": doc["doc_id"]}, {"$setOnInsert": mongo_doc}, upsert=True)
    stored = list(coll.find({"_id": {"$regex": "^legacy-audit-"}}))
    return [{
        "audit_id": int(d["_id"].replace("legacy-audit-", "")),
        "event_type": d.get("eventType"),
        "entity_id": d.get("entityId"),
        "member_id": d.get("memberId"),
        "message": d.get("message"),
        "created_at": d.get("createdAt"),
    } for d in stored]


def export_audit_cloudant(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import httpx

    base = os.environ.get("CLOUDANT_URL", "").rstrip("/")
    if not base:
        raise RuntimeError("CLOUDANT_URL is required when DOCUMENT_STORE_MODE=cloudant")
    token = os.environ.get("CLOUDANT_BEARER_TOKEN", "")
    headers = {"Authorization": os.environ.get("CLOUDANT_AUTH_HEADER") or f"Bearer {token}"}
    db = os.environ.get("CLOUDANT_AUDIT_DB", "library_audit")
    with httpx.Client(base_url=base, headers=headers, timeout=20.0) as client:
        for doc in docs:
            body = {
                "_id": doc["doc_id"], "type": "audit", "eventId": doc["eventId"], "eventType": doc["eventType"],
                "memberId": doc["memberId"], "entityId": doc["entityId"], "message": doc["message"],
                "createdAt": doc["createdAt"], "correlationId": doc["correlationId"],
            }
            resp = client.put(f"/{db}/{doc['doc_id']}", json=body)
            if resp.status_code not in (201, 202, 409):
                resp.raise_for_status()
        all_docs = client.get(f"/{db}/_all_docs", params={"include_docs": "true"}).json()
        results = []
        for row in all_docs.get("rows", []):
            d = row.get("doc", {})
            if str(d.get("_id", "")).startswith("legacy-audit-") and d.get("type") == "audit":
                results.append({
                    "audit_id": int(d["_id"].replace("legacy-audit-", "")),
                    "event_type": d.get("eventType"), "entity_id": d.get("entityId"),
                    "member_id": d.get("memberId"), "message": d.get("message"), "created_at": d.get("createdAt"),
                })
        return results


def read_targets(urls: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    with psycopg.connect(urls["catalog"], row_factory=dict_row) as conn:
        books = conn.execute("SELECT book_id, isbn, title, author, published_year, copies_total, copies_available FROM books ORDER BY book_id").fetchall()
    with psycopg.connect(urls["circulation"], row_factory=dict_row) as conn:
        members = conn.execute("SELECT member_id, full_name, email, status, joined_on FROM members ORDER BY member_id").fetchall()
        loans = conn.execute(
            "SELECT loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status FROM loans ORDER BY loan_id"
        ).fetchall()
    with psycopg.connect(urls["fines"], row_factory=dict_row) as conn:
        projection = conn.execute(
            "SELECT loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status FROM loan_projection ORDER BY loan_id"
        ).fetchall()
        fines = conn.execute(
            "SELECT loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date FROM fines ORDER BY as_of_date, loan_id"
        ).fetchall()
    return {"books": books, "members": members, "loans": loans, "projection": projection, "fines": fines}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(ROOT / "docs" / "evidence" / "data-reconciliation.json"))
    parser.add_argument("--reset-legacy", action="store_true",
                        help="Reset legacy_db to its deterministic base seed before migrating (test runs only).")
    args = parser.parse_args()
    urls = pg_urls()
    if args.reset_legacy:
        reset_legacy_db(urls["legacy"])
    src = read_legacy(urls["legacy"])
    upsert_postgres(urls, src)
    docs = audit_docs(src)
    mode = os.environ.get("DOCUMENT_STORE_MODE", "mongo").lower()
    if mode == "cloudant":
        stored_audit = export_audit_cloudant(docs)
    else:
        stored_audit = export_audit_mongo(docs)
    tgt = read_targets(urls)
    tables = [
        compare_table("catalog_db.books", src["books"], tgt["books"], BOOK_KEYS, ["book_id"]),
        compare_table("circulation_db.members", src["members"], tgt["members"], MEMBER_KEYS, ["member_id"]),
        compare_table("circulation_db.loans", src["loans"], tgt["loans"], LOAN_KEYS, ["loan_id"]),
        compare_table("fines_db.loan_projection", src["loans"], tgt["projection"], LOAN_KEYS, ["loan_id"]),
        compare_table("fines_db.fines", src["fines"], tgt["fines"], FINE_KEYS, ["loan_id", "as_of_date"]),
        compare_table("library_audit.audit (documents)", src["audit"], stored_audit, AUDIT_KEYS, ["audit_id"]),
    ]
    report = {
        "generatedBy": "scripts/migrate/migrate.py",
        "documentStoreMode": mode,
        "tables": tables,
        "allMatched": all(t["matched"] for t in tables),
        "totalMismatches": sum(t["mismatchCount"] + t["missingCount"] + t["extraCount"] for t in tables),
        "rowsMigrated": {
            "books": len(src["books"]), "members": len(src["members"]), "loans": len(src["loans"]),
            "loan_projection": len(src["loans"]), "fines": len(src["fines"]), "auditDocuments": len(src["audit"]),
        },
    }
    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "report": str(out),
        "allMatched": report["allMatched"],
        "totalMismatches": report["totalMismatches"],
        "rowsMigrated": report["rowsMigrated"],
        "checksums": {t["name"]: t["sourceChecksum"] for t in tables},
    }, indent=2))
    return 0 if report["allMatched"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
