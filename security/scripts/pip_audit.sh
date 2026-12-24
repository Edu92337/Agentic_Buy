#!/usr/bin/env bash
# Vulnerabilidades conhecidas (OSV/PyPI) nas dependências Python do back-end e da suíte de testes.
set -uo pipefail
source "$(dirname "$0")/_common.sh"
need pip-audit
rc=0
if [[ -x "$ROOT/backend/.venv/bin/python" ]]; then
  echo "== pip-audit: backend/.venv (pip freeze)"
  "$ROOT/backend/.venv/bin/python" -m pip freeze --exclude-editable 2>/dev/null | grep -v '^-e ' > "$REPORTS/backend-freeze.txt"
  "$BIN/pip-audit" --progress-spinner off --no-deps --disable-pip -r "$REPORTS/backend-freeze.txt" || rc=1
else
  echo "SKIP backend: backend/.venv ausente"
fi
echo "== pip-audit: tests/requirements.txt"
"$ROOT/tests/.venv/bin/python" -m pip freeze 2>/dev/null > "$REPORTS/tests-freeze.txt" \
  && "$BIN/pip-audit" --progress-spinner off --no-deps --disable-pip -r "$REPORTS/tests-freeze.txt" || rc=1
exit $rc
