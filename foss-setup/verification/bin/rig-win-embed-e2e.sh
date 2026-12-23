#!/usr/bin/env bash
# read-32 (2026-12-22): consumer-end probe of the embedding lane in the rig's WINDOWS mode, the path the paper's
# story memory takes (~/.hermes/scripts/story_memory.py on the Mac): POST /v1/embeddings -> native llama-swap :9292
# `embed` -> CPU-only llama-server (Qwen3-Embedding-0.6B). Three headlines with the same instruction prefix as
# story_memory.py: two outlets reporting the same lawsuit and one different story about the same lake. Pass =
# 1024 dims, the same-news pair is clearly closer than the different pair, AND whatever lane was loaded in
# group "big" before (strata, q4u, ...) is still loaded after: the lane must never take the card.
# Prints exactly one RIGWIN_EMBED_OK|RIGWIN_EMBED_BAD line.
set -u
RIG="${RIG_IP:-192.168.10.12}"
bad() { echo "RIGWIN_EMBED_BAD $*"; exit 1; }

curl -sf -m 10 "http://$RIG:9292/v1/models" | grep -q '"embed"' || bad "llama-swap :9292 does not list embed"
before=$(curl -sf -m 10 "http://$RIG:9292/running" | python3 -c '
import json, sys
print(" ".join(sorted(r["model"] for r in json.load(sys.stdin).get("running", []) if r["model"] != "embed")))')

t0=$(date +%s)
resp=$(python3 - <<'PY' | curl -s -m 300 -H 'Content-Type: application/json' --data-binary @- "http://$RIG:9292/v1/embeddings"
import json
p = "Instruct: Identify the news event this story reports\nQuery: "
print(json.dumps({"model": "embed", "input": [p + t for t in (
    "Rochester, Monroe County sue Trump over 'Lake America'. The city and county filed suit over the order renaming Lake Ontario.",
    "Upstate New York governments sue Trump over renaming Lake Ontario. Local governments went to court over the new name.",
    "Lake Ontario water levels expected to stay low this winter. The water board says levels are below average.")]}))
PY
)
dt=$(( $(date +%s) - t0 ))
after=$(curl -sf -m 10 "http://$RIG:9292/running" | python3 -c '
import json, sys
print(" ".join(sorted(r["model"] for r in json.load(sys.stdin).get("running", []) if r["model"] != "embed")))')

out=$(echo "$resp" | python3 -c '
import json, math, sys
try:
    d = sorted(json.load(sys.stdin)["data"], key=lambda x: x["index"])
except (ValueError, KeyError):
    sys.exit("not an embeddings reply")
v = [x["embedding"] for x in d]
if len(v) != 3 or any(len(x) != 1024 for x in v):
    sys.exit("want 3 x 1024 dims, got %s" % [len(x) for x in v])
cos = lambda a, b: sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
same, diff = cos(v[0], v[1]), cos(v[0], v[2])
if same < diff + 0.1:
    sys.exit("same-news %.3f not clearly above different-news %.3f" % (same, diff))
print("same=%.3f different=%.3f" % (same, diff))' 2>&1) || bad "$out"
[ "$before" = "$after" ] || bad "the card lane changed: before [$before] after [$after]"
echo "RIGWIN_EMBED_OK $out ${dt}s big=[${before:-none}]"
