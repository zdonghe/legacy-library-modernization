#!/usr/bin/env python3
"""Fixed-width record helpers shared by COBOL golden generation, runners, and tests."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

LOAN_HEADER_LEN = 9
LOAN_DETAIL_LEN = 25
FINE_RECORD_LEN = 32
FINE_CENTS_PER_DAY = 50
FINE_CAP_CENTS = 2000


def compact_date(d: date) -> str:
    return d.strftime("%Y%m%d")


def iso_date(d: date) -> str:
    return d.isoformat()


def loan_detail_line(rec: dict[str, Any]) -> str:
    due = date.fromisoformat(rec["dueDate"]) if isinstance(rec["dueDate"], str) else rec["dueDate"]
    line = (
        f"D{int(rec['loanId']):05d}{int(rec['memberId']):05d}{int(rec['bookId']):05d}"
        f"{compact_date(due)}{rec['status']}"
    )
    assert len(line) == LOAN_DETAIL_LEN, line
    return line


def render_loans_dat(as_of: date | str, records: list[dict[str, Any]]) -> str:
    as_of_date = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    header = f"H{compact_date(as_of_date)}"
    assert len(header) == LOAN_HEADER_LEN
    lines = [header] + [loan_detail_line(r) for r in records]
    return "\n".join(lines) + "\n"


def compute_fixed_fine(as_of: date, due: date, status: str) -> tuple[int, int]:
    if status != "A" or due >= as_of:
        return 0, 0
    days = (as_of - due).days
    return days, min(days * FINE_CENTS_PER_DAY, FINE_CAP_CENTS)


def fine_record_line(loan_id: int, member_id: int, book_id: int, days: int, cents: int, as_of: date) -> str:
    line = f"F{loan_id:05d}{member_id:05d}{book_id:05d}{days:03d}{cents:05d}{compact_date(as_of)}"
    assert len(line) == FINE_RECORD_LEN, line
    return line


def calculate_fixed_records(as_of: date | str, records: list[dict[str, Any]]) -> dict[str, Any]:
    as_of_date = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    fines: list[dict[str, Any]] = []
    fine_lines: list[str] = []
    report_rows: list[str] = []
    total_cents = 0
    overdue_records = 0
    for rec in records:
        due = date.fromisoformat(rec["dueDate"]) if isinstance(rec["dueDate"], str) else rec["dueDate"]
        days, cents = compute_fixed_fine(as_of_date, due, rec["status"])
        fine = {
            "loanId": int(rec["loanId"]),
            "memberId": int(rec["memberId"]),
            "bookId": int(rec["bookId"]),
            "daysOverdue": days,
            "fineCents": cents,
            "asOf": as_of_date.isoformat(),
        }
        fines.append(fine)
        fine_lines.append(
            fine_record_line(fine["loanId"], fine["memberId"], fine["bookId"], days, cents, as_of_date)
        )
        if days > 0:
            overdue_records += 1
            total_cents += cents
            dollars, rem = divmod(cents, 100)
            report_rows.append(
                f"LOAN {fine['loanId']:05d} MEMBER {fine['memberId']:05d} BOOK {fine['bookId']:05d} "
                f"DAYS {days:03d} FINE CAD {dollars:4d}.{rem:02d}"
            )
    title_lines = [
        f"OVERDUE FINE REPORT AS OF {as_of_date.isoformat()}",
        "LOAN-ID MEMBER-ID BOOK-ID DAYS-OVERDUE FINE-CAD",
    ]
    summary_lines = [
        f"TOTAL RECORDS: {len(records):05d}",
        f"OVERDUE RECORDS: {overdue_records:05d}",
        f"TOTAL FINE CENTS: {total_cents:07d}",
    ]
    report_text = "\n".join(title_lines + report_rows + summary_lines) + "\n"
    return {
        "asOf": as_of_date.isoformat(),
        "fines": fines,
        "fineLines": fine_lines,
        "finesDat": "\n".join(fine_lines) + ("\n" if fine_lines else ""),
        "reportText": report_text,
        "summary": {
            "totalRecords": len(records),
            "overdueRecords": overdue_records,
            "totalFineCents": total_cents,
        },
    }


def parse_fines_dat(text: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        if len(raw) != FINE_RECORD_LEN or not raw.startswith("F") or not raw[1:].isdigit():
            raise ValueError(f"Invalid fixed-width fine line: {raw!r}")
        as_of = datetime.strptime(raw[24:32], "%Y%m%d").date()
        records.append({
            "loanId": int(raw[1:6]),
            "memberId": int(raw[6:11]),
            "bookId": int(raw[11:16]),
            "daysOverdue": int(raw[16:19]),
            "fineCents": int(raw[19:24]),
            "asOf": as_of.isoformat(),
        })
    return records


def parse_loans_dat(text: str) -> tuple[date, list[dict[str, Any]]]:
    lines = [line for line in text.splitlines() if line != ""]
    if not lines:
        raise ValueError("loans.dat is empty")
    header = lines[0]
    if len(header) != LOAN_HEADER_LEN or not header.startswith("H") or not header[1:].isdigit():
        raise ValueError("First loans.dat line must be H<YYYYMMDD>")
    as_of = datetime.strptime(header[1:], "%Y%m%d").date()
    records: list[dict[str, Any]] = []
    for raw in lines[1:]:
        if len(raw) != LOAN_DETAIL_LEN or not raw.startswith("D") or not raw[1:24].isdigit():
            raise ValueError(f"Invalid loan detail line: {raw!r}")
        due = datetime.strptime(raw[16:24], "%Y%m%d").date()
        records.append({
            "loanId": int(raw[1:6]),
            "memberId": int(raw[6:11]),
            "bookId": int(raw[11:16]),
            "dueDate": due.isoformat(),
            "status": raw[24],
        })
    return as_of, records
