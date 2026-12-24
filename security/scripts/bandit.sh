#!/usr/bin/env bash
# SAST Python (bandit) no back-end, lojas sandbox e fixtures hostis. Falha em severidade >= média.
set -uo pipefail
source "$(dirname "$0")/_common.sh"
need bandit
[[ -d "$ROOT/backend" ]] || skip "backend/ ausente"
"$BIN/bandit" -q -r "$ROOT/backend" "$ROOT/sandbox-stores" \
  -x "$ROOT/backend/.venv,$ROOT/backend/.local,$ROOT/backend/tests,$ROOT/sandbox-stores/hostile" \
  -f json -o "$REPORTS/bandit.json" || true
"$BIN/bandit" -q -r "$ROOT/backend" "$ROOT/sandbox-stores" \
  -x "$ROOT/backend/.venv,$ROOT/backend/.local,$ROOT/backend/tests,$ROOT/sandbox-stores/hostile" \
  --severity-level medium --confidence-level medium
