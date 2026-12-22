#!/usr/bin/env bash
# rig-win-16: consumer-end probe of the Basalt-Ampere lanes in the rig's WINDOWS mode, on the path
# Hermes Desktop uses (straight to native llama-swap :9292, no LiteLLM; Basalt takes no key):
#   q4u-basalt — a text turn and an image turn (a vision lane can report healthy and still fail
#                on the first picture); fn-basalt — a text turn.
# Basalt's /health answers 503 while weights load (--health-loading 503), so llama-swap only routes
# once the engine is really up. A lane that was NOT loaded before is unloaded afterwards, so a daily
# probe does not hold the card for the 30-min ttl.
# Prints exactly one RIGWIN_BASALT_OK|RIGWIN_BASALT_BAD line.
set -u
RIG="${RIG_IP:-192.168.10.12}"
bad() { echo "RIGWIN_BASALT_BAD $*"; exit 1; }

models=$(curl -sf -m 10 "http://$RIG:9292/v1/models") || bad "llama-swap :9292 unreachable"
for m in q4u-basalt fn-basalt; do
  echo "$models" | grep -q "\"$m\"" || bad "llama-swap does not list $m"
done
running=$(curl -sf -m 10 "http://$RIG:9292/running")

ask() { curl -s -m 900 "http://$RIG:9292/v1/chat/completions" -H "Content-Type: application/json" -d @-; }
unload_if_cold() {
  echo "$running" | grep -q "\"model\":\"$1\"" || curl -s -m 60 -X POST "http://$RIG:9292/api/models/unload/$1" >/dev/null || true
}

t0=$(date +%s)
text=$(ask <<'EOF'
{"model":"q4u-basalt","messages":[{"role":"user","content":"Reply with exactly: BASALT_PROBE_OK"}],"max_tokens":400,"temperature":0,"reasoning_effort":"none"}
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
vision=$(printf '{"model":"q4u-basalt","max_tokens":400,"temperature":0,"reasoning_effort":"none","messages":[{"role":"user","content":[{"type":"text","text":"Name the two colors in this image, one word each."},{"type":"image_url","image_url":{"url":"data:image/png;base64,%s"}}]}]}' "$img" | ask)
unload_if_cold q4u-basalt
fn=$(ask <<'EOF'
{"model":"fn-basalt","messages":[{"role":"user","content":"Reply with exactly: BASALT_FN_OK"}],"max_tokens":400,"temperature":0,"reasoning_effort":"none"}
EOF
)
unload_if_cold fn-basalt
dt=$(( $(date +%s) - t0 ))

echo "$text" | grep -q 'BASALT_PROBE_OK' || bad "q4u-basalt text secs=$dt resp=$(echo "$text" | tr -d '\n' | tail -c 200)"
v=$(echo "$vision" | tr 'A-Z' 'a-z')
{ echo "$v" | grep -q red && echo "$v" | grep -q blue; } || bad "q4u-basalt vision secs=$dt resp=$(echo "$vision" | tr -d '\n' | tail -c 200)"
echo "$fn" | grep -q 'BASALT_FN_OK' || bad "fn-basalt text secs=$dt resp=$(echo "$fn" | tr -d '\n' | tail -c 200)"
echo "RIGWIN_BASALT_OK secs=$dt"
