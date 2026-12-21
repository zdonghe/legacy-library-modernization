#!/usr/bin/env bash
# Compile (if needed) and run the GnuCOBOL fines batch.
# Usage: run_cobol_batch.sh <loans.dat> <output-dir>
# Works on Linux with GnuCOBOL installed, or in WSL with the repo-local fallback
# toolchain at ~/.local/opt/gnucobol/root (created by scripts/legacy/setup_cobol_wsl.sh).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

if ! command -v cobc >/dev/null 2>&1; then
  COB_ROOT="${COBOL_ROOT:-$HOME/.local/opt/gnucobol/root}"
  if [ -d "$COB_ROOT/usr/bin" ]; then
    export PATH="$COB_ROOT/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$COB_ROOT/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
    export COB_CONFIG_DIR="$COB_ROOT/etc/gnucobol"
    export COB_COPY_DIR="$COB_ROOT/usr/share/gnucobol/copy"
    export COB_CFLAGS="-I$COB_ROOT/usr/include -I$COB_ROOT/usr/include/x86_64-linux-gnu ${COB_CFLAGS:-}"
    export COB_LDFLAGS="-L$COB_ROOT/usr/lib/x86_64-linux-gnu -Wl,-rpath,$COB_ROOT/usr/lib/x86_64-linux-gnu ${COB_LDFLAGS:-}"
  fi
fi

if ! command -v cobc >/dev/null 2>&1; then
  echo "GnuCOBOL cobc not found. Install gnucobol or run scripts/legacy/setup_cobol_wsl.sh in WSL." >&2
  exit 127
fi

INPUT_FILE="${1:?usage: run_cobol_batch.sh <loans.dat> <output-dir>}"
OUT_DIR="${2:?usage: run_cobol_batch.sh <loans.dat> <output-dir>}"
SRC_DIR="$REPO_ROOT/legacy/cobol-fines"
BIN_DIR="$SRC_DIR/bin"
BIN="$BIN_DIR/finescalc"
mkdir -p "$BIN_DIR" "$OUT_DIR"

NEED_BUILD=0
if [ ! -x "$BIN" ]; then
  NEED_BUILD=1
elif [ "$SRC_DIR/src/FINESCALC.cob" -nt "$BIN" ] || [ "$SRC_DIR/copybooks/loan-record.cpy" -nt "$BIN" ] || [ "$SRC_DIR/copybooks/fine-record.cpy" -nt "$BIN" ]; then
  NEED_BUILD=1
fi
if [ "$NEED_BUILD" = "1" ]; then
  cobc -x -free -I "$SRC_DIR/copybooks" -o "$BIN" "$SRC_DIR/src/FINESCALC.cob"
fi

export COBOL_INPUT="$INPUT_FILE"
export COBOL_FINES_OUT="$OUT_DIR/fines.dat"
export COBOL_REPORT_OUT="$OUT_DIR/overdue-report.txt"
"$BIN"
