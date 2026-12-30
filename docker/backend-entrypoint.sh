#!/bin/sh
set -eu

cd /app/backend

# These files are generated only once in the mounted volume and are never
# copied into the image. Environment variables supplied by Compose still win.
python -m scripts.gen_secrets

# Postgres may take a few seconds to accept connections on the first start.
attempt=0
until python -m db.migrate; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then
    echo "database migration did not complete after 120 seconds" >&2
    exit 1
  fi
  echo "waiting for Postgres (migration attempt $attempt/60)" >&2
  sleep 2
done

cleanup() {
  kill "$api_pid" "$vault_pid" "$issuer_pid" "$stores_pid" 2>/dev/null || true
  wait "$api_pid" "$vault_pid" "$issuer_pid" "$stores_pid" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# These services intentionally share one container: the existing browser
# runner restricts its egress to the sandbox stores on 127.0.0.1.
python -m uvicorn issuer_sim.app:app --host 127.0.0.1 --port 8300 --no-access-log &
issuer_pid=$!
python -m uvicorn vault.app:app --host 127.0.0.1 --port 8200 --no-access-log &
vault_pid=$!
python ../sandbox-stores/run.py &
stores_pid=$!
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --no-access-log &
api_pid=$!

wait "$api_pid"
