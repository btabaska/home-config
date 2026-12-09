#!/usr/bin/env bash
# rig-win-08: consumer-end probe of otaku (rig Windows mode) through the path the browser takes —
# https://otaku.tabaska.us (mini Caddy) -> rig :9600. Signs in with the real password
# (OTAKU_WEB_PASSWORD = vault otaku.web_password, sent as the request body on stdin, never argv),
# then asks otaku what IT sees: its Generic provider (pointed at llama-swap :9292/v1) must list q4u,
# the pinned writing model must be generic/q4u, and otaku must know q4u's 262144-token window — an
# unknown window silently cuts every story to otaku's 8192 default (2026-12-08). Listing llama-swap's
# /v1/models never loads a model. Read-only: no story is touched. A real completion on q4u is
# rig-win-q4u-e2e. Prints exactly one OTAKU_OK|OTAKU_BAD line.
set -u
URL="${OTAKU_URL:-https://otaku.tabaska.us}"
bad() { echo "OTAKU_BAD $*"; exit 1; }

pw="${OTAKU_WEB_PASSWORD:-}"
[ -n "$pw" ] || bad "no OTAKU_WEB_PASSWORD in the verification env"
jar=$(mktemp); trap 'rm -f "$jar"' EXIT

anon=$(curl -s -o /dev/null -m 15 -w '%{http_code}' "$URL/api/app")
[ "$anon" = 401 ] || bad "unauthenticated /api/app answered $anon (want 401)"

code=$(PW="$pw" python3 -c 'import json, os; print(json.dumps({"password": os.environ["PW"], "remember": False}))' \
  | curl -s -o /dev/null -m 30 -w '%{http_code}' -c "$jar" -H 'Content-Type: application/json' --data-binary @- "$URL/api/login")
[ "$code" = 200 ] || bad "login answered $code"

models=$(curl -s -m 60 -b "$jar" "$URL/api/providers/generic/models")
echo "$models" | grep -q '"name": *"q4u"' || bad "generic provider does not list q4u: $(echo "$models" | tail -c 200)"

app=$(curl -s -m 30 -b "$jar" "$URL/api/app")
read -r writing window < <(echo "$app" | python3 -c 'import json, sys; d = json.load(sys.stdin); w = d["models"]["writing"]; print(w["provider"] + "/" + w["name"], d["model"].get("context_window"))' 2>/dev/null)
[ "$writing" = "generic/q4u" ] || bad "writing model is '$writing' (want generic/q4u)"
[ "$window" = 262144 ] || bad "otaku sees q4u's window as '$window' (want 262144; unknown = 8192 cut)"

echo "OTAKU_OK writing=$writing window=$window"
