#!/usr/bin/env python3
"""Runs all 65 Java golden scenarios through a second gateway instance in
parallel mode, which mirrors requests to both modern services and the legacy
monolith, records normalized diffs, and returns the modern response.

Evidence: docs/evidence/m2-parallel-gateway.json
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))
sys.path.insert(0, str(ROOT / "scripts" / "legacy"))

from fixtures import reset_all_base_state  # noqa: E402
from http_mapping import build_request, normalize_error  # noqa: E402
from run_golden import load_scenarios  # noqa: E402
from run_parity import get_token  # noqa: E402

GATEWAY_PORT = int(os.environ.get("PARALLEL_GATEWAY_PORT", "18080"))
GATEWAY_URL = f"http://localhost:{GATEWAY_PORT}"


def start_gateway() -> subprocess.Popen[bytes]:
    jar = ROOT / "services" / "api-gateway" / "target" / "api-gateway-1.0.0-exec.jar"
    if not jar.exists():
        raise FileNotFoundError(f"{jar} missing; build services first")
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update({
        "API_GATEWAY_PORT": str(GATEWAY_PORT),
        "STRANGLER_CATALOG_MODE": "parallel",
        "STRANGLER_CIRCULATION_MODE": "parallel",
        "STRANGLER_FINES_MODE": "parallel",
        "CATALOG_SERVICE_URL": "http://localhost:8081",
        "CIRCULATION_SERVICE_URL": "http://localhost:8082",
        "FINES_SERVICE_URL": "http://localhost:8083",
        "NOTIFICATION_SERVICE_URL": "http://localhost:8084",
        "LEGACY_BASE_URL": "http://localhost:8088",
        "OIDC_ISSUER_URI": os.environ.get("OIDC_ISSUER_URI", "http://localhost:8090/realms/library"),
        "OTEL_TRACING_SAMPLE_RATE": "0.0",
        "GATEWAY_RATE_LIMIT_RPM": "60000",
        "GATEWAY_RATE_LIMIT_BURST": "5000",
    })
    log = open(runtime / "parallel-gateway.log", "wb")
    proc = subprocess.Popen(["java", "-jar", str(jar)], cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.time() + 60
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("Parallel gateway exited early; see runtime/parallel-gateway.log")
        try:
            if httpx.get(f"{GATEWAY_URL}/actuator/health", timeout=1.0).status_code == 200:
                return proc
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    proc.terminate()
    raise TimeoutError("Parallel gateway did not start within 60s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default=str(ROOT / "docs" / "evidence" / "m2-parallel-gateway.json"))
    args = parser.parse_args()
    started = time.time()
    scenarios = [s for s in load_scenarios() if s["category"] != "cobol"]
    proc: subprocess.Popen[bytes] | None = None
    failures: list[dict[str, Any]] = []
    passed = 0
    total_steps = 0

    try:
        proc = start_gateway()
        with httpx.Client(timeout=20.0) as client:
            token = get_token(client)
            auth = {"Authorization": f"Bearer {token}"}
            # Clear any previous in-memory diffs on this gateway instance.
            client.delete(f"{GATEWAY_URL}/api/v1/gateway/parallel-run/diffs", headers=auth, timeout=10.0)
            for scenario in scenarios:
                reset_all_base_state()
                scenario_errors: list[str] = []
                base_urls = {"catalog": GATEWAY_URL, "circulation": GATEWAY_URL, "fines": GATEWAY_URL}
                for idx, step in enumerate(scenario["steps"]):
                    total_steps += 1
                    req = build_request("modern", base_urls, scenario["id"], idx, step["op"], step["params"])
                    headers = dict(auth)
                    if req.idempotency_key:
                        headers["Idempotency-Key"] = req.idempotency_key
                    response = client.request(req.method, req.url, json=req.body, headers=headers)
                    if response.headers.get("X-Parallel-Run") != "true":
                        scenario_errors.append(f"step {idx}: missing X-Parallel-Run=true header")
                    try:
                        actual_body = response.json()
                    except ValueError:
                        actual_body = response.text
                    expect = step["expect"]
                    if response.status_code != expect["status"]:
                        scenario_errors.append(f"step {idx}: expected status {expect['status']}, got {response.status_code}; body={actual_body!r}")
                        continue
                    if "error" in expect:
                        code = normalize_error("modern", actual_body)
                        if code != expect["error"]:
                            scenario_errors.append(f"step {idx}: expected error {expect['error']}, got {code}")
                    elif actual_body != expect["body"]:
                        scenario_errors.append(f"step {idx}: body mismatch; expected={json.dumps(expect['body'], sort_keys=True)[:400]} actual={json.dumps(actual_body, sort_keys=True)[:400]}")
                if scenario_errors:
                    failures.append({"id": scenario["id"], "errors": scenario_errors})
                else:
                    passed += 1
            summary_response = client.get(f"{GATEWAY_URL}/api/v1/gateway/parallel-run/diffs", headers=auth)
            summary_response.raise_for_status()
            gateway_summary = summary_response.json()
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()

    comparisons = gateway_summary.get("totalComparisons", 0) if "gateway_summary" in locals() else 0
    mismatches = gateway_summary.get("mismatchCount", 0) if "gateway_summary" in locals() else total_steps
    diffs = gateway_summary.get("diffs", []) if "gateway_summary" in locals() else []
    report = {
        "runAtUtc": datetime.now(timezone.utc).isoformat(),
        "durationSeconds": round(time.time() - started, 3),
        "gatewayMode": "parallel",
        "total": len(scenarios),
        "passed": passed,
        "failed": len(failures),
        "totalSteps": total_steps,
        "comparisons": comparisons,
        "mismatches": mismatches,
        "matched": passed == len(scenarios) and comparisons == total_steps and mismatches == 0,
        "gatewaySummary": {"totalComparisons": comparisons, "mismatchCount": mismatches, "retainedDiffs": len(diffs)},
        "mismatchDetails": [d for d in diffs if not d.get("matched")][:20],
        "failures": failures,
        "command": "python scripts/parity/run_parallel_gateway.py",
    }
    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("passed", "total", "totalSteps", "comparisons", "mismatches", "matched", "durationSeconds")}, indent=2))
    for failure in failures[:5]:
        print(f"FAIL {failure['id']}: {failure['errors'][0][:500]}")
    return 0 if report["matched"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
