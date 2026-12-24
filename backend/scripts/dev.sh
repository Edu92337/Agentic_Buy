#!/usr/bin/env bash
# Start issuer_sim (:8300), vault (:8200), sandbox stores (:8101-8104) and api (:8000), all on 127.0.0.1.
#   backend/scripts/dev.sh            # foreground, Ctrl+C stops everything
# Env: AGENTIC_LLM=scripted|claude (default from backend/.env), AB_REAL_SOURCES=0 to stay offline.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
[[ -x .venv/bin/python ]] || { echo "missing venv: python3.11 -m venv .venv && .venv/bin/pip install -e '.[dev]'"; exit 1; }
.venv/bin/python -m scripts.gen_secrets
[[ -f .secrets/db.env ]] || echo "WARN: no .secrets/db.env — run scripts/db_setup.sh (api/vault need Postgres)"
exec .venv/bin/honcho start -f Procfile
