#!/usr/bin/env bash
# Vulnerabilidades em dependências de produção do front-end.
set -uo pipefail
source "$(dirname "$0")/_common.sh"
[[ -f "$ROOT/web/package-lock.json" ]] || skip "web/package-lock.json ausente"
command -v npm >/dev/null || skip "npm não encontrado"
cd "$ROOT/web"
npm audit --omit=dev --json > "$REPORTS/npm-audit.json" 2>/dev/null
npm audit --omit=dev --audit-level=high
