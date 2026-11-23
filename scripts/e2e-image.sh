#!/usr/bin/env bash
# Builds the deploy image locally and runs the end-to-end checks against it: the same artefact
# that goes to AWS, tested on this machine first. Throwaway password and session secret, held in a
# 600 temp file only. Needs Docker running. No AWS calls.
set -euo pipefail

root=$(git rev-parse --show-toplevel)
cd "$root"
IMAGE="stratejaiz-demo:local"
NAME="stratejaiz-e2e"
PORT="${E2E_PORT:-8080}"

uv run stratejaiz package
docker build -t "$IMAGE" var/deploy/bundle

envfile=$(mktemp)
chmod 600 "$envfile"
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; rm -f "$envfile"; }
trap cleanup EXIT
password=$(uv run python -c "import secrets; print(secrets.token_urlsafe(18))")
hash=$(printf '%s\n' "$password" | uv run stratejaiz hash-password)
secret=$(uv run python -c "import secrets; print(secrets.token_urlsafe(48))")
printf 'DEMO_AUTH=on\nDEMO_PASSWORD_HASH=%s\nSESSION_SECRET=%s\n' "$hash" "$secret" > "$envfile"

docker run -d --name "$NAME" --env-file "$envfile" -p "127.0.0.1:$PORT:8080" "$IMAGE" >/dev/null
for _ in $(seq 1 90); do
  curl -sf "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break
  sleep 1
done
docker stats --no-stream --format 'container memory: {{.MemUsage}}' "$NAME"
E2E_PASSWORD="$password" uv run stratejaiz e2e --base "http://127.0.0.1:$PORT"
