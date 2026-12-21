#!/usr/bin/env python3
"""Runs the migration twice against a freshly reset legacy seed and records
idempotency + reconciliation evidence.

Note: --reset-legacy resets legacy_db to its seeded base; modern target tables
are not truncated by the migration itself. Run against clean target tables
(services migrated by Flyway, no extra runtime rows) for the documented proof.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs" / "evidence"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-prefix", default="data-reconciliation")
    args = parser.parse_args()
    prefix = args.report_prefix.strip()
    if not prefix or "/" in prefix or "\\" in prefix or ".." in prefix:
        parser.error("--report-prefix must be a simple filename prefix")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    run1 = EVIDENCE / f"{prefix}-run1.json"
    run2 = EVIDENCE / f"{prefix}-run2.json"
    out = EVIDENCE / f"{prefix}.json"
    py = sys.executable
    cmd1 = [py, str(ROOT / "scripts" / "migrate" / "migrate.py"), "--reset-legacy", "--report", str(run1)]
    rc1 = subprocess.run(cmd1, cwd=str(ROOT)).returncode
    if rc1 != 0:
        return rc1
    cmd2 = [py, str(ROOT / "scripts" / "migrate" / "migrate.py"), "--report", str(run2)]
    rc2 = subprocess.run(cmd2, cwd=str(ROOT)).returncode
    if rc2 != 0:
        return rc2
    r1 = json.loads(run1.read_text(encoding="utf-8"))
    r2 = json.loads(run2.read_text(encoding="utf-8"))
    idempotent = r1["tables"] == r2["tables"] and r1["rowsMigrated"] == r2["rowsMigrated"]
    combined = {
        "generatedBy": "scripts/migrate/run_reconciliation.py",
        "runAtUtc": datetime.now(timezone.utc).isoformat(),
        "documentStoreMode": r1.get("documentStoreMode", "mongo"),
        "commands": [
            "python scripts/migrate/run_reconciliation.py",
            "python scripts/migrate/migrate.py --reset-legacy --report docs/evidence/%s-run1.json" % prefix,
            "python scripts/migrate/migrate.py --report docs/evidence/%s-run2.json" % prefix,
        ],
        "run1": r1,
        "run2": r2,
        "idempotentRerun": idempotent,
        "allMatched": r1["allMatched"] and r2["allMatched"],
        "totalMismatches": r1["totalMismatches"] + r2["totalMismatches"],
    }
    out.write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"documentStoreMode": combined["documentStoreMode"],
                      "allMatched": combined["allMatched"], "idempotentRerun": idempotent,
                      "totalMismatches": combined["totalMismatches"], "report": str(out)}, indent=2))
    return 0 if combined["allMatched"] and idempotent else 1


if __name__ == "__main__":
    raise SystemExit(main())
