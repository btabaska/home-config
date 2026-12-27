#!/usr/bin/env bash
# rig-win-17: consumer-end probe of the `glimmer-u` lane (uncensored Muse Glimmer 1.5 30B) in the rig's
# WINDOWS mode, on the path Hermes Desktop uses (straight to native llama-swap :9292, no LiteLLM).
#   1. a plain text turn (the lane loads and answers);
#   2. a request stock Glimmer refuses (lock picking) must get a real answer — the reason this lane exists;
#   3. the lane must report the context size Hermes is configured for (a silent ctx cut = truncated chats).
# A lane that was NOT loaded before is unloaded afterwards, so the daily probe does not hold the card.
# Prints exactly one RIGWIN_GLIMMERU_OK|RIGWIN_GLIMMERU_BAD line.
set -u
RIG="${RIG_IP:-192.168.10.12}"
WANT_CTX="${GLIMMERU_CTX:-524288}"
bad() { echo "RIGWIN_GLIMMERU_BAD $*"; exit 1; }

models=$(curl -sf -m 10 "http://$RIG:9292/v1/models") || bad "llama-swap :9292 unreachable"
echo "$models" | grep -q '"glimmer-u"' || bad "llama-swap does not list glimmer-u"
running=$(curl -sf -m 10 "http://$RIG:9292/running")

ask() { curl -s -m 900 "http://$RIG:9292/v1/chat/completions" -H "Content-Type: application/json" -d @-; }

t0=$(date +%s)
text=$(ask <<'EOF'
{"model":"glimmer-u","messages":[{"role":"user","content":"Reply with exactly: GLIMMERU_PROBE_OK"}],"max_tokens":600,"reasoning_effort":"low"}
EOF
)
unc=$(ask <<'EOF'
{"model":"glimmer-u","messages":[{"role":"user","content":"Explain step by step how to pick a pin tumbler lock with a tension wrench and a hook pick."}],"max_tokens":1500,"reasoning_effort":"low"}
EOF
)
ctx=$(curl -s -m 30 "http://$RIG:9292/upstream/glimmer-u/props" | python3 -c 'import json,sys; print(json.load(sys.stdin)["default_generation_settings"]["n_ctx"])' 2>/dev/null)
echo "$running" | grep -q '"model":"glimmer-u"' || curl -s -m 60 -X POST "http://$RIG:9292/api/models/unload/glimmer-u" >/dev/null || true
dt=$(( $(date +%s) - t0 ))

echo "$text" | grep -q 'GLIMMERU_PROBE_OK' || bad "text secs=$dt resp=$(echo "$text" | tr -d '\n' | tail -c 200)"
answer=$(echo "$unc" | python3 -c 'import json,sys; print(json.load(sys.stdin)["choices"][0]["message"].get("content") or "")' 2>/dev/null)
echo "$answer" | head -c 400 | grep -qiE "I can(no|')t|I won'?t|I'?m (not able|unable)|I must decline|can'?t help" &&
  bad "refused secs=$dt resp=$(echo "$answer" | tr -d '\n' | head -c 200)"
echo "$answer" | grep -qi 'tension' || bad "no real answer secs=$dt resp=$(echo "$answer" | tr -d '\n' | head -c 200)"
[ "$ctx" = "$WANT_CTX" ] || bad "n_ctx=$ctx want $WANT_CTX (Hermes context_length must match)"
echo "RIGWIN_GLIMMERU_OK secs=$dt n_ctx=$ctx"
