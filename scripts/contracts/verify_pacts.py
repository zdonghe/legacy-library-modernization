#!/usr/bin/env python3
"""Pact-format provider verifier for the local stack.

The Pact JS consumer tests produce Pact-format JSON contracts. Because no Pact
Broker/CLI is installed in this local-only environment, this script replays each
interaction against the real provider (API gateway or direct service) using a
real Keycloak JWT and verifies HTTP status plus exact JSON body. It is a
lightweight verifier for the interaction shapes used by this repository, not
the official Pact verifier CLI.

Writes docs/evidence/m2-pact-provider.json.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pymongo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
PACT_DIR = ROOT / "contracts" / "pact"
sys.path.insert(0, str(ROOT / "scripts" / "migrate"))
sys.path.insert(0, str(ROOT / "scripts" / "parity"))

from fixtures import pg_urls, reset_all_base_state  # noqa: E402
from run_parity import get_token  # noqa: E402

PROVIDERS = {
    "api-gateway": {"base_url": os.environ.get("GATEWAY_BASE_URL", "http://localhost:8080")},
    "catalog-service": {"base_url": os.environ.get("CATALOG_SERVICE_URL", "http://localhost:8081")},
    "circulation-service": {"base_url": os.environ.get("CIRCULATION_SERVICE_URL", "http://localhost:8082")},
    "fines-service": {"base_url": os.environ.get("FINES_SERVICE_URL", "http://localhost:8083")},
    "notification-service": {"base_url": os.environ.get("NOTIFICATION_SERVICE_URL", "http://localhost:8084")},
}



def load_pacts() -> list[tuple[Path, dict[str, Any]]]:
    pacts = []
    for path in sorted(PACT_DIR.glob("*.json")):
        pacts.append((path, json.loads(path.read_text(encoding="utf-8"))))
    return pacts


def reset_provider_state(provider: str) -> None:
    reset_all_base_state()
    if provider in {"api-gateway", "notification-service"}:
        mongo = pymongo.MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
        mongo.drop_database(os.environ.get("MONGO_NOTIFICATIONS_DB", "library_notifications"))
        mongo.drop_database(os.environ.get("MONGO_AUDIT_DB", "library_audit"))


def token_for_request(client: httpx.Client, path: str, expected_body: Any) -> str:
    if (path.startswith("/api/v1/fines/me") or path.startswith("/api/v1/notifications/me")
            or path == "/api/v1/circulation/me" or path.startswith("/api/v1/circulation/me/")):
        member_id = 1
        if isinstance(expected_body, dict):
            items = expected_body.get("items")
            if isinstance(items, list) and items and isinstance(items[0], dict) and "memberId" in items[0]:
                member_id = int(items[0]["memberId"])
        return get_token(client, f"member-{member_id:03d}", "library-member-dev")
    return get_token(client, "librarian-001", "library-librarian-dev")


def build_url(base: str, request: dict[str, Any]) -> str:
    path = request["path"]
    query = request.get("query")
    if not query:
        return base.rstrip("/") + path
    if isinstance(query, str):
        qs = query
    else:
        from urllib.parse import urlencode
        pairs = []
        for key, value in query.items():
            if isinstance(value, list):
                for v in value:
                    pairs.append((key, v))
            else:
                pairs.append((key, value))
        qs = urlencode(pairs)
    return base.rstrip("/") + path + ("?" + qs if qs else "")


def main() -> int:
    pacts = load_pacts()
    results: list[dict[str, Any]] = []
    with httpx.Client(timeout=20.0) as client:
        for path, pact in pacts:
            consumer = pact["consumer"]["name"]
            provider_name = pact["provider"]["name"]
            if provider_name not in PROVIDERS:
                results.append({"file": path.name, "provider": provider_name, "passed": False, "error": "Unknown provider"})
                continue
            base = PROVIDERS[provider_name]["base_url"]
            for interaction in pact.get("interactions", []):
                reset_provider_state(provider_name)
                request = interaction["request"]
                expected = interaction["response"]
                headers = {k: v for k, v in (request.get("headers") or {}).items()}
                # Substitute real Keycloak JWT; keep Content-Type and Idempotency-Key values.
                headers["Authorization"] = f"Bearer {token_for_request(client, request['path'], expected.get('body'))}"
                url = build_url(base, request)
                body = request.get("body")
                method = request["method"]
                try:
                    resp = client.request(method, url, headers=headers, json=body if body is not None else None)
                    actual_body = resp.json() if resp.content else None
                except Exception as exc:  # noqa: BLE001
                    results.append({"file": path.name, "consumer": consumer, "provider": provider_name,
                                    "description": interaction.get("description"), "passed": False, "error": str(exc)})
                    continue
                status_ok = resp.status_code == expected["status"]
                body_ok = actual_body == expected.get("body")
                results.append({
                    "file": path.name, "consumer": consumer, "provider": provider_name,
                    "description": interaction.get("description"), "method": method, "path": request["path"],
                    "expectedStatus": expected["status"], "actualStatus": resp.status_code,
                    "statusMatch": status_ok, "bodyMatch": body_ok, "passed": status_ok and body_ok,
                    "mismatch": None if (status_ok and body_ok) else {
                        "expectedBody": expected.get("body"), "actualBody": actual_body,
                    },
                })
    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    report = {
        "verifiedAtUtc": datetime.now(timezone.utc).isoformat(),
        "verifier": "scripts/contracts/verify_pacts.py (lightweight Pact-format replay verifier; see docstring)",
        "pactFiles": len(pacts),
        "interactionsTotal": total,
        "interactionsPassed": passed,
        "interactionsFailed": total - passed,
        "allPassed": passed == total and total > 0,
        "results": results,
    }
    out = ROOT / "docs" / "evidence" / "m2-pact-provider.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("pactFiles", "interactionsTotal", "interactionsPassed", "interactionsFailed", "allPassed")}, indent=2))
    for r in results:
        if not r.get("passed"):
            print("FAIL", r.get("provider"), r.get("description"), r.get("actualStatus"), str(r.get("mismatch") or r.get("error"))[:400])
    return 0 if report["allPassed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
