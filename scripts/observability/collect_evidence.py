#!/usr/bin/env python3
"""Collects local observability evidence from real traffic:
  - OpenTelemetry Collector file exporter traces (runtime/otel/traces.json)
  - Prometheus targets, loaded rules and PromQL samples
  - Grafana health and provisioned dashboard listing

Writes docs/evidence/m3-observability.json. Run after load/E2E traffic while the
local observability stack is running.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
TRACE_FILE = ROOT / "runtime" / "otel" / "traces.json"
PROMETHEUS = "http://localhost:9090"
GRAFANA = "http://localhost:3000"


def attr_value(value: dict[str, Any]) -> Any:
    for key in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if key in value:
            return value[key]
    return None


def parse_traces() -> dict[str, Any]:
    if not TRACE_FILE.exists():
        return {"error": f"{TRACE_FILE} not found"}
    service_spans: Counter[str] = Counter()
    trace_services: dict[str, set[str]] = defaultdict(set)
    trace_spans: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total_spans = 0
    lines = 0
    candidate: str | None = None
    with TRACE_FILE.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            lines += 1
            try:
                batch = json.loads(line)
            except json.JSONDecodeError:
                continue
            for resource_span in batch.get("resourceSpans", []):
                service = "unknown"
                for attr in resource_span.get("resource", {}).get("attributes", []):
                    if attr.get("key") == "service.name":
                        service = str(attr_value(attr.get("value", {})) or "unknown")
                for scope_span in resource_span.get("scopeSpans", []):
                    for span in scope_span.get("spans", []):
                        trace_id = span.get("traceId", "")
                        total_spans += 1
                        service_spans[service] += 1
                        trace_services[trace_id].add(service)
                        if len(trace_spans[trace_id]) < 30:
                            trace_spans[trace_id].append({
                                "service": service,
                                "name": span.get("name"),
                                "spanId": span.get("spanId"),
                                "parentSpanId": span.get("parentSpanId"),
                                "kind": span.get("kind"),
                                "startTimeUnixNano": span.get("startTimeUnixNano"),
                                "endTimeUnixNano": span.get("endTimeUnixNano"),
                                "status": span.get("status", {}),
                                "attributes": {
                                    a.get("key"): attr_value(a.get("value", {}))
                                    for a in span.get("attributes", [])
                                    if a.get("key") in ("http.request.method", "http.response.status_code", "url.path", "http.route", "server.address")
                                },
                            })
            if candidate is None:
                for trace_id, services in trace_services.items():
                    if "api-gateway" in services and len(services) >= 2 and len(trace_spans[trace_id]) >= 2:
                        candidate = trace_id
                        break
    # Re-scan if needed: candidate may have been found from earlier lines; groups may complete later.
    if candidate is None:
        for trace_id, services in trace_services.items():
            if len(services) >= 2:
                candidate = trace_id
                break
    sample_spans = sorted(trace_spans.get(candidate, []), key=lambda s: int(s.get("startTimeUnixNano") or 0)) if candidate else []
    return {
        "traceFile": str(TRACE_FILE.relative_to(ROOT)),
        "fileSizeBytes": TRACE_FILE.stat().st_size,
        "batchLinesParsed": lines,
        "totalSpans": total_spans,
        "spansByService": dict(service_spans.most_common()),
        "uniqueTraceIds": len(trace_services),
        "multiServiceTraceCount": sum(1 for services in trace_services.values() if len(services) >= 2),
        "sampleTraceId": candidate,
        "sampleTraceServices": sorted(trace_services.get(candidate, set())) if candidate else [],
        "sampleSpans": sample_spans[:12],
    }


def prom_query(client: httpx.Client, expr: str) -> dict[str, Any]:
    response = client.get(f"{PROMETHEUS}/api/v1/query", params={"query": expr}, timeout=10.0)
    response.raise_for_status()
    payload = response.json()
    result = payload.get("data", {}).get("result", [])
    return {"query": expr, "status": payload.get("status"), "result": result}


def collect_prometheus() -> dict[str, Any]:
    with httpx.Client() as client:
        targets = client.get(f"{PROMETHEUS}/api/v1/targets", timeout=10.0).json()
        active = [
            {"job": t.get("labels", {}).get("job"), "scrapeUrl": t.get("scrapeUrl"), "health": t.get("health"), "lastError": t.get("lastError", "")}
            for t in targets.get("data", {}).get("activeTargets", [])
        ]
        rules = client.get(f"{PROMETHEUS}/api/v1/rules", timeout=10.0).json()
        groups = [
            {"name": g.get("name"), "rules": [{"name": r.get("name"), "state": r.get("state"), "health": r.get("health")} for r in g.get("rules", [])]}
            for g in rules.get("data", {}).get("groups", [])
        ]
        queries = {
            "gatewayRequestRate1m": "sum(rate(http_server_requests_seconds_count{application=\"api-gateway\"}[1m]))",
            "allServicesRequestRate1m": "sum by (application) (rate(http_server_requests_seconds_count[1m]))",
            "catalogP95Seconds1m": "histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{application=\"catalog-service\"}[1m])))",
            "gateway5xxRate1m": "sum(rate(http_server_requests_seconds_count{application=\"api-gateway\",status=~\"5..\"}[1m]))",
            "dbConnectionsActive": "sum by (application) (hikaricp_connections_active)",
            "kafkaConsumerLag": "max by (application) (kafka_consumer_fetch_manager_records_lag_max)",
        }
        return {
            "targets": active,
            "targetsUp": sum(1 for t in active if t["health"] == "up"),
            "targetsTotal": len(active),
            "ruleGroups": groups,
            "queries": {name: prom_query(client, expr) for name, expr in queries.items()},
        }


def collect_grafana() -> dict[str, Any]:
    auth = ("admin", "library-grafana-dev")
    with httpx.Client(auth=auth) as client:
        health = client.get(f"{GRAFANA}/api/health", timeout=10.0).json()
        search = client.get(f"{GRAFANA}/api/search", params={"query": "Library"}, timeout=10.0).json()
        datasources = client.get(f"{GRAFANA}/api/datasources", timeout=10.0).json()
        return {
            "health": health,
            "dashboards": [{"uid": d.get("uid"), "title": d.get("title"), "url": d.get("url")} for d in search if d.get("type") == "dash-db"],
            "datasources": [{"name": d.get("name"), "type": d.get("type"), "uid": d.get("uid")} for d in datasources],
        }


def main() -> int:
    evidence = {
        "collectedAtUtc": datetime.now(timezone.utc).isoformat(),
        "command": "python scripts/observability/collect_evidence.py",
        "traces": parse_traces(),
        "prometheus": collect_prometheus(),
        "grafana": collect_grafana(),
    }
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "evidence" / "m3-observability.json"
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "traceSpans": evidence["traces"].get("totalSpans"),
        "traceServices": evidence["traces"].get("spansByService"),
        "multiServiceTraces": evidence["traces"].get("multiServiceTraceCount"),
        "sampleTraceId": evidence["traces"].get("sampleTraceId"),
        "sampleTraceServices": evidence["traces"].get("sampleTraceServices"),
        "promTargets": f"{evidence['prometheus']['targetsUp']}/{evidence['prometheus']['targetsTotal']}",
        "promRules": sum(len(g["rules"]) for g in evidence["prometheus"]["ruleGroups"]),
        "grafanaHealth": evidence["grafana"]["health"].get("database"),
        "grafanaDashboards": evidence["grafana"]["dashboards"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
