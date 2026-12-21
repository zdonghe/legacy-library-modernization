#!/usr/bin/env python3
"""Scans the legacy estate and produces source facts used in assessment docs.

Outputs JSON to docs/evidence/legacy-scan.json (and prints a markdown summary).
No numbers in assessment docs should be hand-maintained when this script can
produce them.
"""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def count_source(path: Path) -> dict[str, int]:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    total = len(lines)
    blank = 0
    comment = 0
    in_block = False
    todo = 0
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            blank += 1
        if re.search(r"\b(TODO|FIXME)\b", raw):
            todo += 1
        if path.suffix in {".java", ".kt"}:
            if in_block:
                comment += 1
                if "*/" in stripped:
                    in_block = False
            elif stripped.startswith("//"):
                comment += 1
            elif stripped.startswith("/*"):
                comment += 1
                if "*/" not in stripped:
                    in_block = True
            elif stripped.startswith("*"):
                comment += 1
        elif path.suffix in {".cob", ".cpy"}:
            if stripped.startswith("*>") or stripped.startswith("*"):
                comment += 1
        elif path.suffix == ".sql":
            if stripped.startswith("--"):
                comment += 1
    return {
        "totalLines": total,
        "blankLines": blank,
        "commentLines": comment,
        "sourceLoc": total - blank - comment,
        "todoFixme": todo,
    }


def scan_files(paths: list[Path], suffixes: set[str]) -> dict[str, Any]:
    stats = {"files": 0, "totalLines": 0, "blankLines": 0, "commentLines": 0, "sourceLoc": 0, "todoFixme": 0}
    per_file = []
    for path in sorted(paths):
        if not path.is_file() or path.suffix not in suffixes:
            continue
        c = count_source(path)
        stats["files"] += 1
        for key in ("totalLines", "blankLines", "commentLines", "sourceLoc", "todoFixme"):
            stats[key] += c[key]
        per_file.append({"path": path.relative_to(ROOT).as_posix(), **c})
    return {**stats, "perFile": per_file}


def scan_monolith() -> dict[str, Any]:
    base = ROOT / "legacy" / "monolith"
    java_files = list((base / "src" / "main" / "java").rglob("*.java"))
    stats = scan_files(java_files, {".java"})
    classes = 0
    for path in java_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        classes += len(re.findall(r"\b(class|interface|enum|record)\s+\w+", text))
    deps = []
    pom = base / "pom.xml"
    if pom.exists():
        tree = ET.parse(pom)
        ns = {"m": "http://maven.apache.org/POM/4.0.0"}
        for dep in tree.getroot().findall(".//m:dependencies/m:dependency", ns):
            g = dep.findtext("m:groupId", default="", namespaces=ns)
            a = dep.findtext("m:artifactId", default="", namespaces=ns)
            v = dep.findtext("m:version", default="", namespaces=ns)
            deps.append(f"{g}:{a}:{v}")
    test_files = [p for p in base.rglob("*") if p.is_file() and ("src/test" in p.as_posix() or p.name.endswith("Test.java"))]
    compiled = list((base / "target").glob("legacy-monolith.jar"))
    return {
        "module": "legacy/monolith",
        "language": "Java (compiled with --release 11 on JDK 21)",
        "javaFiles": stats["files"],
        "classes": classes,
        "totalLines": stats["totalLines"],
        "blankLines": stats["blankLines"],
        "commentLines": stats["commentLines"],
        "sourceLoc": stats["sourceLoc"],
        "todoFixme": stats["todoFixme"],
        "automatedTestFiles": len(test_files),
        "dependencies": deps,
        "packagedJarPresent": bool(compiled),
        "packagedJarBytes": compiled[0].stat().st_size if compiled else 0,
        "perFile": stats["perFile"],
    }


