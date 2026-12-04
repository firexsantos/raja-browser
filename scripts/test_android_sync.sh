#!/usr/bin/env bash
# Uji sinkronisasi Android: unit test kompatibilitas + E2E (HP Kotlin ⇄ server asli ⇄ desktop Python).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
PY="${RAJA_PY:-$ROOT/.venv/bin/python}"
DATA=$(mktemp -d)
PORT=$((20000 + RANDOM % 20000))
"$PY" server/raja_sync_server.py --host 127.0.0.1 --port "$PORT" --data "$DATA" >"$DATA/server.log" 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null; rm -rf "$DATA"' EXIT
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/api/info" >/dev/null && break; sleep 0.1; done
cd android
RAJA_SYNC_URL="http://127.0.0.1:$PORT" RAJA_PY="$PY" ./gradlew :app:testDebugUnitTest --no-daemon --rerun-tasks "$@"
