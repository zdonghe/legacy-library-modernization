#!/usr/bin/env python3
"""Database reset / fixture helpers for parity runs and migration tests.

All data is fictional and derived from legacy/db/02_seed.sql.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]


def pg_urls() -> dict[str, str]:
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    user = os.environ.get("POSTGRES_USER", "postgres")
    password = os.environ.get("POSTGRES_PASSWORD", "")
    auth = f"{user}:{password}@" if password else f"{user}@"
    base = f"postgresql://{auth}{host}:{port}"
    return {
        "legacy": os.environ.get("LEGACY_DATABASE_URL", f"{base}/legacy_db"),
        "catalog": os.environ.get("CATALOG_DATABASE_URL", f"{base}/catalog_db"),
        "circulation": os.environ.get("CIRCULATION_DATABASE_URL", f"{base}/circulation_db"),
        "fines": os.environ.get("FINES_DATABASE_URL", f"{base}/fines_db"),
    }


def reset_legacy_db(url: str | None = None) -> None:
    url = url or pg_urls()["legacy"]
    schema = (ROOT / "legacy" / "db" / "01_schema.sql").read_text(encoding="utf-8")
    seed = (ROOT / "legacy" / "db" / "02_seed.sql").read_text(encoding="utf-8")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(schema)
        conn.execute(seed)


def read_legacy(legacy_url: str) -> dict[str, list[dict[str, Any]]]:
    with psycopg.connect(legacy_url, row_factory=dict_row) as conn:
        books = conn.execute("SELECT book_id, isbn, title, author, published_year, copies_total, copies_available FROM books ORDER BY book_id").fetchall()
        members = conn.execute("SELECT member_id, full_name, email, status, joined_on FROM members ORDER BY member_id").fetchall()
        loans = conn.execute(
            "SELECT l.loan_id, l.member_id, l.book_id, b.title AS book_title, l.checked_out_at, l.due_at, "
            "l.returned_at, l.renewal_count, l.status FROM loans l JOIN books b ON b.book_id = l.book_id ORDER BY l.loan_id"
        ).fetchall()
        fines = conn.execute(
            "SELECT loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date FROM fines ORDER BY as_of_date, loan_id"
        ).fetchall()
        audit = conn.execute(
            "SELECT audit_id, event_type, entity_id, member_id, message, created_at FROM legacy_audit ORDER BY audit_id"
        ).fetchall()
    return {"books": books, "members": members, "loans": loans, "fines": fines, "audit": audit}


def reset_modern_base_state(urls: dict[str, str] | None = None) -> dict[str, int]:
    """Truncates service DBs and copies the current legacy base state.

    Used before each parity scenario so legacy, modern services and COBOL batch
    start from the exact same deterministic state.
    """
    urls = urls or pg_urls()
    src = read_legacy(urls["legacy"])
    with psycopg.connect(urls["catalog"], autocommit=False) as conn:
        conn.execute("TRUNCATE TABLE books")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO books (book_id, isbn, title, author, published_year, copies_total, copies_available) "
                "VALUES (%(book_id)s, %(isbn)s, %(title)s, %(author)s, %(published_year)s, %(copies_total)s, %(copies_available)s)",
                src["books"],
            )
        conn.commit()
    with psycopg.connect(urls["circulation"], autocommit=False) as conn:
        conn.execute("TRUNCATE TABLE idempotency_keys, outbox_events, loans, members RESTART IDENTITY CASCADE")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO members (member_id, full_name, email, status, joined_on) "
                "VALUES (%(member_id)s, %(full_name)s, %(email)s, %(status)s, %(joined_on)s)",
                src["members"],
            )
            cur.executemany(
                "INSERT INTO loans (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) "
                "VALUES (%(loan_id)s, %(member_id)s, %(book_id)s, %(book_title)s, %(checked_out_at)s, %(due_at)s, "
                "%(returned_at)s, %(renewal_count)s, %(status)s)",
                src["loans"],
            )
        max_loan = max((l["loan_id"] for l in src["loans"]), default=1000)
        conn.execute("SELECT setval('loan_id_seq', %s, false)", (max(max_loan + 1, 1122),))
        conn.commit()
    with psycopg.connect(urls["fines"], autocommit=False) as conn:
        conn.execute("TRUNCATE TABLE idempotency_keys, outbox_events, processed_events, fines, loan_projection RESTART IDENTITY CASCADE")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO loan_projection (loan_id, member_id, book_id, book_title, checked_out_at, due_at, returned_at, renewal_count, status) "
                "VALUES (%(loan_id)s, %(member_id)s, %(book_id)s, %(book_title)s, %(checked_out_at)s, %(due_at)s, "
                "%(returned_at)s, %(renewal_count)s, %(status)s)",
                src["loans"],
            )
            cur.executemany(
                "INSERT INTO fines (loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date) "
                "VALUES (%(loan_id)s, %(member_id)s, %(book_id)s, %(days_overdue)s, %(fine_cents)s, %(as_of_date)s)",
                src["fines"],
            )
        conn.commit()
    return {"books": len(src["books"]), "members": len(src["members"]), "loans": len(src["loans"]), "fines": len(src["fines"])}


def reset_all_base_state() -> dict[str, int]:
    urls = pg_urls()
    reset_legacy_db(urls["legacy"])
    return reset_modern_base_state(urls)


if __name__ == "__main__":
    print(reset_all_base_state())