def scan_cobol() -> dict[str, Any]:
    base = ROOT / "legacy" / "cobol-fines"
    files = list(base.rglob("*"))
    stats = scan_files(files, {".cob", ".cpy"})
    tests = [p for p in base.rglob("*") if p.is_file() and "test" in p.name.lower()]
    sample_files = sorted(p.relative_to(ROOT).as_posix() for p in (base / "sample").glob("*") if p.is_file())
    return {
        "module": "legacy/cobol-fines",
        "language": "GnuCOBOL 3.1.2 (free format)",
        **{k: v for k, v in stats.items() if k != "perFile"},
        "automatedTestFiles": len(tests),
        "sampleFiles": sample_files,
        "perFile": stats["perFile"],
    }


def scan_db() -> dict[str, Any]:
    db_dir = ROOT / "legacy" / "db"
    schema = db_dir / "01_schema.sql"
    seed = db_dir / "02_seed.sql"
    schema_stats = count_source(schema)
    seed_text = seed.read_text(encoding="utf-8")
    tables = re.findall(r"CREATE TABLE\s+(\w+)", schema.read_text(encoding="utf-8"), flags=re.IGNORECASE)
    seed_rows = {t: len(re.findall(rf"INSERT INTO {t}\b", seed_text, flags=re.IGNORECASE)) for t in tables}
    return {
        "module": "legacy/db",
        "schemaFile": "legacy/db/01_schema.sql",
        "seedFile": "legacy/db/02_seed.sql",
        "tables": tables,
        "schemaSourceLoc": schema_stats["sourceLoc"],
        "schemaTotalLines": schema_stats["totalLines"],
        "seedInsertStatements": len(re.findall(r"INSERT INTO", seed_text, flags=re.IGNORECASE)),
        "seedRowsByTable": seed_rows,
        "seedFileLines": len(seed_text.splitlines()),
    }


def scan_golden() -> dict[str, Any]:
    golden = ROOT / "legacy" / "golden"
    scenario_files = sorted((golden / "scenarios").glob("*.json"))
    categories: dict[str, int] = {}
    for p in scenario_files:
        s = json.loads(p.read_text(encoding="utf-8"))
        categories[s["category"]] = categories.get(s["category"], 0) + 1
    cobol_fixtures = sorted((golden / "cobol").glob("*/*"))
    snapshot = json.loads((golden / "seed_snapshot.json").read_text(encoding="utf-8"))
    return {
        "module": "legacy/golden",
        "scenarioFiles": len(scenario_files),
        "byCategory": categories,
        "cobolFixtureFiles": len(cobol_fixtures),
        "seedSnapshot": {
            "books": len(snapshot["books"]),
            "members": len(snapshot["members"]),
            "loans": len(snapshot["loans"]),
            "activeLoans": sum(1 for l in snapshot["loans"] if l["status"] == "ACTIVE"),
            "returnedLoans": sum(1 for l in snapshot["loans"] if l["status"] == "RETURNED"),
            "fines": len(snapshot["fines"]),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "legacy-scan.json"))
    args = parser.parse_args()

    monolith = scan_monolith()
    cobol = scan_cobol()
    db = scan_db()
    golden = scan_golden()
    authored_source_loc = monolith["sourceLoc"] + cobol["sourceLoc"] + db["schemaSourceLoc"]
    result = {
        "scanner": "scripts/assessment/scan_legacy.py",
        "locDefinition": "sourceLoc = total lines - blank lines - comment-only lines (line-based heuristic)",
        "monolith": monolith,
        "cobol": cobol,
        "db": db,
        "golden": golden,
        "totals": {
            "legacyAuthoredSourceLoc": authored_source_loc,
            "legacyJavaSourceLoc": monolith["sourceLoc"],
            "legacyCobolSourceLoc": cobol["sourceLoc"],
            "legacySchemaSourceLoc": db["schemaSourceLoc"],
            "legacyJavaClasses": monolith["classes"],
            "legacyTodoFixme": monolith["todoFixme"] + cobol["todoFixme"],
            "legacyAutomatedTestFiles": monolith["automatedTestFiles"] + cobol["automatedTestFiles"],
            "goldenScenarios": golden["scenarioFiles"],
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"out": str(out.relative_to(ROOT)), **result["totals"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
