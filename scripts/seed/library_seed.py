#!/usr/bin/env python3
"""Deterministic fictional library seed data.

All books, members, loans, fines, and audit rows are fictional and generated
from fixed rules + the canonical as-of date 2020-03-15. No real people or
institutions are represented.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

AS_OF = date(2020, 3, 15)
LOAN_PERIOD_DAYS = 14
MAX_ACTIVE_LOANS = 5
MAX_RENEWALS = 1
FINE_CENTS_PER_DAY = 50
FINE_CAP_CENTS = 2000


@dataclass(frozen=True)
class BookSeed:
    id: int
    title: str
    author: str
    isbn: str
    published_year: int
    copies_total: int


@dataclass(frozen=True)
class MemberSeed:
    id: int
    name: str
    email: str
    status: str
    joined_on: date


@dataclass
class LoanSeed:
    id: int
    member_id: int
    book_id: int
    checked_out_at: date
    due_at: date
    returned_at: date | None
    renewal_count: int
    status: str


@dataclass
class FineSeed:
    loan_id: int
    member_id: int
    book_id: int
    days_overdue: int
    fine_cents: int
    as_of_date: date


@dataclass
class LegacySeed:
    books: list[BookSeed]
    members: list[MemberSeed]
    loans: list[LoanSeed]
    fines: list[FineSeed]
    audit: list[dict[str, Any]] = field(default_factory=list)

    @property
    def active_loans(self) -> list[LoanSeed]:
        return [loan for loan in self.loans if loan.status == "ACTIVE"]


def _ean13(prefix12: str) -> str:
    digits = [int(c) for c in prefix12]
    total = sum(d if i % 2 == 0 else d * 3 for i, d in enumerate(digits))
    check = (10 - total % 10) % 10
    return prefix12 + str(check)


BOOK_SPECS: list[tuple[str, str, int, int]] = [
    ("Modernization Patterns for Library Systems", "Avery Chen", 2021, 3),
    ("Cloud Native Archival Practices", "Priya Raman", 2022, 2),
    ("The Quiet Catalog", "Morgan Ellis", 2019, 2),
    ("Data Modeling for Collections", "Avery Chen", 2020, 1),
    ("Service Design in Academic Libraries", "Jordan Patel", 2023, 4),
    ("Legacy Systems Field Guide", "Sofia Alvarez", 2018, 3),
    ("Events and Workflows in Libraries", "Noah Williams", 2022, 3),
    ("Reference Desk Reimagined", "Priya Raman", 2021, 2),
    ("Preserving Digital Newspapers", "Elena Rossi", 2017, 2),
    ("Metadata for Shared Collections", "Morgan Ellis", 2020, 2),
    ("The Reading Room Ledger", "Sofia Alvarez", 2019, 2),
    ("Scholarship in the Open", "Jordan Patel", 2022, 2),
    ("Cataloging with Confidence", "Hannah Kim", 2018, 2),
    ("Discovery Layers Explained", "Noah Williams", 2020, 2),
    ("Archival Storage Handbook", "Elena Rossi", 2021, 2),
    ("Library Data Ethics", "Avery Chen", 2023, 2),
    ("Interlibrary Loan Patterns", "Maya Thompson", 2019, 2),
    ("Serials Management Today", "Hannah Kim", 2017, 2),
    ("Reference Services by Design", "Jordan Patel", 2021, 2),
    ("Digital Preservation Playbook", "Priya Raman", 2023, 2),
    ("Collections in Transition", "Morgan Ellis", 2018, 2),
    ("The Accessible Library", "Maya Thompson", 2022, 2),
    ("Search Relevance for Archives", "Noah Williams", 2021, 2),
    ("Research Data Stewardship", "Elena Rossi", 2020, 2),
    ("Open Access Pathways", "Hannah Kim", 2023, 2),
    ("Library Service Blueprints", "Jordan Patel", 2020, 2),
    ("Records Retention Essentials", "Sofia Alvarez", 2018, 2),
    ("Community Reading Programs", "Maya Thompson", 2021, 2),
    ("Metadata Quality Metrics", "Morgan Ellis", 2022, 2),
    ("Acquisitions in Practice", "Hannah Kim", 2019, 2),
    ("The Curated Shelf", "Elena Rossi", 2018, 2),
    ("Foundations of Information Work", "Priya Raman", 2017, 2),
    ("Library Networks and Standards", "Noah Williams", 2023, 2),
    ("Digital Lending Models", "Avery Chen", 2022, 2),
    ("Reference Collections at Scale", "Sofia Alvarez", 2020, 2),
    ("The Information Literacy Toolkit", "Maya Thompson", 2019, 2),
    ("Archives for Everyone", "Jordan Patel", 2023, 2),
    ("Preservation Risk Assessment", "Elena Rossi", 2022, 2),
    ("Catalog Interfaces Explained", "Morgan Ellis", 2021, 2),
    ("The Serials Puzzle", "Hannah Kim", 2020, 2),
    ("Community Archives Handbook", "Sofia Alvarez", 2023, 2),
    ("Searching Across Collections", "Noah Williams", 2019, 2),
    ("Library Systems Capstone", "Priya Raman", 2020, 2),
    ("Data for Library Managers", "Avery Chen", 2018, 2),
    ("The Sustainable Library", "Maya Thompson", 2023, 2),
    ("Open Source in Libraries", "Jordan Patel", 2018, 2),
    ("Reading Data with Care", "Elena Rossi", 2023, 2),
    ("The Reference Interview", "Hannah Kim", 2016, 2),
    ("Collection Assessment Guide", "Morgan Ellis", 2017, 2),
    ("Library Technology Futures", "Noah Williams", 2023, 2),
]

MEMBER_NAMES = [
    "Maya Thompson", "Liam Okafor", "Sofia Martinez", "Ethan Park", "Zara Ahmed",
    "Noah Bennett", "Amara Singh", "Lucas Ferreira", "Chloe Dubois", "Owen Murphy",
    "Priya Shah", "Mateo Alvarez", "Hannah Cohen", "Elijah Brooks", "Nora Haddad",
    "Caleb Nguyen", "Leila Karimi", "Isaac Mensah", "Mila Petrova", "Jonah Reed",
    "Aisha Rahman", "Theo Laurent", "Ivy Sato", "Marcus Green", "Lina Haddad",
    "Omar Farouk", "Tessa Morgan", "Felix Bauer", "Ruby Singh", "Dylan Cho",
]


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def build_seed() -> LegacySeed:
    books: list[BookSeed] = []
    for idx, (title, author, year, copies) in enumerate(BOOK_SPECS, start=1):
        isbn = _ean13(f"978055501{idx:03d}")
        books.append(BookSeed(idx, title, author, isbn, year, copies))

    members: list[MemberSeed] = []
    for idx, name in enumerate(MEMBER_NAMES, start=1):
        email = f"member{idx:03d}@example.test"
        joined = date(2019, 9, 1) + timedelta(days=(idx - 1) * 11)
        members.append(MemberSeed(idx, name, email, "ACTIVE", joined))

    # Target active-loan counts per member (sum = 61).
    active_counts = [0, 4, 5, 2, 0, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1]
    loans: list[LoanSeed] = []
    next_id = 1001
    active_pairs: set[tuple[int, int]] = set()
    active_by_book: dict[int, int] = {book.id: 0 for book in books}
    member_active: dict[int, int] = {m.id: 0 for m in members}

    pool = list(range(8, 51))
    pool_pos = 0

    def add_loan(member_id: int, book_id: int, due_at: date, *, renewal_count: int = 0,
                 status: str = "ACTIVE", checked_out_at: date | None = None,
                 returned_at: date | None = None) -> LoanSeed:
        nonlocal next_id
        loan = LoanSeed(
            id=next_id,
            member_id=member_id,
            book_id=book_id,
            checked_out_at=checked_out_at or (due_at - timedelta(days=LOAN_PERIOD_DAYS)),
            due_at=due_at,
            returned_at=returned_at,
            renewal_count=renewal_count,
            status=status,
        )
        next_id += 1
        loans.append(loan)
        if status == "ACTIVE":
            active_pairs.add((member_id, book_id))
            active_by_book[book_id] += 1
            member_active[member_id] += 1
            assert active_by_book[book_id] <= books[book_id - 1].copies_total, (book_id, active_by_book[book_id])
        return loan

    def take_pool_book(member_id: int) -> int:
        nonlocal pool_pos
        for _ in range(len(pool)):
            book_id = pool[pool_pos % len(pool)]
            pool_pos += 1
            if (member_id, book_id) not in active_pairs and active_by_book[book_id] < books[book_id - 1].copies_total:
                return book_id
        raise RuntimeError("pool exhausted")

    def add_generic_active(member_id: int, due_at: date, renewal_count: int = 0) -> LoanSeed:
        book_id = take_pool_book(member_id)
        return add_loan(member_id, book_id, due_at, renewal_count=renewal_count)

    # Member 4: two active loans on books 6 and 7 (both still have available copies).
    add_loan(4, 6, date(2020, 3, 29), renewal_count=0, checked_out_at=date(2020, 3, 15))
    add_loan(4, 7, date(2020, 3, 28), renewal_count=0, checked_out_at=date(2020, 3, 14))

    # Member 6: one overdue (10 days as of 2020-03-15) + one future loan.
    add_loan(6, take_pool_book(6), date(2020, 3, 5), renewal_count=0, checked_out_at=date(2020, 2, 20))
    add_generic_active(6, date(2020, 3, 28), 0)

    # Member 7: loan due 2020-03-25, renew count 0 -> renewable.
    add_generic_active(7, date(2020, 3, 25), 0)
    add_generic_active(7, date(2020, 3, 29), 0)

    # Member 8: loan due 2020-03-25 with renewal_count=1 -> renewal limit reached.
    add_generic_active(8, date(2020, 3, 25), 1)
    add_generic_active(8, date(2020, 3, 27), 0)

    # Member 9: due exactly on as-of date (2020-03-15) -> not overdue, renewable.
    add_generic_active(9, date(2020, 3, 15), 0)
    add_generic_active(9, date(2020, 3, 26), 0)

    # Member 10: due 2020-03-14 -> 1 day overdue, fine 50 cents, renewal forbidden.
    add_generic_active(10, date(2020, 3, 14), 0)
    add_generic_active(10, date(2020, 3, 25), 0)

    # Member 11: three active loans with 41-day overdue (cap), 14-day overdue, future.
    add_generic_active(11, date(2020, 2, 3), 0)
    add_generic_active(11, date(2020, 3, 1), 0)
    add_generic_active(11, date(2020, 3, 28), 0)

    # Member 12: three active, first 5 days overdue (250 cents), others future.
    add_generic_active(12, date(2020, 3, 10), 0)
    add_generic_active(12, date(2020, 3, 27), 1)
    add_generic_active(12, date(2020, 3, 26), 0)

    generic_due_dates = [
        date(2020, 3, 16), date(2020, 3, 17), date(2020, 3, 18), date(2020, 3, 19),
        date(2020, 3, 20), date(2020, 3, 21), date(2020, 3, 22), date(2020, 3, 24),
        date(2020, 3, 25), date(2020, 3, 26), date(2020, 3, 27), date(2020, 3, 29),
    ]
    due_idx = 0
    for member in members:
        mid = member.id
        if mid in {2, 3}:
            for _ in range(active_counts[mid - 1]):
                due = generic_due_dates[due_idx % len(generic_due_dates)]
                add_generic_active(mid, due, (due_idx + mid) % 2)
                due_idx += 1
        elif mid <= 12:
            # special members already received their target active loans above
            assert member_active[mid] == active_counts[mid - 1], (mid, member_active[mid], active_counts[mid - 1])
        else:
            for _ in range(active_counts[mid - 1]):
                due = generic_due_dates[due_idx % len(generic_due_dates)]
                add_generic_active(mid, due, 0)
                due_idx += 1

    for mid, expected in enumerate(active_counts, start=1):
        assert member_active[mid] == expected, (mid, member_active[mid], expected)

    # 60 returned loans, deterministic across members and books.
    returned_count = 60
    for n in range(returned_count):
        member = members[(n * 7 + 3) % len(members)]
        book = books[((n * 11) + 8) % len(books)]
        checked = date(2020, 1, 5) + timedelta(days=(n * 3) % 45)
        due = checked + timedelta(days=LOAN_PERIOD_DAYS)
        returned = checked + timedelta(days=5 + (n % 16))
        add_loan(member.id, book.id, due, renewal_count=1 if (n % 3 == 0) else 0,
                 status="RETURNED", checked_out_at=checked, returned_at=returned)

    # Seed a handful of historical fine rows from an earlier batch run (as of 2020-03-10).
    fines: list[FineSeed] = []
    earlier_as_of = date(2020, 3, 10)
    for loan in loans:
        if loan.status != "ACTIVE" or loan.due_at >= earlier_as_of:
            continue
        days = (earlier_as_of - loan.due_at).days
        cents = min(days * FINE_CENTS_PER_DAY, FINE_CAP_CENTS)
        fines.append(FineSeed(loan.id, loan.member_id, loan.book_id, days, cents, earlier_as_of))
    # Keep the seed fines to deterministic first 5 qualifying loans.
    fines = fines[:5]

    audit = [
        {"event_type": "LEGACY_BOOT", "entity_id": "SYSTEM", "member_id": None,
         "message": "Legacy monolith schema initialized for fictional library client."},
        {"event_type": "FINE_BATCH_IMPORTED", "entity_id": "BATCH-2020-03-10", "member_id": None,
         "message": f"Imported {len(fines)} historical fine records from COBOL batch output."},
    ]

    return LegacySeed(books=books, members=members, loans=loans, fines=fines, audit=audit)


def seed_to_dict(seed: LegacySeed) -> dict[str, Any]:
    active_by_book: dict[int, int] = {b.id: 0 for b in seed.books}
    for loan in seed.active_loans:
        active_by_book[loan.book_id] += 1
    return {
        "as_of": _iso(AS_OF),
        "books": [
            {
                "id": b.id, "title": b.title, "author": b.author, "isbn": b.isbn,
                "publishedYear": b.published_year, "copiesTotal": b.copies_total,
                "copiesAvailable": b.copies_total - active_by_book[b.id],
            }
            for b in seed.books
        ],
        "members": [
            {
                "id": m.id, "name": m.name, "email": m.email, "status": m.status,
                "joinedOn": _iso(m.joined_on),
                "activeLoanCount": sum(1 for l in seed.active_loans if l.member_id == m.id),
            }
            for m in seed.members
        ],
        "loans": [
            {
                "id": l.id, "memberId": l.member_id, "bookId": l.book_id,
                "checkedOutAt": _iso(l.checked_out_at), "dueAt": _iso(l.due_at),
                "returnedAt": _iso(l.returned_at), "renewalCount": l.renewal_count,
                "status": l.status,
            }
            for l in seed.loans
        ],
        "fines": [
            {
                "loanId": f.loan_id, "memberId": f.member_id, "bookId": f.book_id,
                "daysOverdue": f.days_overdue, "fineCents": f.fine_cents,
                "asOf": _iso(f.as_of_date),
            }
            for f in seed.fines
        ],
    }


def sql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def render_seed_sql(seed: LegacySeed) -> str:
    lines: list[str] = [
        "-- Generated by scripts/seed/generate_legacy_seed.py. Fictional seed data only.",
        "BEGIN;",
        "TRUNCATE TABLE fines, legacy_audit, loans, members, books RESTART IDENTITY CASCADE;",
        "",
    ]
    for b in seed.books:
        lines.append(
            "INSERT INTO books (book_id, isbn, title, author, published_year, copies_total, copies_available) VALUES "
            f"({b.id}, {sql_quote(b.isbn)}, {sql_quote(b.title)}, {sql_quote(b.author)}, {b.published_year}, {b.copies_total}, {b.copies_total});"
        )
    lines.append("")
    for m in seed.members:
        lines.append(
            "INSERT INTO members (member_id, full_name, email, status, joined_on) VALUES "
            f"({m.id}, {sql_quote(m.name)}, {sql_quote(m.email)}, {sql_quote(m.status)}, DATE {sql_quote(m.joined_on.isoformat())});"
        )
    lines.append("")
    for l in seed.loans:
        ret = "NULL" if l.returned_at is None else f"DATE {sql_quote(l.returned_at.isoformat())}"
        lines.append(
            "INSERT INTO loans (loan_id, member_id, book_id, checked_out_at, due_at, returned_at, renewal_count, status) VALUES "
            f"({l.id}, {l.member_id}, {l.book_id}, DATE {sql_quote(l.checked_out_at.isoformat())}, "
            f"DATE {sql_quote(l.due_at.isoformat())}, {ret}, {int(l.renewal_count)}, {sql_quote(l.status)});"
        )
    lines.append("")
    # Derive copies_available from ACTIVE loans so it can never drift from the seed facts.
    lines.append(
        "UPDATE books b SET copies_available = b.copies_total - "
        "(SELECT COUNT(*) FROM loans l WHERE l.book_id = b.book_id AND l.status = 'ACTIVE');"
    )
    lines.append("")
    for f in seed.fines:
        lines.append(
            "INSERT INTO fines (loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date) VALUES "
            f"({f.loan_id}, {f.member_id}, {f.book_id}, {f.days_overdue}, {f.fine_cents}, DATE {sql_quote(f.as_of_date.isoformat())});"
        )
    lines.append("")
    for a in seed.audit:
        mid = "NULL" if a["member_id"] is None else str(a["member_id"])
        lines.append(
            "INSERT INTO legacy_audit (event_type, entity_id, member_id, message) VALUES "
            f"({sql_quote(a['event_type'])}, {sql_quote(a['entity_id'])}, {mid}, {sql_quote(a['message'])});"
        )
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def fine_cents(due: date, as_of: date, status: str = "ACTIVE") -> tuple[int, int]:
    """Reference implementation of the fine rule used to generate golden expectations."""
    if status != "ACTIVE" or due >= as_of:
        return 0, 0
    days = (as_of - due).days
    return days, min(days * FINE_CENTS_PER_DAY, FINE_CAP_CENTS)


def loan_to_response(seed: LegacySeed, loan: LoanSeed) -> dict[str, Any]:
    book = next(b for b in seed.books if b.id == loan.book_id)
    return {
        "id": loan.id,
        "memberId": loan.member_id,
        "bookId": loan.book_id,
        "bookTitle": book.title,
        "checkedOutAt": loan.checked_out_at.isoformat(),
        "dueAt": loan.due_at.isoformat(),
        "returnedAt": loan.returned_at.isoformat() if loan.returned_at else None,
        "renewalCount": loan.renewal_count,
        "status": loan.status,
    }
