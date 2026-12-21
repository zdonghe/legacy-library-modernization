#!/usr/bin/env python3
"""Collects real test counts, coverage percentages, endpoint counts and source stats
into docs/evidence/code-metrics.json. All values come from generated reports
(Maven Surefire/Failsafe XML, JaCoCo CSV, Vitest JSON/coverage summary, OpenAPI specs).
"""
from __future__ import annotations

import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
JAVA_MODULES = ["catalog-service", "circulation-service", "fines-service", "notification-service", "api-gateway"]


def parse_junit_dir(directory: Path) -> dict[str, Any]:
    tests = failures = errors = skipped = 0
    seconds = 0.0
    classes: list[str] = []
    if directory.exists():
        for xml in sorted(directory.glob("TEST-*.xml")):
            tree = ET.parse(xml)
            suite = tree.getroot()
            tests += int(float(suite.attrib.get("tests", 0)))
            failures += int(float(suite.attrib.get("failures", 0)))
            errors += int(float(suite.attrib.get("errors", 0)))
            skipped += int(float(suite.attrib.get("skipped", 0)))
            seconds += float(suite.attrib.get("time", 0.0))
            classes.append(suite.attrib.get("name", xml.stem))
    passed = tests - failures - errors - skipped
    return {
        "tests": tests,
        "passed": passed,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "timeSeconds": round(seconds, 3),
        "classes": classes,
    }


def parse_jacoco(csv_path: Path) -> dict[str, Any] | None:
    if not csv_path.exists():
        return None
    totals = {"instruction": [0, 0], "branch": [0, 0], "line": [0, 0], "method": [0, 0]}
    with csv_path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            for key, missed_col, covered_col in (
                ("instruction", "INSTRUCTION_MISSED", "INSTRUCTION_COVERED"),
                ("branch", "BRANCH_MISSED", "BRANCH_COVERED"),
                ("line", "LINE_MISSED", "LINE_COVERED"),
                ("method", "METHOD_MISSED", "METHOD_COVERED"),
            ):
                totals[key][0] += int(row[missed_col])
                totals[key][1] += int(row[covered_col])
    result = {}
    for key, (missed, covered) in totals.items():
        total = missed + covered
        result[f"{key}CoveragePct"] = round(covered / total * 100, 2) if total else 0.0
        result[f"{key}Covered"] = covered
        result[f"{key}Total"] = total
    return result


def count_openapi_endpoints() -> dict[str, Any]:
    specs = {}
    total = 0
    for path in sorted((ROOT / "contracts" / "openapi").glob("*.yaml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        ops = 0
        for item in (spec.get("paths") or {}).values():
            for method in ("get", "post", "put", "patch", "delete"):
                if method in item:
                    ops += 1
        specs[path.name] = ops
        total += ops
    return {"totalOperations": total, "bySpec": specs}


def main() -> int:
    modules: dict[str, Any] = {}
    totals = {"unitTests": 0, "integrationTests": 0, "tests": 0, "passed": 0, "failed": 0}
    for module in JAVA_MODULES:
        target = ROOT / "services" / module / "target"
        unit = parse_junit_dir(target / "surefire-reports")
        integration = parse_junit_dir(target / "failsafe-reports")
        coverage = parse_jacoco(target / "site" / "jacoco" / "jacoco.csv")
        module_total = unit["tests"] + integration["tests"]
        module_passed = unit["passed"] + integration["passed"]
        module_failed = (unit["failures"] + unit["errors"]) + (integration["failures"] + integration["errors"])
        modules[module] = {
            "unitTests": unit,
            "integrationTests": integration,
            "totalTests": module_total,
            "totalPassed": module_passed,
            "totalFailedOrErrored": module_failed,
            "coverage": coverage,
        }
        totals["unitTests"] += unit["tests"]
        totals["integrationTests"] += integration["tests"]
        totals["tests"] += module_total
        totals["passed"] += module_passed
        totals["failed"] += module_failed

    frontend: dict[str, Any] = {}
    vitest_json = ROOT / "docs" / "evidence" / "frontend-tests.json"
    if vitest_json.exists():
        data = json.loads(vitest_json.read_text(encoding="utf-8"))
        frontend["unitTests"] = {
            "tests": data.get("numTotalTests", 0),
            "passed": data.get("numPassedTests", 0),
            "failed": data.get("numFailedTests", 0),
            "suites": data.get("numTotalTestSuites", 0),
        }
    coverage_summary = ROOT / "frontend" / "coverage" / "coverage-summary.json"
    if coverage_summary.exists():
        cov = json.loads(coverage_summary.read_text(encoding="utf-8")).get("total", {})
        frontend["coverage"] = {
            "linesPct": cov.get("lines", {}).get("pct"),
            "statementsPct": cov.get("statements", {}).get("pct"),
            "functionsPct": cov.get("functions", {}).get("pct"),
            "branchesPct": cov.get("branches", {}).get("pct"),
        }
    e2e_file = ROOT / "docs" / "evidence" / "m2-playwright-non-ai.json"
    if e2e_file.exists():
        e2e = json.loads(e2e_file.read_text(encoding="utf-8"))
        frontend["e2e"] = {"expected": e2e.get("stats", {}).get("expected"), "unexpected": e2e.get("stats", {}).get("unexpected"),
                           "flaky": e2e.get("stats", {}).get("flaky"), "skipped": e2e.get("stats", {}).get("skipped")}

    python: dict[str, Any] = {}
    py_cov = ROOT / "services" / "ai-modernization-service" / "coverage.json"
    py_tests = ROOT / "docs" / "evidence" / "python-tests.json"
    if py_tests.exists():
        python = json.loads(py_tests.read_text(encoding="utf-8"))
    elif py_cov.exists():
        data = json.loads(py_cov.read_text(encoding="utf-8"))
        python = {"coverage": data.get("totals", {})}

    legacy_scan_path = ROOT / "docs" / "evidence" / "legacy-scan.json"
    legacy_scan = json.loads(legacy_scan_path.read_text(encoding="utf-8")) if legacy_scan_path.exists() else {}

    report = {
        "generatedBy": "scripts/metrics/collect_code_metrics.py",
        "java": {"modules": modules, "totals": totals},
        "frontend": frontend,
        "python": python,
        "openapi": count_openapi_endpoints(),
        "legacy": legacy_scan.get("totals", {}),
    }
    out = ROOT / "docs" / "evidence" / "code-metrics.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "javaTotals": totals,
        "javaCoverage": {m: (v["coverage"] or {}).get("lineCoveragePct") for m, v in modules.items()},
        "frontend": frontend,
        "openapi": report["openapi"]["totalOperations"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
