#!/usr/bin/env bash
# rig-win-07: consumer-end probe of the q4u lane (Qwen4-35B-A3B Uncensored, llama.cpp) in the rig's
# WINDOWS mode, with the credential its real consumer uses — otaku's LiteLLM virtual key
# (LITELLM_OTAKU_VKEY = vault ai_stack.otaku_litellm_key, scope [q4u]). Runs on the mini over the LAN:
#   key -> LiteLLM :4000 in WSL -> native llama-swap :9292 `q4u` -> llama-server.exe -> a completion.
# A text turn and an image turn (the vision lane can report healthy and die on the first image).
# If q4u was NOT loaded before, it is unloaded afterwards so a daily probe does not hold the card
# away from the retro-cable worker's NVENC for the 30-min ttl.
# Prints exactly one RIGWIN_Q4U_OK|RIGWIN_Q4U_BAD line. The key goes to curl through a file
# descriptor, never argv.
set -u
RIG="${RIG_IP:-192.168.10.12}"
bad() { echo "RIGWIN_Q4U_BAD $*"; exit 1; }

key="${LITELLM_OTAKU_VKEY:-}"
[ -n "$key" ] || bad "no LITELLM_OTAKU_VKEY in the verification env"

curl -sf -m 10 "http://$RIG:9292/v1/models" | grep -q '"q4u"' || bad "llama-swap :9292 does not list q4u"

was_loaded=0
curl -sf -m 10 "http://$RIG:9292/running" | grep -q '"model":"q4u"' && was_loaded=1

ask() {
  curl -s -m 600 "http://$RIG:4000/v1/chat/completions" \
    -H @<(printf 'Authorization: Bearer %s\n' "$key") -H "Content-Type: application/json" -d @-
}

t0=$(date +%s)
text=$(ask <<'EOF'
{"model":"q4u","messages":[{"role":"user","content":"Reply with exactly: Q4U_PROBE_OK"}],"max_tokens":400,"temperature":0,"reasoning_effort":"off"}
EOF
)
# A 64x64 PNG, left half red, right half blue: the lane must SEE it, not just accept it.
img=$(python3 - <<'EOF'
import base64, struct, zlib
w = h = 64
rows = b"".join(b"\x00" + (b"\xff\x00\x00" * (w // 2)) + (b"\x00\x00\xff" * (w // 2)) for _ in range(h))
def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
print(base64.b64encode(png).decode())
EOF
)
vision=$(printf '{"model":"q4u","max_tokens":400,"temperature":0,"reasoning_effort":"off","messages":[{"role":"user","content":[{"type":"text","text":"Name the two colors in this image, one word each."},{"type":"image_url","image_url":{"url":"data:image/png;base64,%s"}}]}]}' "$img" | ask)
dt=$(( $(date +%s) - t0 ))

if [ "$was_loaded" = 0 ]; then
  curl -s -m 60 -X POST "http://$RIG:9292/api/models/unload/q4u" >/dev/null || true
fi

echo "$text" | grep -q 'Q4U_PROBE_OK' || bad "text secs=$dt resp=$(echo "$text" | tr -d '\n' | tail -c 200)"
echo "$vision" | grep -qi 'red' && echo "$vision" | grep -qi 'blue' \
  || bad "vision secs=$dt resp=$(echo "$vision" | tr -d '\n' | tail -c 200)"
echo "RIGWIN_Q4U_OK secs=$dt cold=$((1-was_loaded))"
