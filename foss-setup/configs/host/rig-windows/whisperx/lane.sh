#!/bin/bash
# llama-swap "whisperx" lane (rig Windows mode). llama-swap runs, from native Windows:
#   wsl.exe -d Ubuntu -u root -- /opt/whisperx/lane.sh <port>
# and stops it with `lane.sh stop`. Host networking + WSL mirrored mode, so the server's
# 127.0.0.1:<port> is the same socket Windows llama-swap proxies to.
set -euo pipefail
NAME=whisperx-lane
if [ "${1:-}" = stop ]; then
  docker stop -t 15 "$NAME" >/dev/null 2>&1 || true
  exit 0
fi
PORT=${1:?usage: lane.sh <port>|stop}
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --name "$NAME" --network host --device nvidia.com/gpu=all \
  --env-file /opt/whisperx/.env -e PORT="$PORT" \
  -v /opt/whisperx/cache:/cache -v /opt/whisperx/server.py:/work/server.py:ro \
  whisperx-api:local python -u server.py
