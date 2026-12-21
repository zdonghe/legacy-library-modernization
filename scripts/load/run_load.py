#!/usr/bin/env python3
"""Runs k6 catalog search and circulation checkout/renew/return load tests against
the local gateway, saves raw k6 JSON summaries and a compact metrics evidence file.

Requires local stack (gateway, Keycloak, services, Kafka/Postgres) running.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
from fixtures import reset_all_base_state  # noqa: E402

EVIDENCE = ROOT / "docs" / "evidence"


def find_k6() -> str:
    explicit = os.environ.get("K6_BIN")
    if explicit and Path(explicit).exists():
        return explicit
    which = shutil.which("k6")
    if which:
        return which
    tools = os.environ.get("LIBRARY_TOOLS_DIR", "")
    if tools:
        candidate = Path(tools) / "extracted" / "k6" / "k6-v2.4.0-windows-amd64" / "k6.exe"
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("k6 binary not found; set K6_BIN")


def summarize(data: dict[str, Any], duration_seconds: float) -> dict[str, Any]:
    metrics = data.get("metrics", {})
    def metric(name: str, key: str, default: Any = None) -> Any:
        return metrics.get(name, {}).get("values", {}).get(key, default)
    passed_checks = metric("checks", "passes", 0)
    failed_checks = metric("checks", "fails", 0)
    thresholds = {}
    for name in ("http_req_failed", "http_req_duration", "checks"):
        entries = metrics.get(name, {}).get("thresholds", {})
        thresholds[name] = all(entry.get("ok", False) for entry in entries.values()) if entries else True
    return {
        "durationSeconds": round(duration_seconds, 2),
        "iterations": metric("iterations", "count", 0),
        "httpRequests": metric("http_reqs", "count", 0),
        "requestsPerSecond": round(metric("http_reqs", "rate", 0.0), 2),
        "p50Ms": round(metric("http_req_duration", "med", 0.0), 2),
        "p95Ms": round(metric("http_req_duration", "p(95)", 0.0), 2),
        "p99Ms": round(metric("http_req_duration", "p(99)", 0.0), 2),
        "avgMs": round(metric("http_req_duration", "avg", 0.0), 2),
        "errorRate": round(metric("http_req_failed", "rate", 0.0), 6),
        "checksPassed": passed_checks,
        "checksFailed": failed_checks,
        "checksRate": round(passed_checks / max(1, passed_checks + failed_checks), 6),
        "thresholds": thresholds,
    }


def run_k6(k6: str, script: str, out_json: Path, env: dict[str, str], duration: int) -> tuple[dict[str, Any], float, str, int]:
    full_env = os.environ.copy()
    full_env.update(env)
    full_env["K6_SUMMARY_OUT"] = str(out_json)
    started = time.time()
    proc = subprocess.run([k6, "run", script], cwd=str(ROOT), env=full_env, capture_output=True, text=True, timeout=duration + 120)
    elapsed = time.time() - started
    if proc.returncode != 0:
        print(proc.stdout[-2000:])
        print(proc.stderr[-2000:], file=sys.stderr)
    if not out_json.exists():
        raise RuntimeError(f"k6 did not produce {out_json}")
    data = json.loads(out_json.read_text(encoding="utf-8"))
    # k6 saves setup() return data (short-lived local Keycloak tokens) in the raw
    # summary. Redact bearer tokens before writing evidence to disk.
    import re as _re
    data.pop("setup_data", None)
    redacted = _re.sub(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "REDACTED_JWT", json.dumps(data))
    data = json.loads(redacted)
    out_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return data, elapsed, proc.stderr[-1500:], proc.returncode


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    k6 = find_k6()
    duration = int(os.environ.get("K6_DURATION_SECONDS", "30"))
    common = {
        "K6_BASE_URL": os.environ.get("GATEWAY_BASE_URL", "http://localhost:8080"),
        "KEYCLOAK_URL": os.environ.get("KEYCLOAK_URL", "http://localhost:8090"),
        "K6_DURATION": f"{duration}s",
    }
    evidence: dict[str, Any] = {
        "runAtUtc": datetime.now(timezone.utc).isoformat(),
        "environment": "local native stack (gateway 8080, 5 Java services, Keycloak 26.4, PostgreSQL 17.6, Kafka 3.9, MongoDB 7.0)",
        "k6Version": subprocess.run([k6, "version"], capture_output=True, text=True).stdout.strip(),
        "tests": {},
    }
    ok = True

    reset_all_base_state()
    catalog_out = EVIDENCE / "m3-k6-catalog-raw.json"
    data, elapsed, stderr, rc = run_k6(
        k6, "scripts/load/catalog-search.js", catalog_out,
        {**common, "K6_CATALOG_VUS": os.environ.get("K6_CATALOG_VUS", "20")}, duration,
    )
    catalog_summary = summarize(data, elapsed)
    catalog_vus = os.environ.get("K6_CATALOG_VUS", "20")
    evidence["tests"]["catalogSearch"] = {
        **catalog_summary,
        "script": "scripts/load/catalog-search.js",
        "command": f"k6 run scripts/load/catalog-search.js (K6_DURATION={duration}s, K6_CATALOG_VUS={catalog_vus})",
        "rawSummary": str(catalog_out.relative_to(ROOT)),
        "exitCode": rc,
    }
    ok = ok and rc == 0 and all(catalog_summary["thresholds"].values())

    reset_all_base_state()
    circ_out = EVIDENCE / "m3-k6-circulation-raw.json"
    circ_vus = os.environ.get("K6_CIRCULATION_VUS", "4")
    data, elapsed, stderr, rc = run_k6(
        k6, "scripts/load/circulation-flow.js", circ_out,
        {**common, "K6_CIRCULATION_VUS": circ_vus}, duration,
    )
    circ_summary = summarize(data, elapsed)
    evidence["tests"]["circulationFlow"] = {
        **circ_summary,
        "script": "scripts/load/circulation-flow.js",
        "command": f"k6 run scripts/load/circulation-flow.js (K6_DURATION={duration}s, K6_CIRCULATION_VUS={circ_vus})",
        "rawSummary": str(circ_out.relative_to(ROOT)),
        "exitCode": rc,
    }
    ok = ok and rc == 0 and all(circ_summary["thresholds"].values())

    evidence["allThresholdsPassed"] = ok
    evidence["command"] = "python scripts/load/run_load.py"
    out = EVIDENCE / "m3-load.json"
    out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk not in ("rawSummary",)} for k, v in evidence["tests"].items()}, indent=2))
    print(json.dumps({"allThresholdsPassed": ok, "report": str(out.relative_to(ROOT))}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
