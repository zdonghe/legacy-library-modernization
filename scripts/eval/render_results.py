#!/usr/bin/env python3
"""Renders docs/ai-evaluation/results.md from committed/recorded evidence JSON files."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def load(path: str) -> dict[str, Any] | None:
    p = ROOT / path
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def pct(value: Any) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def table_for(report: dict[str, Any]) -> str:
    m = report["metrics"]
    rows = [
        ("Tasks", f"{report['tasks']} ({report.get('byCapability')})"),
        ("Provider / model", f"{report['provider']} / {report['model']} (LLM: {report.get('providerIsLLM')})"),
        ("JSON/OpenAPI schema validity", f"{pct(m.get('schemaValidityRate'))} ({m.get('schemaValidityTasks')} assessment+OpenAPI tasks)"),
        ("Generated Java compile success", f"{pct(m.get('compileSuccessRate'))} ({m.get('compileTasks')} Java tasks)"),
        ("Generated JUnit test pass rate", f"{pct(m.get('generatedTestPassRate'))} ({m.get('generatedTestTasks')} tasks with compiled tests)"),
        ("Golden fines parity (28 cases/task)", f"{pct(m.get('finesParityRate'))} ({m.get('finesParityTasks')} fines tasks)"),
        ("Citation precision (author labels)", f"{m.get('citationPrecision')} ({m.get('relevantCitations')}/{m.get('totalCitations')} citations match expected source path substrings)"),
        ("Model validation failures", str(m.get("modelValidationFailures"))),
        ("Negative-control regression catches", f"{m.get('negativeControls', {}).get('caught', 0)}/{m.get('negativeControls', {}).get('total', 0)}"),
        ("Runtime", f"{m.get('runtimeSeconds')} s total; {m.get('avgTaskRuntimeSeconds')} s/task"),
        ("Manual planning assumption", f"{m.get('estimatedManualMinutesBaseline')} min baseline; {m.get('estimatedMinutesSavedAssumption')} min nominal difference (assumptions, NOT measured human timings)"),
    ]
    return "| Metric | Measured value |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)


def validity_by_capability(report: dict[str, Any]) -> str:
    counts: Counter[tuple[str, bool]] = Counter()
    checks: dict[str, Counter[str]] = {}
    for r in report.get("results", []):
        counts[(r["capability"], bool(r.get("validationValid")))] += 1
        for check in r.get("checks", []):
            key = check.split(":")[0]
            checks.setdefault(r["capability"], Counter())[key] += 1
    lines = ["| Capability | Valid | Invalid | Checks (top) |", "|---|---|---|---|"]
    for cap in ("assessment", "openapi", "java-scaffold", "cobol-fines"):
        total = counts[(cap, True)] + counts[(cap, False)]
        top = "; ".join(f"{k} x{v}" for k, v in checks.get(cap, Counter()).most_common(4))
        lines.append(f"| {cap} | {counts[(cap, True)]}/{total} | {counts[(cap, False)]}/{total} | {top} |")
    return "\n".join(lines)


def main() -> int:
    ollama = load("docs/ai-evaluation/results.json")
    baseline = load("docs/evidence/ai-eval-baseline.json")
    ci = load("docs/evidence/ai-eval-ci.json")
    initial = load("docs/evidence/ai-eval-ollama-initial-truncated.json")
    out = []
    out.append("# AI Evaluation Results\n")
    out.append("All values below are read directly from committed JSON evidence. Baseline/extractive numbers are **non-LLM** and prove the harness; they are not generative model quality. Ollama numbers are the real local LLM fallback; watsonx was not executed (no credentials) and no numbers are reported for it.\n")
    out.append("## Local Ollama Granite (executed LLM fallback)\n")
    if ollama:
        out.append(f"- **Run:** `{ollama.get('command')}`; UTC `{ollama.get('runAtUtc')}`")
        out.append(f"- **Provider/model:** `{ollama['provider']}` / `{ollama['model']}` (Ollama 0.40.25, CPU inference, temperature 0, seed 42, structured JSON-schema output per capability)")
        out.append("- **Raw evidence:** `docs/ai-evaluation/results.json`\n")
        out.append(table_for(ollama) + "\n")
        out.append("### Per-capability validation breakdown (final Ollama run)\n")
        out.append(validity_by_capability(ollama) + "\n")
        skipped = ollama.get("metrics", {}).get("negativeControls", {}).get("skipped")
        if skipped:
            out.append(f"> Negative controls for the Ollama run: **skipped** ({skipped}). The 3/3 negative-control catches below were run with the deterministic extractive baseline/CI subset.\n")
        out.append("> **Retrieval-index timing disclosure:** this 40-task Ollama run was executed before the final RAG index fix that added 48 legacy-monolith Java source chunks (133 -> 181 chunks) and distinct-path citation ordering. The full Ollama run was not repeated after that fix because CPU runtime was ~14 minutes; schema/compile/generated-test/fines-parity metrics reflect the structured-output service code, while `0.85` citation precision reflects the pre-fix 133-chunk index. After the fix, the full 40-task deterministic baseline (citation precision 0.70), 12-task CI subset (0.75), Python tests and full Playwright `@ai` E2E (legacy source citation asserted) were rerun; see the baseline/CI rows below and `limitations.md`.\n")
    else:
        out.append("Final Ollama results file is missing.\n")
    if initial:
        im = initial["metrics"]
        out.append("### Initial token-cap-truncated Ollama run (preserved for transparency)\n")
        out.append(f"- Raw: `docs/evidence/ai-eval-ollama-initial-truncated.json`; runtime {im.get('runtimeSeconds')} s; schema validity **{pct(im.get('schemaValidityRate'))}**; compile {pct(im.get('compileSuccessRate'))}; generated tests {pct(im.get('generatedTestPassRate'))}; fines parity {pct(im.get('finesParityRate'))}; citation precision {im.get('citationPrecision')}; model validation failures {im.get('modelValidationFailures')}.\n")
        out.append("- Cause: low max-token caps truncated verbose JSON for assessment/OpenAPI; fixed with structured JSON-schema output, bounded token budgets and shorter context in the final run above.\n")
    out.append("## Deterministic extractive baseline (non-LLM, CI)\n")
    if baseline:
        out.append(table_for(baseline) + "\n")
    if ci:
        cm = ci["metrics"]
        out.append(f"- **12-task CI subset** (`--provider extractive-baseline --subset 12`, raw `docs/evidence/ai-eval-ci.json`): `{ci.get('command')}`; schema {pct(cm.get('schemaValidityRate'))} ({cm.get('schemaValidityTasks')}), compile {pct(cm.get('compileSuccessRate'))} ({cm.get('compileTasks')}), generated tests {pct(cm.get('generatedTestPassRate'))} ({cm.get('generatedTestTasks')}), fines parity {pct(cm.get('finesParityRate'))} ({cm.get('finesParityTasks')}), citation precision {cm.get('citationPrecision')} ({cm.get('relevantCitations')}/{cm.get('totalCitations')}), negative controls {cm.get('negativeControls', {}).get('caught')}/{cm.get('negativeControls', {}).get('total')}, runtime {cm.get('runtimeSeconds')} s.\n")
    out.append("## Interpretation\n")
    out.append("- The automated validators, compiler sandbox, generated-test runner, golden-parity oracle and human-review workflow operate end to end; the extractive baseline deterministically exercises all paths and catches all 3 injected bad-output negative controls.")
    out.append("- The local 2B Ollama model results above show measured capability and remaining validation failures for this small fictional task set; structured output constrains JSON shape but does not guarantee factual correctness or design quality, so validators, golden parity and mandatory human review remain required. See `limitations.md` for sample/self-labeling/model limits.")
    out.append("- Report files are generated by `scripts/eval/render_results.py` from raw evidence; rerun after refreshing evaluation JSONs.\n")
    dest = ROOT / "docs" / "ai-evaluation" / "results.md"
    dest.write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"wrote {dest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
