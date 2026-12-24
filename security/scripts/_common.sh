# shellcheck shell=bash
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SEC="$ROOT/security"
BIN="$SEC/.venv/bin"
REPORTS="$SEC/reports"
mkdir -p "$REPORTS"
skip() { echo "SKIP: $*"; exit 0; }
need() { [[ -x "$BIN/$1" ]] || skip "$1 não instalado (rode: make security-venv)"; }
