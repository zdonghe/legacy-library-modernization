#!/usr/bin/env python3
"""Generates the deterministic golden scenario catalog (75 scenarios) and fixtures.

Java/API scenarios: 65 (catalog, members, checkout, return, renew, overdue, fines).
COBOL batch scenarios: 10.

Expected outputs are produced by the independent Python Oracle and explicit
rule assertions, then verified against the legacy monolith and GnuCOBOL batch.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "seed"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))

from fixed_width import calculate_fixed_records, fine_record_line, render_loans_dat  # noqa: E402
from library_seed import build_seed, seed_to_dict  # noqa: E402
from oracle import Oracle, execute_oracle_step  # noqa: E402


def compact_json(data: Any) -> str:
    return json.dumps(data, indent=2, sort_keys=False) + "\n"


def main() -> int:
    seed = build_seed()
    snapshot = seed_to_dict(seed)
    loans_by_id = {loan["id"]: loan for loan in snapshot["loans"]}

    scenarios_dir = ROOT / "legacy" / "golden" / "scenarios"
    if scenarios_dir.exists():
        shutil.rmtree(scenarios_dir)
    scenarios_dir.mkdir(parents=True, exist_ok=True)
    cobol_dir = ROOT / "legacy" / "golden" / "cobol"
    if cobol_dir.exists():
        shutil.rmtree(cobol_dir)
    cobol_dir.mkdir(parents=True, exist_ok=True)

    scenarios: list[dict[str, Any]] = []
    category_counters: dict[str, int] = {}

    def add_java(category: str, code: str, title: str, description: str, ops: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
        category_counters[code] = category_counters.get(code, 0) + 1
        scenario_id = f"JAVA-{code}-{category_counters[code]:03d}"
        oracle = Oracle(snapshot)
        steps = []
        for op, params in ops:
            expected = execute_oracle_step(oracle, op, params)
            steps.append({"op": op, "params": params, "expect": expected})
        scenario = {
            "id": scenario_id,
            "category": category,
            "title": title,
            "description": description,
            "targets": ["legacy", "modern"],
            "inputFixture": "legacy/db/02_seed.sql",
            "oracleAsOf": snapshot["as_of"],
            "steps": steps,
        }
        scenarios.append(scenario)
        return scenario

    # -----------------------------------------------------------------
    # Catalog (11)
    # -----------------------------------------------------------------
    add_java("catalog", "CAT", "Search title for Modernization",
             "Case-insensitive title search returns the single matching book with availability.",
             [("catalog.search", {"q": "Modernization", "field": "title", "page": 0, "size": 10})])
    add_java("catalog", "CAT", "Search author Avery Chen",
             "Author search returns all books by Avery Chen sorted by book id.",
             [("catalog.search", {"q": "Avery Chen", "field": "author", "page": 0, "size": 10})])
    add_java("catalog", "CAT", "Search title pagination page 0",
             "Library title search with size 3 returns first page and total pages.",
             [("catalog.search", {"q": "Library", "field": "title", "page": 0, "size": 3})])
    add_java("catalog", "CAT", "Search author pagination page 1",
             "Priya Raman author search with size 2 page 1 returns second page slice.",
             [("catalog.search", {"q": "Priya Raman", "field": "author", "page": 1, "size": 2})])
    add_java("catalog", "CAT", "Search ISBN exact",
             "ISBN substring search returns exactly book 4.",
             [("catalog.search", {"q": snapshot["books"][3]["isbn"], "field": "isbn", "page": 0, "size": 10})])
    add_java("catalog", "CAT", "Search no matches",
             "Unknown query returns empty items, zero totals, zero pages.",
             [("catalog.search", {"q": "Quantum Basketweaving", "field": "all", "page": 0, "size": 10})])
    add_java("catalog", "CAT", "Search all empty query",
             "Empty query with size 5 returns first five books ordered by id.",
             [("catalog.search", {"q": "", "field": "all", "page": 0, "size": 5})])
    add_java("catalog", "CAT", "Search invalid field",
             "Unsupported field is rejected with VALIDATION_ERROR.",
             [("catalog.search", {"q": "Library", "field": "publisher", "page": 0, "size": 10})])
    add_java("catalog", "CAT", "Search invalid size",
             "size=0 is rejected with VALIDATION_ERROR.",
             [("catalog.search", {"q": "Library", "field": "title", "page": 0, "size": 0})])
    add_java("catalog", "CAT", "Get existing book",
             "GET book 2 returns full catalog shape including copies.",
             [("catalog.get", {"bookId": 2})])
    add_java("catalog", "CAT", "Get missing book",
             "GET missing book 999 returns BOOK_NOT_FOUND.",
             [("catalog.get", {"bookId": 999})])

    # -----------------------------------------------------------------
    # Member (6)
    # -----------------------------------------------------------------
    add_java("member", "MEM", "Member with zero active loans",
             "Member 1 has zero active loans and can borrow.",
             [("member.get", {"memberId": 1})])
    add_java("member", "MEM", "Member at active loan limit",
             "Member 3 has five active loans and cannot borrow.",
             [("member.get", {"memberId": 3})])
    add_java("member", "MEM", "Member with four active loans",
             "Member 2 has four active loans and can borrow one more.",
             [("member.get", {"memberId": 2})])
    add_java("member", "MEM", "Get missing member",
             "Missing member 999 returns MEMBER_NOT_FOUND.",
             [("member.get", {"memberId": 999})])
    add_java("member", "MEM", "Get member with non-numeric id",
             "Non-integer member id returns VALIDATION_ERROR.",
             [("member.get", {"memberId": "abc"})])
    add_java("member", "MEM", "List member active loans paginated",
             "Member 3 active loans page 0 size 3 returns 3 of 5 active loans.",
             [("member.loans", {"memberId": 3, "page": 0, "size": 3})])

    # -----------------------------------------------------------------
    # Checkout (14)
    # -----------------------------------------------------------------
    sc = add_java("checkout", "CHK", "Checkout success and availability decrement",
                  "Member 1 checks out available book 1; copy count decrements from 3 to 2.",
                  [("loan.checkout", {"memberId": 1, "bookId": 1, "asOf": "2020-03-15"}),
                   ("catalog.get", {"bookId": 1})])
    assert sc["steps"][0]["expect"]["status"] == 201
    assert sc["steps"][0]["expect"]["body"]["id"] == 1122
    assert sc["steps"][0]["expect"]["body"]["dueAt"] == "2020-03-29"
    sc = add_java("checkout", "CHK", "Checkout with alternate as-of date",
                  "Member 5 checks out book 2 as of 2020-03-20; due date is asOf + 14 days.",
                  [("loan.checkout", {"memberId": 5, "bookId": 2, "asOf": "2020-03-20"})])
    assert sc["steps"][0]["expect"]["body"]["dueAt"] == "2020-04-03"
    sc = add_java("checkout", "CHK", "Checkout at four active then limit reached",
                  "Member 2 at four active loans can check out one book, then the next checkout hits LOAN_LIMIT_REACHED.",
                  [("loan.checkout", {"memberId": 2, "bookId": 1, "asOf": "2020-03-15"}),
                   ("loan.checkout", {"memberId": 2, "bookId": 2, "asOf": "2020-03-15"})])
    assert sc["steps"][0]["expect"]["body"]["id"] == 1122
    assert sc["steps"][1]["expect"] == {"status": 409, "error": "LOAN_LIMIT_REACHED"}
    add_java("checkout", "CHK", "Checkout at limit rejected",
             "Member 3 already has five active loans; checkout fails with LOAN_LIMIT_REACHED.",
             [("loan.checkout", {"memberId": 3, "bookId": 1, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout duplicate active book rejected",
             "Member 4 already has an active loan for book 6; checkout fails with ALREADY_ACTIVE_LOAN.",
             [("loan.checkout", {"memberId": 4, "bookId": 6, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout unavailable book rejected",
             "Book 8 has zero available copies; checkout fails with BOOK_UNAVAILABLE.",
             [("loan.checkout", {"memberId": 1, "bookId": 8, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout missing member rejected",
             "Member 999 does not exist; returns MEMBER_NOT_FOUND.",
             [("loan.checkout", {"memberId": 999, "bookId": 1, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout missing book rejected",
             "Book 999 does not exist; returns BOOK_NOT_FOUND.",
             [("loan.checkout", {"memberId": 1, "bookId": 999, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout invalid as-of date",
             "Malformed asOf date returns VALIDATION_ERROR.",
             [("loan.checkout", {"memberId": 1, "bookId": 1, "asOf": "2020-13-40"})])
    add_java("checkout", "CHK", "Checkout missing memberId",
             "Missing memberId returns VALIDATION_ERROR.",
             [("loan.checkout", {"bookId": 1, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout missing bookId",
             "Missing bookId returns VALIDATION_ERROR.",
             [("loan.checkout", {"memberId": 1, "asOf": "2020-03-15"})])
    add_java("checkout", "CHK", "Checkout non-integer memberId",
             "String memberId returns VALIDATION_ERROR.",
             [("loan.checkout", {"memberId": "abc", "bookId": 1, "asOf": "2020-03-15"})])
    sc = add_java("checkout", "CHK", "Checkout last copy then reject second borrower",
                  "Book 4 has one copy; member 1 takes it, then member 5 sees BOOK_UNAVAILABLE.",
                  [("loan.checkout", {"memberId": 1, "bookId": 4, "asOf": "2020-03-15"}),
                   ("loan.checkout", {"memberId": 5, "bookId": 4, "asOf": "2020-03-15"})])
    assert sc["steps"][1]["expect"] == {"status": 409, "error": "BOOK_UNAVAILABLE"}
    sc = add_java("checkout", "CHK", "Return restores copy then checkout succeeds",
                  "Member 4 returns book 6, restoring availability, then member 1 checks it out.",
                  [("loan.return", {"loanId": 1001, "asOf": "2020-03-15"}),
                   ("loan.checkout", {"memberId": 1, "bookId": 6, "asOf": "2020-03-15"}),
                   ("catalog.get", {"bookId": 6})])
    assert sc["steps"][1]["expect"]["status"] == 201

    # -----------------------------------------------------------------
    # Return (9)
    # -----------------------------------------------------------------
    add_java("return", "RET", "Return active loan restores availability",
             "Return loan 1001; loan becomes RETURNED and book 6 availability increments.",
             [("loan.return", {"loanId": 1001, "asOf": "2020-03-16"}),
              ("catalog.get", {"bookId": 6})])
    add_java("return", "RET", "Return already returned loan rejected",
             "Returning an already RETURNED seed loan fails with LOAN_NOT_ACTIVE.",
             [("loan.return", {"loanId": 1062, "asOf": "2020-03-15"})])
    add_java("return", "RET", "Return missing loan rejected",
             "Returning loan 99999 fails with LOAN_NOT_FOUND.",
             [("loan.return", {"loanId": 99999, "asOf": "2020-03-15"})])
    add_java("return", "RET", "Return non-numeric loan id",
             "Non-integer loan id returns VALIDATION_ERROR.",
             [("loan.return", {"loanId": "abc", "asOf": "2020-03-15"})])
    add_java("return", "RET", "Return invalid as-of date",
             "Malformed asOf returns VALIDATION_ERROR.",
             [("loan.return", {"loanId": 1001, "asOf": "not-a-date"})])
    add_java("return", "RET", "Return overdue active loan allowed",
             "Overdue active loan 1003 can be returned; status becomes RETURNED.",
             [("loan.return", {"loanId": 1003, "asOf": "2020-03-15"})])
    sc = add_java("return", "RET", "Return twice rejected",
                  "First return of loan 1002 succeeds; second returns LOAN_NOT_ACTIVE.",
                  [("loan.return", {"loanId": 1002, "asOf": "2020-03-15"}),
                   ("loan.return", {"loanId": 1002, "asOf": "2020-03-15"})])
    assert sc["steps"][1]["expect"] == {"status": 409, "error": "LOAN_NOT_ACTIVE"}
    add_java("return", "RET", "Return due-today loan",
             "Loan 1009 due on asOf date can be returned.",
             [("loan.return", {"loanId": 1009, "asOf": "2020-03-15"})])
    add_java("return", "RET", "Return with far-future date",
             "Return loan 1004 with asOf 2030-01-01 to prove calendar independence.",
             [("loan.return", {"loanId": 1004, "asOf": "2030-01-01"})])

    # -----------------------------------------------------------------
    # Renew (12)
    # -----------------------------------------------------------------
    sc = add_java("renew", "REN", "Renew once succeeds then second renew rejected",
                  "Loan 1005 renews once (+14 days, count 1), second renew fails RENEWAL_LIMIT_REACHED.",
                  [("loan.renew", {"loanId": 1005, "asOf": "2020-03-15"}),
                   ("loan.renew", {"loanId": 1005, "asOf": "2020-03-15"})])
    assert sc["steps"][0]["expect"]["body"]["dueAt"] == "2020-04-08"
    assert sc["steps"][0]["expect"]["body"]["renewalCount"] == 1
    assert sc["steps"][1]["expect"] == {"status": 409, "error": "RENEWAL_LIMIT_REACHED"}
    add_java("renew", "REN", "Renew already renewed loan rejected",
             "Loan 1007 has renewalCount=1 and fails with RENEWAL_LIMIT_REACHED.",
             [("loan.renew", {"loanId": 1007, "asOf": "2020-03-15"})])
    add_java("renew", "REN", "Renew overdue loan rejected",
             "Loan 1003 is overdue as of 2020-03-15 and fails with LOAN_OVERDUE.",
             [("loan.renew", {"loanId": 1003, "asOf": "2020-03-15"})])
    add_java("renew", "REN", "Renew one-day-overdue loan rejected",
             "Loan 1011 is one day overdue and fails with LOAN_OVERDUE.",
             [("loan.renew", {"loanId": 1011, "asOf": "2020-03-15"})])
    add_java("renew", "REN", "Renew returned loan rejected",
             "Returned loan 1062 fails with LOAN_NOT_ACTIVE.",
             [("loan.renew", {"loanId": 1062, "asOf": "2020-03-15"})])
    add_java("renew", "REN", "Renew missing loan rejected",
             "Missing loan 99999 fails with LOAN_NOT_FOUND.",
             [("loan.renew", {"loanId": 99999, "asOf": "2020-03-15"})])
    add_java("renew", "REN", "Renew non-numeric loan id",
             "Non-integer loan id returns VALIDATION_ERROR.",
             [("loan.renew", {"loanId": "abc", "asOf": "2020-03-15"})])
    add_java("renew", "REN", "Renew invalid as-of date",
             "Malformed asOf returns VALIDATION_ERROR.",
             [("loan.renew", {"loanId": 1005, "asOf": "03/15/2020"})])
    sc = add_java("renew", "REN", "Renew due today allowed",
                  "Loan 1009 due exactly on asOf is not overdue and can be renewed.",
                  [("loan.renew", {"loanId": 1009, "asOf": "2020-03-15"})])
    assert sc["steps"][0]["expect"]["body"]["dueAt"] == "2020-03-29"
    add_java("renew", "REN", "Renew one day before due allowed",
             "Loan 1006 due 2020-03-29 renews on 2020-03-28 to 2020-04-12.",
             [("loan.renew", {"loanId": 1006, "asOf": "2020-03-28"})])
    add_java("renew", "REN", "Renew one day overdue boundary",
             "Loan 1003 due 2020-03-05 is overdue on 2020-03-06 and fails LOAN_OVERDUE.",
             [("loan.renew", {"loanId": 1003, "asOf": "2020-03-06"})])
    add_java("renew", "REN", "Renew on due date with renewal limit already used",
             "Loan 1007 is due on 2020-03-25, not overdue, but renewalCount=1 so RENEWAL_LIMIT_REACHED.",
             [("loan.renew", {"loanId": 1007, "asOf": "2020-03-25"})])

    # -----------------------------------------------------------------
    # Overdue (7)
    # -----------------------------------------------------------------
    sc = add_java("overdue", "OVD", "Overdue listing canonical as-of",
                  "Overdue active loans on 2020-03-15 sorted by dueAt then loanId with fines capped.",
                  [("overdue.list", {"asOf": "2020-03-15"})])
    assert any(i["loanId"] == 1013 and i["fineCents"] == 2000 for i in sc["steps"][0]["expect"]["body"]["items"])
    add_java("overdue", "OVD", "Overdue listing earlier as-of",
             "Overdue list on 2020-03-10 includes 3 loans with expected capped fine.",
             [("overdue.list", {"asOf": "2020-03-10"})])
    sc = add_java("overdue", "OVD", "Overdue listing before any due date",
                  "As of 2020-02-01 no active loans are overdue.",
                  [("overdue.list", {"asOf": "2020-02-01"})])
    assert sc["steps"][0]["expect"]["body"]["items"] == []
    add_java("overdue", "OVD", "Overdue listing far future",
             "As of 2020-04-30 all 61 active seed loans are overdue with capped fines.",
             [("overdue.list", {"asOf": "2020-04-30"})])
    add_java("overdue", "OVD", "Overdue listing missing asOf",
             "Missing asOf returns VALIDATION_ERROR.",
             [("overdue.list", {})])
    add_java("overdue", "OVD", "Overdue listing invalid asOf",
             "Non-ISO asOf returns VALIDATION_ERROR.",
             [("overdue.list", {"asOf": "15-03-2020"})])
    sc = add_java("overdue", "OVD", "Overdue listing excludes returned loan",
                  "After loan 1003 is returned, the canonical overdue list no longer includes it.",
                  [("loan.return", {"loanId": 1003, "asOf": "2020-03-15"}),
                   ("overdue.list", {"asOf": "2020-03-15"})])
    assert all(i["loanId"] != 1003 for i in sc["steps"][1]["expect"]["body"]["items"])

    # -----------------------------------------------------------------
    # Fines (6)
    # -----------------------------------------------------------------
    def fine_line_from_loan(loan_id: int, days: int, cents: int, as_of: str) -> str:
        loan = loans_by_id[loan_id]
        return fine_record_line(loan_id, loan["memberId"], loan["bookId"], days, cents, date.fromisoformat(as_of))

    lines = "\n".join([
        fine_line_from_loan(1011, 1, 50, "2020-03-15"),
        fine_line_from_loan(1014, 14, 700, "2020-03-15"),
    ]) + "\n"
    sc = add_java("fines", "FIN", "Import batch fines then idempotent re-import",
                  "Import two fixed-width fine records, then re-import same data: imported 0, skipped 2.",
                  [("fines.import", {"finesData": lines}),
                   ("fines.import", {"finesData": lines})])
    assert sc["steps"][0]["expect"]["body"]["imported"] == 2
    assert sc["steps"][1]["expect"]["body"] == {"imported": 0, "skipped": 2, "items": []}
    zero_line = fine_line_from_loan(1009, 0, 0, "2020-03-15") + "\n"
    add_java("fines", "FIN", "Import zero fine for non-overdue loan",
             "Fixed-width zero fine record for non-overdue active loan is accepted.",
             [("fines.import", {"finesData": zero_line})])
    add_java("fines", "FIN", "Import invalid record length",
             "Short fixed-width record returns VALIDATION_ERROR.",
             [("fines.import", {"finesData": "F010110001000016001005020200315\n"})])
    bad_prefix = "X" + fine_line_from_loan(1011, 1, 50, "2020-03-15")[1:] + "\n"
    add_java("fines", "FIN", "Import invalid record prefix",
             "Record not starting with F returns VALIDATION_ERROR.",
             [("fines.import", {"finesData": bad_prefix})])
    wrong_member_line = fine_record_line(1003, 7, 8, 10, 500, date(2020, 3, 15)) + "\n"
    add_java("fines", "FIN", "Import mismatched loan/member reference",
             "Fine record whose member does not match the loan returns VALIDATION_ERROR.",
             [("fines.import", {"finesData": wrong_member_line})])
    add_java("fines", "FIN", "List fines filtered by member",
             "GET fines for member 11 returns the two seeded historical fine rows sorted.",
             [("fines.list", {"memberId": 11, "page": 0, "size": 10})])

    # -----------------------------------------------------------------
    # COBOL batch scenarios (10)
    # -----------------------------------------------------------------

    def rec(loan_id: int, member_id: int, book_id: int, due: str, status: str = "A") -> dict[str, Any]:
        return {"loanId": loan_id, "memberId": member_id, "bookId": book_id, "dueDate": due, "status": status}

    cobol_specs: list[tuple[str, str, str, str, list[dict[str, Any]]]] = [
        ("COBOL-001", "Mixed sample with overdue, cap, non-overdue and returned",
         "Mixed 8-record batch with active, returned, non-overdue, 1-day, 10-day, 14-day and capped 41-day fines.",
         "2020-03-15", [
             rec(1003, 6, 8, "2020-03-05"),
             rec(1005, 7, 10, "2020-03-25"),
             rec(1011, 10, 16, "2020-03-14"),
             rec(1013, 11, 18, "2020-02-03"),
             rec(1014, 11, 19, "2020-03-01"),
             rec(1015, 11, 20, "2020-03-28"),
             rec(1062, 4, 9, "2020-01-19", "R"),
             rec(1009, 9, 14, "2020-03-15"),
         ]),
        ("COBOL-002", "No overdue loans",
         "All active loans are due on or after as-of; fines and report totals are zero.",
         "2020-03-15", [
             rec(1005, 7, 10, "2020-03-25"),
             rec(1006, 7, 11, "2020-03-29"),
             rec(1009, 9, 14, "2020-03-15"),
             rec(1015, 11, 20, "2020-03-28"),
         ]),
        ("COBOL-003", "Due date exactly equals as-of",
         "Boundary: dueDate == asOf yields zero days overdue and zero fine.",
         "2020-03-20", [rec(2001, 1, 1, "2020-03-20")]),
        ("COBOL-004", "One day overdue",
         "Boundary: dueDate one day before asOf yields 1 day and 50 cents.",
         "2020-03-21", [rec(2002, 2, 2, "2020-03-20")]),
        ("COBOL-005", "Exactly 40 days overdue at cap boundary",
         "40 overdue days * 50 cents = 2000 cents, exactly at the CAD 20.00 cap.",
         "2020-04-29", [rec(2003, 3, 3, "2020-03-20")]),
        ("COBOL-006", "41 days overdue capped",
         "41 overdue days computes 2050 cents then caps at 2000 cents.",
         "2020-04-30", [rec(2004, 4, 4, "2020-03-20")]),
        ("COBOL-007", "400 days overdue capped",
         "400 overdue days reports actual days overdue 400 but caps fine at 2000 cents.",
         "2021-04-24", [rec(2005, 5, 5, "2020-03-20")]),
        ("COBOL-008", "Returned overdue record yields zero",
         "Status R with a past due date yields zero days, zero fine, and no report row.",
         "2020-03-15", [rec(2006, 6, 6, "2020-01-01", "R")]),
        ("COBOL-009", "Mixed totals and report formatting",
         "Six records with varied members, statuses and overdue lengths verify totals and row formatting.",
         "2020-06-01", [
             rec(2010, 10, 20, "2020-05-20"),
             rec(2011, 11, 21, "2020-05-01"),
             rec(2012, 12, 22, "2020-06-01"),
             rec(2013, 13, 23, "2020-04-01"),
             rec(2014, 14, 24, "2020-01-01", "R"),
             rec(2015, 15, 25, "2020-05-31"),
         ]),
        ("COBOL-010", "Far-future as-of date with four tiers",
         "As-of 2030-01-01 proves date determinism for 5, 39, 40 and 92 overdue days.",
         "2030-01-01", [
             rec(2020, 20, 30, "2029-12-27"),
             rec(2021, 21, 31, "2029-11-23"),
             rec(2022, 22, 32, "2029-11-22"),
             rec(2023, 23, 33, "2029-10-01"),
         ]),
    ]

    for cid, title, desc, as_of, records in cobol_specs:
        calc = calculate_fixed_records(as_of, records)
        scenario = {
            "id": cid,
            "category": "cobol",
            "title": title,
            "description": desc,
            "targets": ["cobol", "modern"],
            "input": {"asOf": as_of, "records": records},
            "command": "COBOL_INPUT=<loans.dat> COBOL_FINES_OUT=<fines.dat> COBOL_REPORT_OUT=<overdue-report.txt> legacy/cobol-fines/bin/finescalc",
            "expected": {
                "fines": calc["fines"],
                "summary": calc["summary"],
                "finesDat": calc["finesDat"],
                "reportText": calc["reportText"],
            },
        }
        scenarios.append(scenario)
        fixture_dir = cobol_dir / cid
        fixture_dir.mkdir(parents=True, exist_ok=True)
        (fixture_dir / "loans.dat").write_text(render_loans_dat(as_of, records), encoding="utf-8", newline="\n")
        (fixture_dir / "expected-fines.dat").write_text(calc["finesDat"], encoding="utf-8", newline="\n")
        (fixture_dir / "expected-overdue-report.txt").write_text(calc["reportText"], encoding="utf-8", newline="\n")

    # Explicit rule assertions on COBOL oracle outputs.
    by_id = {s["id"]: s for s in scenarios}
    assert by_id["COBOL-003"]["expected"]["summary"]["overdueRecords"] == 0
    assert by_id["COBOL-004"]["expected"]["fines"][0]["fineCents"] == 50
    assert by_id["COBOL-005"]["expected"]["fines"][0]["fineCents"] == 2000
    assert by_id["COBOL-006"]["expected"]["fines"][0]["fineCents"] == 2000
    assert by_id["COBOL-006"]["expected"]["fines"][0]["daysOverdue"] == 41
    assert by_id["COBOL-007"]["expected"]["fines"][0]["fineCents"] == 2000
    assert by_id["COBOL-007"]["expected"]["fines"][0]["daysOverdue"] == 400
    assert by_id["COBOL-008"]["expected"]["fines"][0]["fineCents"] == 0
    assert by_id["COBOL-009"]["expected"]["summary"] == {"totalRecords": 6, "overdueRecords": 4, "totalFineCents": 4200}
    assert by_id["COBOL-010"]["expected"]["fines"][2]["fineCents"] == 2000

    # Write scenarios + manifest.
    counts: dict[str, int] = {}
    for scenario in scenarios:
        category = scenario["category"]
        counts[category] = counts.get(category, 0) + 1
        (scenarios_dir / f"{scenario['id']}.json").write_text(compact_json(scenario), encoding="utf-8", newline="\n")

    manifest = {
        "schemaVersion": 1,
        "generatedBy": "scripts/seed/generate_golden_scenarios.py",
        "asOf": snapshot["as_of"],
        "totalScenarios": len(scenarios),
        "javaApiScenarios": sum(1 for s in scenarios if s["category"] != "cobol"),
        "cobolBatchScenarios": counts.get("cobol", 0),
        "byCategory": counts,
        "scenarioIds": [s["id"] for s in scenarios],
    }
    (ROOT / "legacy" / "golden" / "manifest.json").write_text(
        compact_json(manifest), encoding="utf-8", newline="\n"
    )

    # Sample data for legacy/cobol-fines/sample mirrors COBOL-001.
    sample_dir = ROOT / "legacy" / "cobol-fines" / "sample"
    sample_dir.mkdir(parents=True, exist_ok=True)
    src = cobol_dir / "COBOL-001"
    shutil.copyfile(src / "loans.dat", sample_dir / "loans.dat")
    shutil.copyfile(src / "expected-fines.dat", sample_dir / "fines.dat")
    shutil.copyfile(src / "expected-overdue-report.txt", sample_dir / "overdue-report.txt")
    # Also keep the legacy sample input location used by quick manual runs.
    shutil.copyfile(src / "loans.dat", ROOT / "legacy" / "cobol-fines" / "loans.dat")

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
