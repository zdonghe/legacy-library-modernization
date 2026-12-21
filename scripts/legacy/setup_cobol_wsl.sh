#!/usr/bin/env bash
# Reproducible local GnuCOBOL setup inside WSL without sudo.
# Downloads Ubuntu 24.04 packages and extracts them under ~/.local/opt/gnucobol/root.
set -euo pipefail
BASE="$HOME/.local/opt/gnucobol"
DEBS="$BASE/debs"
ROOT="$BASE/root"
mkdir -p "$DEBS" "$ROOT"
cd "$DEBS"
for pkg in gnucobol3 libcob4t64 libcob4-dev libgmp-dev; do
  apt-get download "$pkg"
done
for f in *.deb; do
  dpkg-deb -x "$f" "$ROOT"
done
echo "Installed GnuCOBOL under $ROOT"
