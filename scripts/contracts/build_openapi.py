#!/usr/bin/env python3
"""Builds the aggregate root openapi.yaml from per-service OpenAPI 3.1 specs.

Component keys are prefixed per service and all $ref values rewritten so the
aggregate spec can be linted/imported by tooling as one document.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC_DIR = ROOT / "contracts" / "openapi"
SPECS = [
    ("catalog", "catalog-service.yaml"),
    ("circulation", "circulation-service.yaml"),
    ("fines", "fines-service.yaml"),
    ("notification", "notification-service.yaml"),
    ("gateway", "api-gateway.yaml"),
    ("ai", "ai-service.yaml"),
]


def rewrite_refs(node, mapping: dict[str, str]):
    if isinstance(node, dict):
        for key, value in list(node.items()):
            if key == "$ref" and isinstance(value, str):
                node[key] = mapping.get(value, value)
            else:
                rewrite_refs(value, mapping)
    elif isinstance(node, list):
        for item in node:
            rewrite_refs(item, mapping)


def main() -> int:
    aggregate = {
        "openapi": "3.1.0",
        "info": {
            "title": "Library Modernization Program API (Aggregate)",
            "version": "1.0.0",
            "description": (
                "Generated aggregate of all service OpenAPI 3.1 contracts. "
                "All public routes are exposed through api-gateway on http://localhost:8080; "
                "per-service servers are documented in contracts/openapi/*.yaml. "
                "Solo self-authored proof-of-concept with fictional library data."
            ),
            "contact": {
                "name": "Library Modernization Program (solo proof-of-concept)",
                "email": "library-modernization@example.test",
            },
            "license": {"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
        },
        "servers": [{"url": "http://localhost:8080", "description": "Local api-gateway"}],
        "tags": [],
        "paths": {},
        "components": {"securitySchemes": {}, "schemas": {}, "parameters": {}, "responses": {}},
    }
    seen_tags: set[str] = set()
    for prefix, filename in SPECS:
        spec = yaml.safe_load((SPEC_DIR / filename).read_text(encoding="utf-8"))
        mapping: dict[str, str] = {}
        merged_components: dict[str, dict] = {}
        for section in ("schemas", "parameters", "responses"):
            items = spec.get("components", {}).get(section, {}) or {}
            for name in items:
                old_ref = f"#/components/{section}/{name}"
                new_ref = f"#/components/{section}/{prefix}_{name}"
                mapping[old_ref] = new_ref
        rewrite_refs(spec, mapping)
        for section in ("schemas", "parameters", "responses"):
            items = spec.get("components", {}).get(section, {}) or {}
            for name, value in items.items():
                new_name = f"{prefix}_{name}"
                if new_name in aggregate["components"][section]:
                    if aggregate["components"][section][new_name] != value:
                        raise SystemExit(f"Conflicting aggregate component {section}/{new_name}")
                aggregate["components"][section][new_name] = copy.deepcopy(value)
        for name, value in (spec.get("components", {}).get("securitySchemes", {}) or {}).items():
            aggregate["components"]["securitySchemes"].setdefault(name, copy.deepcopy(value))
        for path, item in (spec.get("paths") or {}).items():
            if path in aggregate["paths"]:
                raise SystemExit(f"Duplicate path in aggregate: {path}")
            aggregate["paths"][path] = copy.deepcopy(item)
        for tag in spec.get("tags", []) or []:
            if tag["name"] not in seen_tags:
                seen_tags.add(tag["name"])
                aggregate["tags"].append(tag)
    out = ROOT / "openapi.yaml"
    out.write_text(yaml.safe_dump(aggregate, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8", newline="\n")
    print(json.dumps({"aggregate": str(out), "paths": len(aggregate["paths"]),
                      "schemas": len(aggregate["components"]["schemas"]),
                      "parameters": len(aggregate["components"]["parameters"]),
                      "responses": len(aggregate["components"]["responses"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
