#!/usr/bin/env bash
# rig-win-09: consumer-end probe of the WhisperX speech-to-text lane in the rig's WINDOWS mode, the
# path Hermes' audio-tools skill takes: multipart POST -> native llama-swap :9292 `whisperx` -> WSL
# docker whisperx-lane (large-v3 + wav2vec2 align + pyannote diarization) -> transcript JSON.
# The sample (assets/whisperx-probe.ogg, 11.9 s) is two macOS voices: Samantha says "Tell Kaylin
# dinner is ready" and the fox sentence, Daniel answers. Pass = all sentences heard, the name
# spelled "Kaelyn" (server.py HOTWORDS/SPELLINGS), AND two distinct speakers labelled.
# The lane evicts strata/q4u while it runs (group "big"); if whisperx was not loaded before, it is
# unloaded afterwards so the card goes straight back instead of waiting out the 120 s ttl.
# Prints exactly one RIGWIN_WHISPERX_OK|RIGWIN_WHISPERX_BAD line.
set -u
RIG="${RIG_IP:-192.168.10.12}"
SAMPLE="${WHISPERX_PROBE:-/opt/verification/assets/whisperx-probe.ogg}"
bad() { echo "RIGWIN_WHISPERX_BAD $*"; exit 1; }

[ -r "$SAMPLE" ] || bad "missing sample $SAMPLE"
curl -sf -m 10 "http://$RIG:9292/v1/models" | grep -q '"whisperx"' || bad "llama-swap :9292 does not list whisperx"
was_loaded=0
curl -sf -m 10 "http://$RIG:9292/running" | grep -q '"model":"whisperx"' && was_loaded=1

t0=$(date +%s)
resp=$(curl -s -m 600 "http://$RIG:9292/v1/audio/transcriptions" -F "file=@$SAMPLE" -F model=whisperx \
  -F diarize=true -F min_speakers=2 -F max_speakers=2)
dt=$(( $(date +%s) - t0 ))
if [ "$was_loaded" = 0 ]; then
  curl -s -m 60 -X POST "http://$RIG:9292/api/models/unload/whisperx" >/dev/null || true
fi

echo "$resp" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit("not JSON")
t = d.get("text", "").lower()
missing = [p for p in ("quick brown fox", "lazy dog", "probe passed") if p not in t]
segs = d.get("segments") or []
if missing:
    sys.exit("missing %s in %r" % (missing, t[:160]))
if "Kaelyn" not in d.get("text", ""):
    sys.exit("name not spelled Kaelyn in %r" % d.get("text", "")[:160])
if len(d.get("speakers") or []) != 2 or segs[0].get("speaker") == segs[-1].get("speaker"):
    sys.exit("diarization speakers=%s first=%s last=%s" % (d.get("speakers"), segs[0].get("speaker"), segs[-1].get("speaker")))
' 2>/tmp/whisperx-e2e.err || bad "secs=$dt $(tail -c 300 /tmp/whisperx-e2e.err) resp=$(echo "$resp" | tr -d '\n' | tail -c 160)"
echo "RIGWIN_WHISPERX_OK secs=$dt cold=$((1-was_loaded))"
