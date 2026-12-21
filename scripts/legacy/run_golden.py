#!/usr/bin/env python3
"""Golden baseline runner for the legacy Java monolith and GnuCOBOL fines batch.

Modes:
  --target legacy   runs all 65 Java scenarios against legacy monolith and all
                    10 COBOL scenarios against the compiled GnuCOBOL batch.
  --only-java / --only-cobol restrict scenario categories for debugging.

The modern parity runner (scripts/parity/run_parity.py) reuses the same
scenario catalog, oracle expectations, and HTTP mapping for target modern.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "parity"))

from fixed_width import calculate_fixed_records, parse_fines_dat, render_loans_dat  # noqa: E402
from http_mapping import build_request, normalize_error  # noqa: E402

DEFAULT_DB_URL = "postgresql://postgres@localhost:5432/legacy_db"
DEFAULT_LEGACY_PORT = 18088
WSL_REPO = "/mnt/c/Users/Dong/Documents/Code/job_projects/library-modernization-program"


def load_scenarios(categories: set[str] | None = None) -> list[dict[str, Any]]:
    scenario_dir = ROOT / "legacy" / "golden" / "scenarios"
    scenarios = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(scenario_dir.glob("*.json"))]
    if categories:
        scenarios = [s for s in scenarios if s["category"] in categories]
    return scenarios


def reset_legacy_db(db_url: str) -> None:
    schema_sql = (ROOT / "legacy" / "db" / "01_schema.sql").read_text(encoding="utf-8")
    seed_sql = (ROOT / "legacy" / "db" / "02_seed.sql").read_text(encoding="utf-8")
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(schema_sql)
        conn.execute(seed_sql)


def start_legacy_server(port: int, db_url: str) -> subprocess.Popen[bytes]:
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    jar = ROOT / "legacy" / "monolith" / "target" / "legacy-monolith.jar"
    if not jar.exists():
        raise FileNotFoundError(
            f"{jar} missing. Build with: mvn -f legacy/monolith/pom.xml package -DskipTests"
        )
    jdbc_url = "jdbc:postgresql://localhost:5432/legacy_db"
    if db_url.startswith("postgresql://"):
        # support only the standard local URL used by this project
        jdbc_url = "jdbc:postgresql://" + db_url.split("://", 1)[1].split("@", 1)[-1]
    env = os.environ.copy()
    env.update({
        "LEGACY_MONOLITH_PORT": str(port),
        "LEGACY_DB_URL": jdbc_url,
        "POSTGRES_USER": env.get("POSTGRES_USER", "postgres"),
        "POSTGRES_PASSWORD": env.get("POSTGRES_PASSWORD", ""),
    })
    out = open(runtime / "golden-legacy-server.log", "wb")
    proc = subprocess.Popen(
        ["java", "-jar", str(jar)], cwd=str(ROOT), env=env, stdout=out, stderr=subprocess.STDOUT
    )
    deadline = time.time() + 30
    health = f"http://localhost:{port}/health"
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Legacy server exited early; see {runtime / 'golden-legacy-server.log'}")
        try:
            if httpx.get(health, timeout=1.0).status_code == 200:
                return proc
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    proc.terminate()
    raise TimeoutError("Legacy monolith did not become healthy within 30s")


def run_java_scenario(client: httpx.Client, target: str, base_urls: dict[str, str], scenario: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for idx, step in enumerate(scenario["steps"]):
        req = build_request(target, base_urls, scenario["id"], idx, step["op"], step["params"])
        headers = {}
        if req.idempotency_key:
            headers["Idempotency-Key"] = req.idempotency_key
        response = client.request(req.method, req.url, json=req.body, headers=headers)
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
        if "error" in expect:
            actual_code = normalize_error(target, actual_body)
            if actual_code != expect["error"]:
                errors.append(
                    f"step {idx} {step['op']}: expected error {expect['error']}, got {actual_code}; body={actual_body!r}"
                )
        else:
            if actual_body != expect["body"]:
                errors.append(
                    f"step {idx} {step['op']}: normalized body mismatch; expected={json.dumps(expect['body'], sort_keys=True)[:500]} actual={json.dumps(actual_body, sort_keys=True)[:500]}"
                )
    return errors


def _wsl_path(path: Path) -> str:
    resolved = path.resolve()
    drive = resolved.drive.rstrip(":").lower()
    rest = str(resolved)[len(resolved.drive):].replace("\\", "/")
    return f"/mnt/{drive}{rest}"


def run_cobol_scenario(scenario: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    cid = scenario["id"]
    fixture_dir = ROOT / "legacy" / "golden" / "cobol" / cid
    expected = scenario["expected"]
    out_rel = f"runtime/cobol-golden/{cid}"
    out_dir = ROOT / out_rel
    out_dir.mkdir(parents=True, exist_ok=True)

    # Integrity: committed input fixture and computed input/expected must agree.
    computed_input = render_loans_dat(scenario["input"]["asOf"], scenario["input"]["records"])
    committed_input = (fixture_dir / "loans.dat").read_text(encoding="utf-8")
    if computed_input != committed_input:
        errors.append("committed loans.dat fixture differs from scenario input")
    if (fixture_dir / "expected-fines.dat").read_text(encoding="utf-8") != expected["finesDat"]:
        errors.append("committed expected-fines.dat differs from scenario expected finesDat")
    if (fixture_dir / "expected-overdue-report.txt").read_text(encoding="utf-8") != expected["reportText"]:
        errors.append("committed expected-overdue-report.txt differs from expected reportText")

    if os.name == "nt":
        repo_wsl = _wsl_path(ROOT)
        cmd = [
            "wsl", "-d", "Ubuntu", "--", "bash", "-c",
            f"cd '{repo_wsl}' && bash scripts/legacy/run_cobol_batch.sh legacy/golden/cobol/{cid}/loans.dat {out_rel}",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    else:
        cmd = ["bash", "scripts/legacy/run_cobol_batch.sh", f"legacy/golden/cobol/{cid}/loans.dat", out_rel]
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        errors.append(f"COBOL execution failed rc={proc.returncode}: {proc.stderr[-800:]} {proc.stdout[-400:]}")
        return errors

    fines_text = (out_dir / "fines.dat").read_text(encoding="utf-8")
    report_text = (out_dir / "overdue-report.txt").read_text(encoding="utf-8")
    if fines_text != expected["finesDat"]:
        errors.append(f"fines.dat mismatch: expected={expected['finesDat']!r} actual={fines_text!r}")
    if report_text != expected["reportText"]:
        errors.append(f"overdue-report.txt mismatch: expected={expected['reportText']!r} actual={report_text!r}")
    try:
        parsed = parse_fines_dat(fines_text)
        if parsed != expected["fines"]:
            errors.append("parsed fines records differ from structured expected fines")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"cannot parse fines.dat: {exc}")
    # Recompute expected via fixed-width helper as an extra oracle cross-check.
    recomputed = calculate_fixed_records(scenario["input"]["asOf"], scenario["input"]["records"])
    if recomputed["fines"] != expected["fines"] or recomputed["summary"] != expected["summary"]:
        errors.append("fixed-width oracle disagrees with scenario expected")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["legacy"], default="legacy")
    parser.add_argument("--report", default=str(ROOT / "docs" / "evidence" / "m1-golden-legacy.json"))
    parser.add_argument("--db-url", default=os.environ.get("LEGACY_DATABASE_URL", DEFAULT_DB_URL))
    parser.add_argument("--legacy-port", type=int, default=int(os.environ.get("GOLDEN_LEGACY_PORT", DEFAULT_LEGACY_PORT)))
    parser.add_argument("--only-java", action="store_true")
    parser.add_argument("--only-cobol", action="store_true")
    parser.add_argument("--category", action="append", default=[])
    args = parser.parse_args()

    started = time.time()
    scenarios = load_scenarios(set(args.category) if args.category else None)
    if args.only_cobol:
        scenarios = [s for s in scenarios if s["category"] == "cobol"]
    if args.only_java:
        scenarios = [s for s in scenarios if s["category"] != "cobol"]

    java_scenarios = [s for s in scenarios if s["category"] != "cobol"]
    cobol_scenarios = [s for s in scenarios if s["category"] == "cobol"]
    by_category: dict[str, dict[str, int]] = {}
    failures: list[dict[str, Any]] = []
    passed = 0

    proc: subprocess.Popen[bytes] | None = None
    try:
        if java_scenarios:
            proc = start_legacy_server(args.legacy_port, args.db_url)
        base_urls = {"legacy": f"http://localhost:{args.legacy_port}"}
        with httpx.Client(timeout=10.0) as client:
            for scenario in scenarios:
                category = scenario["category"]
                stats = by_category.setdefault(category, {"total": 0, "passed": 0, "failed": 0})
                stats["total"] += 1
                if category == "cobol":
                    errs = run_cobol_scenario(scenario)
                else:
                    reset_legacy_db(args.db_url)
                    errs = run_java_scenario(client, "legacy", base_urls, scenario)
                if errs:
                    stats["failed"] += 1
                    failures.append({"id": scenario["id"], "category": category, "errors": errs})
                else:
                    stats["passed"] += 1
                    passed += 1
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()

    duration = round(time.time() - started, 3)
    report = {
        "target": args.target,
        "runAtUtc": datetime.now(timezone.utc).isoformat(),
        "durationSeconds": duration,
        "total": len(scenarios),
        "passed": passed,
        "failed": len(failures),
        "javaScenarios": len(java_scenarios),
        "cobolScenarios": len(cobol_scenarios),
        "byCategory": by_category,
        "failures": failures,
        "command": "python scripts/legacy/run_golden.py --target legacy",
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("target", "total", "passed", "failed", "durationSeconds", "byCategory")}, indent=2))
    for failure in failures[:10]:
        print(f"FAIL {failure['id']}: {failure['errors'][0][:500]}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
