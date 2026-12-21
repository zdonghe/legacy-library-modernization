#!/usr/bin/env python3
"""Cross-platform task entry point used by Makefile and local operator workflows.

Every target invokes a real command or committed script; no placeholder targets.
Docker Compose targets (`up`, `down`) are in the Makefile and require a Docker engine.
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ENV = {**os.environ, "PYTHONPATH": str(ROOT / "services" / "ai-modernization-service")}


def resolve(cmd: str) -> str:
    found = shutil.which(cmd)
    return found or cmd


def run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> int:
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=cwd or ROOT, env=env).returncode


def find_tool(name: str, env_name: str, rel_candidates: list[str]) -> str | None:
    explicit = os.environ.get(env_name)
    if explicit and Path(explicit).exists():
        return explicit
    found = shutil.which(name)
    if found:
        return found
    tools = os.environ.get("LIBRARY_TOOLS_DIR")
    if tools:
        for rel in rel_candidates:
            candidate = Path(tools) / rel
            if candidate.exists():
                return str(candidate)
    return None


def help_text() -> None:
    print("Targets: preflight, test-legacy, test-services, test-python, test-frontend, test, seed,")
    print("         parity, migrate, load, eval, lint, security, local-up, local-down, local-status,")
    print("         local-seed, local-reset, local-parity, local-migrate, local-test, local-load,")
    print("         local-eval, local-observability")


def run_python(script: str, *extra: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> int:
    return run([sys.executable, str(ROOT / script), *extra], cwd=cwd, env=env)


def target(name: str) -> int:
    if name == "preflight":
        return run_python("scripts/preflight/check_tools.py")
    if name == "test-legacy":
        return run_python("scripts/legacy/run_golden.py", "--target", "legacy")
    if name == "test-services":
        mvn = resolve("mvn")
        return run([mvn, "-q", "-f", "services/pom.xml", "verify"])
    if name == "test-python":
        ai_dir = ROOT / "services" / "ai-modernization-service"
        return run(
            [sys.executable, "-m", "pytest", "--cov=app", "--cov-report=term",
             "--cov-report=json:coverage.json", "--junitxml=../../docs/evidence/python-junit.xml"],
            cwd=ai_dir,
            env=SERVICE_ENV,
        )
    if name == "test-frontend":
        npm = resolve("npm")
        return run([npm, "--prefix", "frontend", "run", "test"])
    if name == "test":
        for sub in ("test-legacy", "test-services", "test-python", "test-frontend"):
            rc = target(sub)
            if rc != 0:
                return rc
        return 0
    if name == "seed":
        return run_python("scripts/e2e/reset_for_e2e.py")
    if name in {"parity", "local-parity"}:
        return run_python("scripts/parity/run_parity.py")
    if name in {"migrate", "local-migrate"}:
        return run_python("scripts/migrate/run_reconciliation.py")
    if name in {"load", "local-load"}:
        return run_python("scripts/load/run_load.py")
    if name in {"eval", "local-eval"}:
        return run_python("scripts/eval/run_eval.py", "--provider", "extractive-baseline", "--subset", "12",
                          "--out", str(ROOT / "docs" / "evidence" / "ai-eval-ci.json"), env=SERVICE_ENV)
    if name == "lint":
        openapi_files = sorted(glob.glob(str(ROOT / "contracts" / "openapi" / "*.yaml"))) + [str(ROOT / "openapi.yaml")]
        rc = run([resolve("npx"), "spectral", "lint", *openapi_files, "--ruleset", ".spectral.yaml"])
        if rc != 0:
            return rc
        rc = run([sys.executable, "-m", "ruff", "check", "services/ai-modernization-service/app",
                  "services/ai-modernization-service/tests", "scripts/eval"])
        if rc != 0:
            return rc
        npm = resolve("npm")
        for script in ("lint", "typecheck"):
            rc = run([npm, "--prefix", "frontend", "run", script])
            if rc != 0:
                return rc
        return 0
    if name == "security":
        gitleaks = find_tool("gitleaks", "GITLEAKS_BIN", [
            "extracted/gitleaks/gitleaks.exe", "gitleaks/gitleaks.exe", "extracted/gitleaks/gitleaks", "gitleaks/gitleaks"])
        trivy = find_tool("trivy", "TRIVY_BIN", [
            "extracted/trivy/trivy.exe", "trivy/trivy.exe", "extracted/trivy/trivy", "trivy/trivy"])
        missing = []
        if not gitleaks:
            missing.append("gitleaks (set GITLEAKS_BIN or install on PATH)")
        if not trivy:
            missing.append("trivy (set TRIVY_BIN or install on PATH)")
        if missing:
            print("Missing security tools: " + "; ".join(missing), file=sys.stderr)
            return 1
        rc = run([gitleaks, "git", ".", "--config", ".gitleaks.toml", "--report-format", "json",
                  "--report-path", "docs/evidence/gitleaks.json", "--no-banner", "--redact"])
        if rc != 0:
            return rc
        skip = "node_modules,.venv,target,dist,coverage,runtime,.git,helm-rendered"
        rc = run([trivy, "fs", "--scanners", "vuln,secret,misconfig", "--format", "json",
                  "--output", "docs/evidence/trivy-fs.json", "--skip-dirs", skip, "--timeout", "10m", "."])
        if rc != 0:
            return rc
        return run([trivy, "fs", "--format", "cyclonedx", "--output", "docs/evidence/sbom-cyclonedx.json",
                    "--skip-dirs", skip, "--timeout", "10m", "."])
    if name in {"local-up"}:
        return run_python("scripts/dev/stack.py", "start-all")
    if name == "local-down":
        rc = run_python("scripts/dev/stack.py", "stop-services")
        for sub in ("stop-observability", "stop-infra"):
            rc = run_python("scripts/dev/stack.py", sub) or rc
        return rc
    if name == "local-status":
        return run_python("scripts/dev/stack.py", "status")
    if name in {"local-seed", "local-reset"}:
        return run_python("scripts/e2e/reset_for_e2e.py")
    if name == "local-test":
        return target("test")
    if name == "local-observability":
        return run_python("scripts/observability/collect_evidence.py")
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Library Modernization Program task runner")
    parser.add_argument("target", nargs="?", default="help")
    args, _extra = parser.parse_known_args()
    if args.target == "help":
        help_text()
        return 0
    rc = target(args.target)
    if rc == 2:
        print(f"Unknown target: {args.target}", file=sys.stderr)
        help_text()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
