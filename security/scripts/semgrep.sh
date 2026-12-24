#!/usr/bin/env bash
# SAST multi-linguagem (semgrep, regras do registry p/ Python, TS/React, segredos). Opcional.
set -uo pipefail
source "$(dirname "$0")/_common.sh"
[[ -x "$BIN/semgrep" ]] || skip "semgrep não instalado"
cd "$ROOT"
"$BIN/semgrep" scan --metrics=off --quiet --error \
  --config p/python --config p/typescript --config p/react --config p/secrets --config p/owasp-top-ten \
  --exclude '.venv' --exclude 'node_modules' --exclude '.next' --exclude 'tests' --exclude 'sandbox-stores/hostile' \
  --exclude 'templates' --exclude 'devtools' \
  `# falsos positivos triados em security/REVIEW.md (apêndice A):` \
  --exclude-rule python.lang.security.audit.logging.logger-credential-leak.python-logger-credential-disclosure \
  --exclude-rule python.lang.security.audit.insecure-file-permissions.insecure-file-permissions \
  --json -o "$REPORTS/semgrep.json" backend web sandbox-stores \
  || { echo "semgrep: achados (ver security/reports/semgrep.json) ou registry indisponível (offline)"; exit 1; }
echo "semgrep: sem achados"
