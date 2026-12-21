#!/usr/bin/env python3
"""Deterministic AI evaluation harness (40 tasks: 10 per capability).

Runs the real FastAPI AI pipeline in-process against the configured provider
(extractive-baseline for CI, Ollama Granite local fallback, or watsonx when
credentials exist), measures validation/compile/test/parity/citation metrics
from actual artifacts, runs three negative controls to confirm validators catch
bad outputs, and writes a results JSON report.

Usage:
  python scripts/eval/run_eval.py --provider extractive-baseline
  python scripts/eval/run_eval.py --provider ollama --out docs/ai-evaluation/results.json
  python scripts/eval/run_eval.py --provider extractive-baseline --subset 12 --out docs/evidence/ai-eval-ci.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
AI_DIR = ROOT / "services" / "ai-modernization-service"
sys.path.insert(0, str(AI_DIR))

CAP_ENDPOINT = {
    "assessment": "/api/v1/ai/generate/assessment",
    "openapi": "/api/v1/ai/generate/openapi",
    "java-scaffold": "/api/v1/ai/generate/java-scaffold",
    "cobol-fines": "/api/v1/ai/generate/cobol-fines",
}
MANUAL_MINUTES = {"assessment": 15.0, "openapi": 20.0, "java-scaffold": 25.0, "cobol-fines": 20.0}


def select_subset(tasks: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    if limit <= 0 or limit >= len(tasks):
        return tasks
    by_cap: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        by_cap.setdefault(task["capability"], []).append(task)
    selected: list[dict[str, Any]] = []
    idx = 0
    while len(selected) < limit:
        added = False
        for cap in ("assessment", "openapi", "java-scaffold", "cobol-fines"):
            bucket = by_cap.get(cap, [])
            if idx < len(bucket) and len(selected) < limit:
                selected.append(bucket[idx])
                added = True
        if not added:
            break
        idx += 1
    return selected


def run_negative_controls(provider_name: str) -> dict[str, Any]:
    """Inject deliberately wrong provider output and verify validators reject it."""
    from app.generation import GenerationService
    from app.providers import LLMProvider, ProviderInfo
    from app.store import ArtifactStore

    class BadProvider(LLMProvider):
        def __init__(self) -> None:
            self.info = ProviderInfo("negative-control", "injected-bad-output")

        def generate(self, prompt: str, system: str = "", json_mode: bool = False, max_tokens: int = 320,
                     json_schema: dict[str, Any] | None = None) -> str:
            if "assessment" in prompt:
                return json.dumps({"recommendation": "MAGIC", "rationale": "bad", "risks": ["r"], "dependencies": ["d"], "migrationNotes": ["m"]})
            if "openapi" in prompt.lower():
                return json.dumps({"title": "Empty", "version": "1.0.0", "basePath": "/api", "endpoints": []})
            return json.dumps({"explanation": "wrong constants", "perDayCents": 10, "capCents": 100})

    store = ArtifactStore(f"sqlite:///{ROOT / 'runtime' / 'ai' / 'negative-controls.sqlite'}")
    service = GenerationService(provider_name=provider_name)
    service.provider = BadProvider()
    service.store = store
    controls = {
        "assessment_invalid_enum": service.generate_assessment("catalog", "negative control")["validation"]["valid"] is False,
        "openapi_empty_endpoints": service.generate_openapi("catalog", "negative control")["validation"]["valid"] is False,
        "cobol_fines_wrong_constants": service.generate_cobol_fines("cobol-fines", "negative control")["validation"]["valid"] is False,
    }
    return {"controls": controls, "caught": sum(1 for v in controls.values() if v), "total": len(controls)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", default=os.environ.get("AI_EVAL_PROVIDER", "extractive-baseline"))
    parser.add_argument("--subset", type=int, default=0, help="0 = all 40 tasks; e.g. 12 for CI subset")
    parser.add_argument("--tasks", default=str(ROOT / "tests" / "eval" / "tasks.json"))
    parser.add_argument("--out", default=str(ROOT / "docs" / "ai-evaluation" / "results.json"))
    args = parser.parse_args()

    tasks_doc = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    tasks = select_subset(tasks_doc["tasks"], args.subset)
    runtime_dir = ROOT / "runtime" / "ai"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    db_path = runtime_dir / f"eval-{args.provider}-{args.subset or 'all'}.sqlite"
    if db_path.exists():
        db_path.unlink()

    os.environ["AI_AUTH_DISABLED"] = "true"
    os.environ["AI_PROVIDER"] = args.provider
    os.environ["AI_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ.setdefault("VECTOR_STORE", "faiss-local")

    from fastapi.testclient import TestClient
    import app.main as ai_main

    ai_main._service = None
    client = TestClient(ai_main.app)
    health = client.get("/api/v1/ai/health").json()
    provider = health["provider"]
    model = health["model"]

    started = time.time()
    results: list[dict[str, Any]] = []
    for task in tasks:
        t0 = time.time()
        response = client.post(CAP_ENDPOINT[task["capability"]], json={"component": task["component"], "instructions": task["instructions"]})
        elapsed = time.time() - t0
        if response.status_code != 200:
            results.append({"id": task["id"], "capability": task["capability"], "error": f"HTTP {response.status_code}: {response.text[:300]}", "runtimeSeconds": round(elapsed, 3), "passedValidation": False})
            continue
        artifact = response.json()
        citations = artifact.get("citations", [])
        relevant = sum(1 for c in citations if any(label in c["path"] for label in task["expectedCitationPaths"]))
        validation = artifact["validation"]
        draft_validation = artifact.get("draft", {}).get("validation", {})
        results.append({
            "id": task["id"], "capability": task["capability"], "component": task["component"],
            "artifactId": artifact["id"], "artifactStatus": artifact["status"],
            "schemaValid": bool(validation["valid"]) if task["capability"] in ("assessment", "openapi") else None,
            "validationValid": bool(validation["valid"]), "checks": validation["checks"],
            "compiled": draft_validation.get("compiled") if task["capability"] in ("java-scaffold", "cobol-fines") else None,
            "testsPassed": draft_validation.get("testsPassed") if task["capability"] in ("java-scaffold", "cobol-fines") else None,
            "parityPassed": draft_validation.get("parityPassed") if task["capability"] == "cobol-fines" else None,
            "parity": draft_validation.get("parity") if task["capability"] == "cobol-fines" else None,
            "citationCount": len(citations), "relevantCitations": relevant,
            "citationPrecision": round(relevant / len(citations), 4) if citations else 0.0,
            "citations": citations, "runtimeSeconds": round(elapsed, 3),
        })
    total_runtime = round(time.time() - started, 3)

    def rate(values: list[bool | None]) -> float | None:
        concrete = [v for v in values if v is not None]
        return round(sum(1 for v in concrete if v) / len(concrete), 4) if concrete else None

    assessment_openapi = [r.get("schemaValid") for r in results if r["capability"] in ("assessment", "openapi")]
    java_tasks = [r for r in results if r["capability"] in ("java-scaffold", "cobol-fines")]
    fines_tasks = [r for r in results if r["capability"] == "cobol-fines"]
    total_citations = sum(r.get("citationCount", 0) for r in results)
    total_relevant = sum(r.get("relevantCitations", 0) for r in results)
    model_validation_failures = sum(1 for r in results if not r.get("validationValid", False))
    negative = run_negative_controls(args.provider) if args.provider != "ollama" else {"controls": {}, "caught": 0, "total": 0, "skipped": "Ollama full run skips negative-control Java compiles to keep runtime bounded; negative controls run with extractive baseline and in CI"}
    manual_minutes = sum(MANUAL_MINUTES[t["capability"]] for t in tasks)
    metrics = {
        "schemaValidityRate": rate(assessment_openapi),
        "schemaValidityTasks": len([v for v in assessment_openapi if v is not None]),
        "compileSuccessRate": rate([r.get("compiled") for r in java_tasks]),
        "compileTasks": len(java_tasks),
        "generatedTestPassRate": rate([r.get("testsPassed") for r in java_tasks]),
        "generatedTestTasks": len(java_tasks),
        "finesParityRate": rate([r.get("parityPassed") for r in fines_tasks]),
        "finesParityTasks": len(fines_tasks),
        "citationPrecision": round(total_relevant / total_citations, 4) if total_citations else 0.0,
        "totalCitations": total_citations,
        "relevantCitations": total_relevant,
        "modelValidationFailures": model_validation_failures,
        "negativeControls": negative,
        "regressionCatches": negative["caught"] + model_validation_failures,
        "runtimeSeconds": total_runtime,
        "avgTaskRuntimeSeconds": round(total_runtime / max(1, len(tasks)), 3),
        "estimatedManualMinutesBaseline": manual_minutes,
        "estimatedMinutesSavedAssumption": round(manual_minutes - total_runtime / 60.0, 2),
        "timeEstimateNote": "Manual baseline minutes are explicit fictional planning assumptions (assessment 15, OpenAPI 20, Java scaffold 25, COBOL fines 20 min per artifact); not measured human timings.",
    }
    report = {
        "runAtUtc": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "model": model,
        "providerIsLLM": provider in ("ollama", "watsonx"),
        "subset": args.subset or "all",
        "tasks": len(tasks),
        "fullTaskSetSize": tasks_doc["totalTasks"],
        "byCapability": {cap: sum(1 for t in tasks if t["capability"] == cap) for cap in ("assessment", "openapi", "java-scaffold", "cobol-fines")},
        "metrics": metrics,
        "citationLabelNote": tasks_doc.get("citationLabelNote"),
        "command": f"python scripts/eval/run_eval.py --provider {args.provider}" + (f" --subset {args.subset}" if args.subset else ""),
        "results": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"provider": provider, "model": model, "tasks": len(tasks), **{k: v for k, v in metrics.items() if k != "negativeControls"}, "negativeControlsCaught": negative.get("caught"), "negativeControlsTotal": negative.get("total"), "out": str(out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
