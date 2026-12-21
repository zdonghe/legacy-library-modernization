#!/usr/bin/env python3
"""Writes legacy/db/02_seed.sql and legacy/golden/seed_snapshot.json from the deterministic seed."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "seed"))

from library_seed import build_seed, render_seed_sql, seed_to_dict  # noqa: E402


def main() -> int:
    seed = build_seed()
    db_dir = ROOT / "legacy" / "db"
    golden_dir = ROOT / "legacy" / "golden"
    db_dir.mkdir(parents=True, exist_ok=True)
    golden_dir.mkdir(parents=True, exist_ok=True)
    (db_dir / "02_seed.sql").write_text(render_seed_sql(seed), encoding="utf-8", newline="\n")
    snapshot = seed_to_dict(seed)
    (golden_dir / "seed_snapshot.json").write_text(
        json.dumps(snapshot, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    active = sum(1 for l in seed.loans if l.status == "ACTIVE")
    returned = len(seed.loans) - active
    print(f"books={len(seed.books)} members={len(seed.members)} loans={len(seed.loans)} "
          f"active={active} returned={returned} fines={len(seed.fines)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
