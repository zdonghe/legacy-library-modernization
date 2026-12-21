#!/usr/bin/env python3
"""Independent Python reference oracle for the legacy library business rules.

The oracle computes golden expectations before running the legacy Java monolith
or the modern services. It implements the same documented rules; known edge
cases are explicitly asserted in the golden generator so expectations are not
blindly captured from a buggy implementation.
"""
from __future__ import annotations

import copy
import re
from datetime import date, timedelta
from typing import Any

from fixed_width import FINE_CAP_CENTS, FINE_CENTS_PER_DAY

LOAN_PERIOD_DAYS = 14
MAX_ACTIVE_LOANS = 5
MAX_RENEWALS = 1


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(message or code)
        self.status = status
        self.code = code
        self.message = message or code


def _parse_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DomainError(400, "VALIDATION_ERROR", f"{name} must be an integer")
    return value


def _parse_id(value: Any, name: str = "id") -> int:
    if isinstance(value, bool):
        raise DomainError(400, "VALIDATION_ERROR", f"{name} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError as exc:
            raise DomainError(400, "VALIDATION_ERROR", f"{name} must be an integer") from exc
    raise DomainError(400, "VALIDATION_ERROR", f"{name} must be an integer")


def _parse_date(value: Any, name: str = "asOf", required: bool = True) -> date:
    if value is None:
        if required:
            raise DomainError(400, "VALIDATION_ERROR", f"{name} is required (YYYY-MM-DD)")
        return date(2020, 3, 15)
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise DomainError(400, "VALIDATION_ERROR", f"{name} must be an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise DomainError(400, "VALIDATION_ERROR", f"{name} must be an ISO date (YYYY-MM-DD)") from exc


def _fine_days_cents(due: date, as_of: date, status: str = "ACTIVE") -> tuple[int, int]:
    if status != "ACTIVE" or due >= as_of:
        return 0, 0
    days = (as_of - due).days
    return days, min(days * FINE_CENTS_PER_DAY, FINE_CAP_CENTS)


class Oracle:
    def __init__(self, snapshot: dict[str, Any]):
        self.books: dict[int, dict[str, Any]] = {b["id"]: copy.deepcopy(b) for b in snapshot["books"]}
        self.members: dict[int, dict[str, Any]] = {m["id"]: copy.deepcopy(m) for m in snapshot["members"]}
        self.loans: dict[int, dict[str, Any]] = {l["id"]: copy.deepcopy(l) for l in snapshot["loans"]}
        self.fines: list[dict[str, Any]] = copy.deepcopy(snapshot["fines"])
        self.next_loan_id = max(self.loans) + 1 if self.loans else 1001

    # -- helpers ---------------------------------------------------------
    def _active_count(self, member_id: int) -> int:
        return sum(1 for l in self.loans.values() if l["memberId"] == member_id and l["status"] == "ACTIVE")

    def _loan_response(self, loan: dict[str, Any]) -> dict[str, Any]:
        book = self.books[loan["bookId"]]
        return {
            "id": loan["id"],
            "memberId": loan["memberId"],
            "bookId": loan["bookId"],
            "bookTitle": book["title"],
            "checkedOutAt": loan["checkedOutAt"],
            "dueAt": loan["dueAt"],
            "returnedAt": loan["returnedAt"],
            "renewalCount": loan["renewalCount"],
            "status": loan["status"],
        }

    def _book_response(self, book: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": book["id"],
            "title": book["title"],
            "author": book["author"],
            "isbn": book["isbn"],
            "publishedYear": book["publishedYear"],
            "copiesTotal": book["copiesTotal"],
            "copiesAvailable": book["copiesAvailable"],
        }

    def _member_response(self, member: dict[str, Any]) -> dict[str, Any]:
        active = self._active_count(member["id"])
        return {
            "id": member["id"],
            "name": member["name"],
            "email": member["email"],
            "status": member["status"],
            "activeLoanCount": active,
            "activeLoanLimit": MAX_ACTIVE_LOANS,
            "canBorrow": active < MAX_ACTIVE_LOANS,
        }

    @staticmethod
    def _page(items: list[Any], page: int, size: int) -> dict[str, Any]:
        total = len(items)
        start = page * size
        return {
            "items": copy.deepcopy(items[start:start + size]),
            "page": page,
            "size": size,
            "totalItems": total,
            "totalPages": 0 if total == 0 else (total + size - 1) // size,
        }

    # -- catalog ---------------------------------------------------------
    def catalog_search(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        q = params.get("q", "")
        if q is None:
            q = ""
        if not isinstance(q, str):
            raise DomainError(400, "VALIDATION_ERROR", "q must be a string")
        q = q.strip()
        field = params.get("field", "all") or "all"
        page = _parse_int(params.get("page", 0), "page")
        size = _parse_int(params.get("size", 10), "size")
        if field not in {"all", "title", "author", "isbn"}:
            raise DomainError(400, "VALIDATION_ERROR", "field must be one of all,title,author,isbn")
        if page < 0:
            raise DomainError(400, "VALIDATION_ERROR", "page must be >= 0")
        if size < 1 or size > 50:
            raise DomainError(400, "VALIDATION_ERROR", "size must be between 1 and 50")
        needle = q.lower()
        matched = []
        for book in sorted(self.books.values(), key=lambda b: b["id"]):
            haystacks = {
                "title": [book["title"]],
                "author": [book["author"]],
                "isbn": [book["isbn"]],
                "all": [book["title"], book["author"], book["isbn"]],
            }[field]
            if not needle or any(needle in str(h).lower() for h in haystacks):
                matched.append(self._book_response(book))
        return 200, self._page(matched, page, size)

    def catalog_get(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        book_id = _parse_id(params.get("bookId"), "bookId")
        if book_id not in self.books:
            raise DomainError(404, "BOOK_NOT_FOUND", f"Book {book_id} does not exist")
        return 200, self._book_response(self.books[book_id])

    # -- members/loans ---------------------------------------------------
    def member_get(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        member_id = _parse_id(params.get("memberId"), "memberId")
        if member_id not in self.members:
            raise DomainError(404, "MEMBER_NOT_FOUND", f"Member {member_id} does not exist")
        return 200, self._member_response(self.members[member_id])

    def member_loans(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        member_id = _parse_id(params.get("memberId"), "memberId")
        page = _parse_int(params.get("page", 0), "page")
        size = _parse_int(params.get("size", 10), "size")
        if page < 0 or size < 1 or size > 50:
            raise DomainError(400, "VALIDATION_ERROR", "Invalid pagination")
        if member_id not in self.members:
            raise DomainError(404, "MEMBER_NOT_FOUND", f"Member {member_id} does not exist")
        loans = [
            self._loan_response(self.loans[lid])
            for lid in sorted(self.loans)
            if self.loans[lid]["memberId"] == member_id and self.loans[lid]["status"] == "ACTIVE"
        ]
        return 200, self._page(loans, page, size)

    def loan_get(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        loan_id = _parse_id(params.get("loanId"), "loanId")
        if loan_id not in self.loans:
            raise DomainError(404, "LOAN_NOT_FOUND", f"Loan {loan_id} does not exist")
        return 200, self._loan_response(self.loans[loan_id])

    def overdue_list(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        as_of = _parse_date(params.get("asOf"), "asOf")
        rows = []
        for loan in self.loans.values():
            if loan["status"] != "ACTIVE":
                continue
            due = date.fromisoformat(loan["dueAt"])
            if due < as_of:
                days, cents = _fine_days_cents(due, as_of)
                rows.append((due, loan["id"], {
                    "loanId": loan["id"],
                    "memberId": loan["memberId"],
                    "bookId": loan["bookId"],
                    "dueAt": loan["dueAt"],
                    "daysOverdue": days,
                    "fineCents": cents,
                }))
        rows.sort(key=lambda row: (row[0], row[1]))
        return 200, {"asOf": as_of.isoformat(), "items": [row[2] for row in rows]}

    def checkout(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        member_id = _parse_int(params.get("memberId"), "memberId")
        book_id = _parse_int(params.get("bookId"), "bookId")
        as_of = _parse_date(params.get("asOf"), "asOf", required=False)
        if member_id not in self.members:
            raise DomainError(404, "MEMBER_NOT_FOUND", f"Member {member_id} does not exist")
        if book_id not in self.books:
            raise DomainError(404, "BOOK_NOT_FOUND", f"Book {book_id} does not exist")
        if self._active_count(member_id) >= MAX_ACTIVE_LOANS:
            raise DomainError(409, "LOAN_LIMIT_REACHED", f"Member already has {MAX_ACTIVE_LOANS} active loans")
        if any(
            l["memberId"] == member_id and l["bookId"] == book_id and l["status"] == "ACTIVE"
            for l in self.loans.values()
        ):
            raise DomainError(409, "ALREADY_ACTIVE_LOAN", "Member already has an active loan for this book")
        book = self.books[book_id]
        if book["copiesAvailable"] <= 0:
            raise DomainError(409, "BOOK_UNAVAILABLE", f"No copy of book {book_id} is available")
        loan = {
            "id": self.next_loan_id,
            "memberId": member_id,
            "bookId": book_id,
            "checkedOutAt": as_of.isoformat(),
            "dueAt": (as_of + timedelta(days=LOAN_PERIOD_DAYS)).isoformat(),
            "returnedAt": None,
            "renewalCount": 0,
            "status": "ACTIVE",
        }
        self.next_loan_id += 1
        self.loans[loan["id"]] = loan
        book["copiesAvailable"] -= 1
        return 201, self._loan_response(loan)

    def return_loan(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        loan_id = _parse_id(params.get("loanId"), "loanId")
        as_of = _parse_date(params.get("asOf"), "asOf", required=False)
        if loan_id not in self.loans:
            raise DomainError(404, "LOAN_NOT_FOUND", f"Loan {loan_id} does not exist")
        loan = self.loans[loan_id]
        if loan["status"] != "ACTIVE":
            raise DomainError(409, "LOAN_NOT_ACTIVE", f"Loan {loan_id} is not active")
        loan["status"] = "RETURNED"
        loan["returnedAt"] = as_of.isoformat()
        book = self.books[loan["bookId"]]
        book["copiesAvailable"] = min(book["copiesTotal"], book["copiesAvailable"] + 1)
        return 200, self._loan_response(loan)

    def renew_loan(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        loan_id = _parse_id(params.get("loanId"), "loanId")
        as_of = _parse_date(params.get("asOf"), "asOf", required=False)
        if loan_id not in self.loans:
            raise DomainError(404, "LOAN_NOT_FOUND", f"Loan {loan_id} does not exist")
        loan = self.loans[loan_id]
        if loan["status"] != "ACTIVE":
            raise DomainError(409, "LOAN_NOT_ACTIVE", f"Loan {loan_id} is not active")
        due = date.fromisoformat(loan["dueAt"])
        if due < as_of:
            raise DomainError(409, "LOAN_OVERDUE", f"Overdue loan {loan_id} cannot be renewed")
        if loan["renewalCount"] >= MAX_RENEWALS:
            raise DomainError(409, "RENEWAL_LIMIT_REACHED", f"Loan {loan_id} has already been renewed once")
        loan["dueAt"] = (due + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        loan["renewalCount"] += 1
        return 200, self._loan_response(loan)

    # -- fines -----------------------------------------------------------
    def fines_import(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        data = params.get("finesData")
        if not isinstance(data, str):
            raise DomainError(400, "VALIDATION_ERROR", "finesData string is required")
        parsed = self._parse_fines(data)
        imported = 0
        skipped = 0
        items: list[dict[str, Any]] = []
        for rec in parsed:
            loan_id = rec["loanId"]
            as_of = rec["asOf"]
            if any(f["loanId"] == loan_id and f["asOf"] == as_of for f in self.fines):
                skipped += 1
                continue
            self.fines.append(copy.deepcopy(rec))
            items.append(copy.deepcopy(rec))
            imported += 1
        return 200, {"imported": imported, "skipped": skipped, "items": items}

    def _parse_fines(self, data: str) -> list[dict[str, Any]]:
        trimmed = re.sub(r"(?:\r?\n)+$", "", data)
        if not trimmed:
            raise DomainError(400, "VALIDATION_ERROR", "finesData must contain at least one fixed-width record")
        lines = re.split(r"\r?\n", trimmed)
        parsed: list[dict[str, Any]] = []
        for idx, line in enumerate(lines, start=1):
            if len(line) != 32 or not line.startswith("F") or not line[1:].isdigit():
                raise DomainError(400, "VALIDATION_ERROR", f"Invalid fine record at line {idx}")
            try:
                loan_id = int(line[1:6])
                member_id = int(line[6:11])
                book_id = int(line[11:16])
                days = int(line[16:19])
                cents = int(line[19:24])
                as_of = date(int(line[24:28]), int(line[28:30]), int(line[30:32]))
            except ValueError as exc:
                raise DomainError(400, "VALIDATION_ERROR", f"Malformed fixed-width fine record at line {idx}") from exc
            if days < 0 or cents < 0 or cents > FINE_CAP_CENTS:
                raise DomainError(400, "VALIDATION_ERROR", f"Invalid fine values at line {idx}")
            loan = self.loans.get(loan_id)
            if loan is None or loan["memberId"] != member_id or loan["bookId"] != book_id:
                raise DomainError(400, "VALIDATION_ERROR", "Fine record references unknown or mismatched loan/member/book")
            parsed.append({
                "loanId": loan_id,
                "memberId": member_id,
                "bookId": book_id,
                "daysOverdue": days,
                "fineCents": cents,
                "asOf": as_of.isoformat(),
            })
        return parsed

    def fines_list(self, params: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        page = _parse_int(params.get("page", 0), "page")
        size = _parse_int(params.get("size", 10), "size")
        if page < 0 or size < 1 or size > 50:
            raise DomainError(400, "VALIDATION_ERROR", "Invalid pagination")
        member_param = params.get("memberId")
        member_id: int | None = None
        if member_param is not None:
            member_id = _parse_int(member_param, "memberId")
        rows = [
            copy.deepcopy(f) for f in self.fines
            if member_id is None or f["memberId"] == member_id
        ]
        rows.sort(key=lambda f: (f["asOf"], f["loanId"]))
        return 200, self._page(rows, page, size)


def execute_oracle_step(oracle: Oracle, op: str, params: dict[str, Any]) -> dict[str, Any]:
    mapping = {
        "catalog.search": oracle.catalog_search,
        "catalog.get": oracle.catalog_get,
        "member.get": oracle.member_get,
        "member.loans": oracle.member_loans,
        "loan.get": oracle.loan_get,
        "overdue.list": oracle.overdue_list,
        "loan.checkout": oracle.checkout,
        "loan.return": oracle.return_loan,
        "loan.renew": oracle.renew_loan,
        "fines.import": oracle.fines_import,
        "fines.list": oracle.fines_list,
    }
    if op not in mapping:
        raise ValueError(f"Unknown op {op}")
    try:
        status, body = mapping[op](params)
        return {"status": status, "body": body}
    except DomainError as exc:
        return {"status": exc.status, "error": exc.code}
