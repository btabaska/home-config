#!/usr/bin/env bash
# rig-win-05: consumer-end probe of the Strata lane in the rig's WINDOWS mode (the CachyOS
# twin is local-ai-tooling scripts/strata-e2e.sh, run on the rig). Runs on the mini over the
# LAN, the path every consumer uses:
#   virtual key (LITELLM_VKEY = vault ai_stack.litellm_ops_agent_key, scope incl. strata)
#   -> LiteLLM :4000 in WSL -> native llama-swap :9292 `strata` -> since rig-win-16 (2026-12-22) an alias of
#   the `fn-basalt` lane (Basalt-Ampere, same weights); the Strata engine is the rollback lane `strata-engine`
#   -> native Windows Strata 127.0.0.1:8090 -> a real completion comes back.
# If the lane was NOT loaded before, it is unloaded afterwards so a daily probe does not hold
# the card (and its NVENC headroom) away from the retro-cable worker for the 30-min ttl.
# Prints exactly one RIGWIN_STRATA_OK|RIGWIN_STRATA_BAD line. The key goes to curl through a
# file descriptor, never argv.
set -u
RIG="${RIG_IP:-192.168.10.12}"
bad() { echo "RIGWIN_STRATA_BAD $*"; exit 1; }

key="${LITELLM_VKEY:-}"
[ -n "$key" ] || bad "no LITELLM_VKEY in the verification env"

curl -sf -m 10 "http://$RIG:9292/v1/models" | grep -q '"strata"' || bad "llama-swap :9292 does not list strata"

was_loaded=0
LANE="${STRATA_LANE:-fn-basalt}"   # the llama-swap lane that answers to `strata`
curl -sf -m 10 "http://$RIG:9292/running" | grep -q "\"model\":\"$LANE\"" && was_loaded=1

t0=$(date +%s)
resp=$(curl -s -m 840 "http://$RIG:4000/v1/chat/completions" \
  -H @<(printf 'Authorization: Bearer %s\n' "$key") -H "Content-Type: application/json" \
  -d '{"model":"strata","messages":[{"role":"user","content":"Reply with exactly: STRATA_PROBE_OK"}],"max_tokens":64,"temperature":0,"reasoning_effort":"none"}')
dt=$(( $(date +%s) - t0 ))

if [ "$was_loaded" = 0 ]; then
  curl -s -m 360 -X POST "http://$RIG:9292/api/models/unload/$LANE" >/dev/null || true
fi

echo "$resp" | grep -q 'STRATA_PROBE_OK' \
  && echo "RIGWIN_STRATA_OK secs=$dt cold=$((1-was_loaded))" \
  || bad "secs=$dt resp=$(echo "$resp" | tr -d '\n' | tail -c 200)"
