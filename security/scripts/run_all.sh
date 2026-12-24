#!/usr/bin/env bash
# Roda todos os scanners; resumo no final. Código de saída != 0 se algum falhar.
set -uo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
declare -A RES
for s in secret_scan pip_audit npm_audit bandit semgrep; do
  echo; echo "################ $s"
  if [[ $s == secret_scan ]]; then python3 "$D/secret_scan.py"; else bash "$D/$s.sh"; fi
  RES[$s]=$?
done
echo; echo "################ resumo"
rc=0
for s in secret_scan pip_audit npm_audit bandit semgrep; do
  st=$([[ ${RES[$s]} -eq 0 ]] && echo OK || echo FAIL); echo "$s: $st"; [[ ${RES[$s]} -eq 0 ]] || rc=1
done
exit $rc
