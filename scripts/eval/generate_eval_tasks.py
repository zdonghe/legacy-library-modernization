#!/usr/bin/env python3
"""Generates the deterministic 40-task AI evaluation set (10 per capability).

Citation labels are author-labeled expected source path substrings for a small
self-authored sample (not external human annotators); this limitation is
recorded in docs/ai-evaluation/limitations.md.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tests" / "eval" / "tasks.json"

CITATION_LABELS = {
    "catalog": ["LegacyApiServlet.java", "legacy-rules.md", "catalog-service.yaml", "0002-service-decomposition.md"],
    "circulation": ["LegacyApiServlet.java", "legacy-rules.md", "circulation-service.yaml", "0002-service-decomposition.md", "0004-event-driven-architecture.md"],
    "fines": ["FINESCALC.cob", "legacy-rules.md", "fines-service.yaml", "01_schema.sql", "fine-record.cpy", "loan-record.cpy"],
    "cobol-fines": ["FINESCALC.cob", "loan-record.cpy", "fine-record.cpy", "legacy-rules.md", "fines-service.yaml"],
    "notifications": ["0003-data-ownership-and-cloudant.md", "0004-event-driven-architecture.md", "0001-strangler-facade.md", "notification-service.yaml"],
}
COMPONENTS = ["catalog", "circulation", "fines", "cobol-fines", "notifications"]


def main() -> int:
    tasks = []
    assessment_notes = [
        "Focus on migration risk and rollback.", "Emphasize data ownership changes.", "Highlight dependencies on other components.",
        "Focus on test and parity coverage.", "Note operational risks and monitoring.", "Focus on legacy coupling and strangler cutover.",
        "Mention security and access control considerations.", "Emphasize reconciliation and audit evidence.", "Focus on service decomposition boundaries.",
        "Keep recommendations aligned with the 6R matrix.",
    ]
    for i in range(10):
        component = COMPONENTS[i % len(COMPONENTS)]
        tasks.append({
            "id": f"assessment-{i + 1:02d}", "capability": "assessment", "component": component,
            "instructions": assessment_notes[i], "expectedCitationPaths": CITATION_LABELS[component],
        })
    openapi_components = ["catalog", "circulation", "fines", "notifications", "cobol-fines"] * 2
    for i, component in enumerate(openapi_components):
        tasks.append({
            "id": f"openapi-{i + 1:02d}", "capability": "openapi", "component": component,
            "instructions": f"Draft endpoints for {component} with validation and Problem Details errors ({i + 1}).",
            "expectedCitationPaths": CITATION_LABELS[component],
        })
    scaffold_components = ["catalog", "circulation", "fines", "notifications", "cobol-fines"] * 2
    for i, component in enumerate(scaffold_components):
        tasks.append({
            "id": f"java-scaffold-{i + 1:02d}", "capability": "java-scaffold", "component": component,
            "instructions": f"Draft a Spring Boot controller/service/DTO/test scaffold for {component} ({i + 1}).",
            "expectedCitationPaths": CITATION_LABELS[component],
        })
    for i in range(10):
        tasks.append({
            "id": f"cobol-fines-{i + 1:02d}", "capability": "cobol-fines", "component": "cobol-fines",
            "instructions": f"Explain the COBOL fine rule and draft Java parity code/tests; variant {i + 1}.",
            "expectedCitationPaths": CITATION_LABELS["cobol-fines"],
        })
    payload = {
        "schemaVersion": 1,
        "generatedBy": "scripts/eval/generate_eval_tasks.py",
        "citationLabelNote": "Author-labeled expected source path substrings for a small self-authored sample; not external human annotations.",
        "totalTasks": len(tasks),
        "byCapability": {cap: sum(1 for t in tasks if t["capability"] == cap) for cap in ("assessment", "openapi", "java-scaffold", "cobol-fines")},
        "tasks": tasks,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"out": str(OUT.relative_to(ROOT)), "totalTasks": len(tasks), "byCapability": payload["byCapability"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
