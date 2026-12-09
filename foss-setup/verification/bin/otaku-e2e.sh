#!/usr/bin/env bash
# rig-win-08: consumer-end probe of otaku (rig Windows mode) through the path the browser takes —
# https://otaku.tabaska.us (mini Caddy) -> rig :9600. Signs in with the real password
# (OTAKU_WEB_PASSWORD = vault otaku.web_password, sent as the request body on stdin, never argv),
# then asks otaku what IT sees: the Generic provider (LiteLLM, q4u-only key) must list q4u and the
# pinned writing model must be generic/q4u. Read-only: no story is touched. A real completion with
# the same key is rig-win-q4u-e2e. Prints exactly one OTAKU_OK|OTAKU_BAD line.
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
writing=$(echo "$app" | python3 -c 'import json, sys; w = json.load(sys.stdin)["models"]["writing"]; print(w["provider"] + "/" + w["name"])' 2>/dev/null)
[ "$writing" = "generic/q4u" ] || bad "writing model is '$writing' (want generic/q4u)"

echo "OTAKU_OK writing=$writing"
