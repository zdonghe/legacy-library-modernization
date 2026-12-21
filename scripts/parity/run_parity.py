#!/usr/bin/env python3
"""Parity runner: all 75 golden scenarios against modern services + COBOL rules.

- 65 Java/API scenarios call modern catalog/circulation/fines services directly
  with a Keycloak LIBRARIAN token and are compared to the golden expectations.
- 10 COBOL batch scenarios run the GnuCOBOL executable against committed
  fixtures, verify its exact output, then send the same fixed-width loans.dat
  to modern fines-service /batch-preview and compare fines + summary.

Evidence: docs/evidence/m2-parity.json and docs/migration/parity.md.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))
sys.path.insert(0, str(ROOT / "scripts" / "legacy"))

from fixtures import pg_urls, reset_all_base_state  # noqa: E402
from fixed_width import render_loans_dat  # noqa: E402
from http_mapping import build_request, normalize_error  # noqa: E402
from run_golden import load_scenarios, run_cobol_scenario  # noqa: E402

KEYCLOAK_URL = os.environ.get("KEYCLOAK_URL", "http://localhost:8090")
LIBRARIAN_USERNAME = os.environ.get("LIBRARIAN_USERNAME", "librarian-001")
LIBRARIAN_PASSWORD = os.environ.get("LIBRARIAN_PASSWORD", "library-librarian-dev")
MODERN_BASE_URLS = {
    "catalog": os.environ.get("CATALOG_SERVICE_URL", "http://localhost:8081"),
    "circulation": os.environ.get("CIRCULATION_SERVICE_URL", "http://localhost:8082"),
    "fines": os.environ.get("FINES_SERVICE_URL", "http://localhost:8083"),
}


def get_token(client: httpx.Client, username: str = LIBRARIAN_USERNAME, password: str = LIBRARIAN_PASSWORD) -> str:
    response = client.post(
        f"{KEYCLOAK_URL}/realms/library/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": "library-web", "username": username, "password": password},
        timeout=15.0,
    )
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError(f"No access_token returned for {username}")
    return token


def run_modern_scenario(client: httpx.Client, token: str, scenario: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    base_urls = dict(MODERN_BASE_URLS)
    for idx, step in enumerate(scenario["steps"]):
        req = build_request("modern", base_urls, scenario["id"], idx, step["op"], step["params"])
        headers = {"Authorization": f"Bearer {token}"}
        if req.idempotency_key:
            headers["Idempotency-Key"] = req.idempotency_key
        try:
            response = client.request(req.method, req.url, json=req.body, headers=headers, timeout=15.0)
        except httpx.HTTPError as exc:
            errors.append(f"step {idx} {step['op']}: HTTP error {exc}")
            continue
        try:
            actual_body = response.json()
        except ValueError:
            actual_body = response.text
        expect = step["expect"]
        if response.status_code != expect["status"]:
            errors.append(
                f"step {idx} {step['op']}: expected status {expect['status']}, got {response.status_code}; body={actual_body!r}"
            )
            continue
        content_type = response.headers.get("content-type", "")
        if "error" in expect:
            actual_code = normalize_error("modern", actual_body)
            if actual_code != expect["error"]:
                errors.append(
                    f"step {idx} {step['op']}: expected error {expect['error']}, got {actual_code}; body={actual_body!r}"
                )
            if "application/problem+json" not in content_type:
                errors.append(f"step {idx} {step['op']}: error response is not RFC 7807 problem+json (content-type={content_type})")
        else:
            if actual_body != expect["body"]:
                errors.append(
                    f"step {idx} {step['op']}: body mismatch; expected={json.dumps(expect['body'], sort_keys=True)[:600]} "
                    f"actual={json.dumps(actual_body, sort_keys=True)[:600]}"
                )
    return errors


def run_cobol_modern_scenario(client: httpx.Client, token: str, scenario: dict[str, Any]) -> list[str]:
    errors = run_cobol_scenario(scenario)  # verifies actual GnuCOBOL output against fixtures + oracle
    loans_dat = render_loans_dat(scenario["input"]["asOf"], scenario["input"]["records"])
    base = MODERN_BASE_URLS["fines"].rstrip("/")
    try:
        response = client.post(f"{base}/api/v1/fines/batch-preview", json={"loansData": loans_dat},
                               headers={"Authorization": f"Bearer {token}"}, timeout=15.0)
    except httpx.HTTPError as exc:
        errors.append(f"modern batch-preview HTTP error: {exc}")
        return errors
    if response.status_code != 200:
        errors.append(f"modern batch-preview expected 200, got {response.status_code}: {response.text[:300]}")
        return errors
    actual = response.json()
    expected = scenario["expected"]
    if actual.get("asOf") != scenario["input"]["asOf"]:
        errors.append(f"modern batch-preview asOf expected {scenario['input']['asOf']}, got {actual.get('asOf')}")
    if actual.get("fines") != expected["fines"]:
        errors.append("modern batch-preview fines differ from COBOL golden fines")
    if actual.get("summary") != expected["summary"]:
        errors.append(f"modern batch-preview summary expected {expected['summary']}, got {actual.get('summary')}")
    return errors


def write_parity_doc(report: dict[str, Any], legacy_report_path: Path, out_path: Path) -> None:
    legacy = json.loads(legacy_report_path.read_text(encoding="utf-8")) if legacy_report_path.exists() else None
    lines = [
        "# Parity Report (Legacy Baseline vs Modern Services vs COBOL Rules)",
        "",
        "Generated by `python scripts/parity/run_parity.py` from actual local execution. All numbers below come from",
        "`docs/evidence/m1-golden-legacy.json`, `docs/evidence/m2-parity.json`, and `docs/evidence/m2-parallel-gateway.json`.",
        "",
        "## Summary",
        "",
        "| Target | Scenarios passed | Total | Mismatches | Evidence |",
        "|---|---:|---:|---:|---|",
    ]
    if legacy:
        lines.append(f"| Legacy monolith + GnuCOBOL baseline | {legacy['passed']} | {legacy['total']} | {legacy['failed']} | `docs/evidence/m1-golden-legacy.json` |")
    lines.append(f"| Modern Java services + modern fines COBOL parity | {report['passed']} | {report['total']} | {report['failed']} | `docs/evidence/m2-parity.json` |")
    lines += [
        "",
        f"- Parity run at (UTC): {report['runAtUtc']}",
        f"- Duration: {report['durationSeconds']} s",
        f"- Java/API scenarios: {report['passed'] if report['failed'] == 0 else 'see report'} (total {report['javaScenarios']})",
        f"- COBOL batch scenarios: total {report['cobolScenarios']} (actual GnuCOBOL execution + modern `fines-service` `/batch-preview` comparison)",
        f"- Golden expectation source: independent Python oracle (`scripts/parity/oracle.py`, `scripts/parity/fixed_width.py`) + explicit rule assertions in `scripts/seed/generate_golden_scenarios.py`.",
        "",
        "## Per-category results (modern run)",
        "",
        "| Category | Total | Passed | Failed |",
        "|---|---:|---:|---:|",
    ]
    for category, stats in sorted(report["byCategory"].items()):
        lines.append(f"| {category} | {stats['total']} | {stats['passed']} | {stats['failed']} |")
    lines += [
        "",
        "## Parallel-run through gateway",
        "",
    ]
    parallel_path = ROOT / "docs" / "evidence" / "m2-parallel-gateway.json"
    if parallel_path.exists():
        parallel = json.loads(parallel_path.read_text(encoding="utf-8"))
        lines += [
            f"- Scenarios: {parallel['passed']}/{parallel['total']} responses matched expected modern output through the gateway in parallel mode.",
            f"- Mirror comparisons recorded by gateway: {parallel['comparisons']} total, {parallel['mismatches']} mismatches.",
            f"- Evidence: `docs/evidence/m2-parallel-gateway.json`.",
        ]
    else:
        lines.append("- Parallel gateway run evidence not found yet (run `python scripts/parity/run_parallel_gateway.py`).")
    lines += [
        "",
        "## Mismatch details",
        "",
    ]
    if not report["failures"]:
        lines.append("None. 0 mismatches on the modern run.")
    else:
        for failure in report["failures"]:
            lines.append(f"- **{failure['id']}**: " + "; ".join(failure["errors"])[:800])
    lines += [
        "",
        "## Notes and limitations",
        "",
        "- Modern services are called directly with a real Keycloak JWT (librarian role) because the gateway externally only exposes `/api/v1/**`; gateway routing/auth/parallel behavior is covered separately by tests and `scripts/parity/run_parallel_gateway.py`.",
        "- Every Java scenario resets `legacy_db` to its deterministic seed and copies the same base state into `catalog_db`, `circulation_db`, and `fines_db` before execution, so scenario order is irrelevant and dates are fixed (canonical as-of 2020-03-15).",
        "- The 10 COBOL scenarios run the compiled GnuCOBOL program (`FINESCALC`) and compare exact fixed-width `fines.dat` and `overdue-report.txt` output before comparing the modern fines preview endpoint.",
        "- This is a small self-authored proof-of-concept; parity covers the documented fictional rule set, not an enterprise estate.",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default=str(ROOT / "docs" / "evidence" / "m2-parity.json"))
    parser.add_argument("--doc", default=str(ROOT / "docs" / "migration" / "parity.md"))
    parser.add_argument("--only-java", action="store_true")
    parser.add_argument("--only-cobol", action="store_true")
    parser.add_argument("--no-reset", action="store_true")
    args = parser.parse_args()

    started = time.time()
    scenarios = load_scenarios()
    if args.only_java:
        scenarios = [s for s in scenarios if s["category"] != "cobol"]
    if args.only_cobol:
        scenarios = [s for s in scenarios if s["category"] == "cobol"]
    java_count = sum(1 for s in scenarios if s["category"] != "cobol")
    cobol_count = len(scenarios) - java_count
    by_category: dict[str, dict[str, int]] = {}
    failures: list[dict[str, Any]] = []
    passed = 0

    with httpx.Client() as client:
        token = get_token(client)
        for scenario in scenarios:
            category = scenario["category"]
            stats = by_category.setdefault(category, {"total": 0, "passed": 0, "failed": 0})
            stats["total"] += 1
            if category == "cobol":
                errs = run_cobol_modern_scenario(client, token, scenario)
            else:
                if not args.no_reset:
                    reset_all_base_state()
                errs = run_modern_scenario(client, token, scenario)
            if errs:
                stats["failed"] += 1
                failures.append({"id": scenario["id"], "category": category, "errors": errs})
            else:
                stats["passed"] += 1
                passed += 1

    duration = round(time.time() - started, 3)
    report = {
        "target": "modern",
        "runAtUtc": datetime.now(timezone.utc).isoformat(),
        "durationSeconds": duration,
        "total": len(scenarios),
        "passed": passed,
        "failed": len(failures),
        "javaScenarios": java_count,
        "cobolScenarios": cobol_count,
        "byCategory": by_category,
        "failures": failures,
        "command": "python scripts/parity/run_parity.py",
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_parity_doc(report, ROOT / "docs" / "evidence" / "m1-golden-legacy.json", Path(args.doc))
    print(json.dumps({k: report[k] for k in ("target", "total", "passed", "failed", "durationSeconds", "byCategory")}, indent=2))
    for failure in failures[:10]:
        print(f"FAIL {failure['id']}: {failure['errors'][0][:600]}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
