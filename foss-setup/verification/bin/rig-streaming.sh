#!/usr/bin/env bash
# rig-win-10: is a game stream running on the rig's Windows side right now?
# Prints exactly one word: streaming | idle | unknown.
#   streaming — Vibepollo has an app running (`current_app` in its web API /api/apps), so
#               gaming-mode.ps1 has unloaded the AI lanes and stopped llama-swap ON PURPOSE.
#               That includes a paused session (Moonlight disconnected without quitting).
#   idle      — no app running: llama-swap should be up;
#   unknown   — no creds, no answer (Vibepollo down, rig down or in CachyOS mode).
# The unauthenticated GameStream /serverinfo always says SUNSHINE_SERVER_FREE to an unpaired
# caller, even mid-stream, so it cannot answer this. Creds: VIBEPOLLO_WEB_USER /
# VIBEPOLLO_WEB_PASSWORD in /etc/verification/env (vault apollo_windows.*); the password goes to
# curl on stdin, never argv.
# checks_runner.py uses it to SKIP checks marked `skip_while_streaming: true` instead of paging.
set -u
host="${RIG_STREAM_HOST:-192.168.10.12}"
[ -n "${VIBEPOLLO_WEB_USER:-}" ] && [ -n "${VIBEPOLLO_WEB_PASSWORD:-}" ] || { echo unknown; exit 0; }
jar=$(mktemp); trap 'rm -f "$jar"' EXIT
printf '{"username":"%s","password":"%s","remember_me":false}' "$VIBEPOLLO_WEB_USER" "$VIBEPOLLO_WEB_PASSWORD" \
  | curl -sk -m 8 -c "$jar" -o /dev/null -H 'Content-Type: application/json' --data @- \
    "https://$host:47990/api/auth/login" || { echo unknown; exit 0; }
apps=$(curl -sk -m 8 -b "$jar" "https://$host:47990/api/apps" 2>/dev/null)
case "$apps" in
  *'"current_app":""'*) echo idle ;;
  *'"current_app":"'*) echo streaming ;;
  *) echo unknown ;;
esac
