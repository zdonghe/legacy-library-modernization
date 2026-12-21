#!/usr/bin/env bash
# NOT EXECUTED during the local-only build. Run this only after pushing the repo
# to GitHub, when `gh` is authenticated and remote creation is permitted.
# It creates milestones and labels and prints issue commands; it never commits
# secrets and never pushes code on its own except repo creation below.
set -euo pipefail
REPO="${1:-library-modernization-program}"
MILESTONES=(
  "M0: Pre-flight and scaffold"
  "M1: Legacy estate and assessment baseline"
  "M2: Modern core services, contracts, parity, migration"
  "M3: Cloud, platform, DevSecOps, observability, security"
  "M4: AI-assisted modernization service and evaluation"
  "M5: Design Thinking, Agile, consulting deliverables, demo"
  "M6: Optional stretch"
)
echo "This script was intentionally not run. Execute manually when ready."
echo "gh repo create $REPO --public --source . --remote origin --push"
for m in "${MILESTONES[@]}"; do
  echo "gh api repos/{owner}/$REPO/milestones -f title=\"$m\""
done
echo "Create issues from docs/agile/backlog.md and add them to a GitHub Project (v2) named 'Library Modernization Program'."
