#!/usr/bin/env python3
"""Milestone 0 pre-flight probe. Prints JSON facts; never prints secret values."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = [
    "git", "gh", "ibmcloud", "terraform", "helm", "kubectl", "oc", "docker",
    "java", "javac", "mvn", "python", "python3", "node", "npm", "cobc", "psql",
    "k6", "make", "gitleaks", "trivy", "actionlint", "prometheus", "grafana",
    "ollama", "kind", "minikube", "podman", "mongod",
]

SECRET_ENV_MARKERS = (
    "IBM", "WATSON", "CLOUDANT", "EVENT_STREAMS", "INSTANA", "GITHUB", "GH_TOKEN",
    "OPENSHIFT", "KUBECONFIG", "API_KEY", "TOKEN",
)


def version_of(cmd: str) -> str | None:
    path = shutil.which(cmd)
    if not path:
        return None
    args = [path]
    if cmd in {"java", "javac"}:
        args.append("-version")
    elif cmd in {"python", "python3"}:
        args.append("--version")
    else:
        args.append("--version")
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=15)
        out = (proc.stdout or proc.stderr).strip().splitlines()
        return out[0][:160] if out else "installed (no version output)"
    except Exception as exc:  # noqa: BLE001
        return f"installed; version probe failed: {exc}"


def main() -> int:
    tools = {}
    for name in TOOLS:
        path = shutil.which(name)
        tools[name] = {"installed": bool(path), "path": path, "version": version_of(name) if path else None}
    env_present = sorted(
        name for name in os.environ
        if any(marker in name.upper() for marker in SECRET_ENV_MARKERS)
    )
    report = {
        "host": {
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "python": sys.version.split()[0],
            "cwd": str(Path.cwd()),
        },
        "tools": tools,
        "relevant_env_var_names_present": env_present,
        "note": "Only variable names are reported, never values.",
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
