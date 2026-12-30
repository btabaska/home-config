# Checks — rig-windows

`foss-setup/verification/checks.d/rig-windows.yaml` — 24 check(s). Run hourly/daily by the verification harness; page via ntfy. See [Verification runbook](../../runbooks/verification.md).

## `rig-mode-known`

rig answers as CachyOS or Windows (sshd banner on 192.168.10.12:22)

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-05` · **enabled:** True
- **expects:** `^(linux|windows)$`

```bash
/opt/verification/bin/rig-mode.sh
```

## `rig-win-gateway`

rig Windows mode: LiteLLM :4000 live + llama-swap :9292 lists strata, q4u and whisperx (LAN)

- **host:** `url` · **severity:** `warn` · **guards task:** `rig-win-04` · **enabled:** True
- **expects:** `^litellm=200 strata_listed=1 q4u_listed=1 whisperx_listed=1$`

```bash
l=$(curl -s -o /dev/null -m 10 -w '%{http_code}' http://192.168.10.12:4000/health/liveliness); m=$(curl -s -m 10 http://192.168.10.12:9292/v1/models); s=$(echo "$m" | grep -c '"id":"strata"'); q=$(echo "$m" | grep -c '"id":"q4u"'); w=$(echo "$m" | grep -c '"id":"whisperx"'); echo "litellm=$l strata_listed=$s q4u_listed=$q whisperx_listed=$w"
```

## `rig-win-stream-serverinfo`

rig Windows mode: Vibepollo answers GameStream /serverinfo on :47989 with its virtual display driver ready

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-10` · **enabled:** True
- **expects:** `^VIBEPOLLO_OK state=SUNSHINE_SERVER_(FREE|BUSY) vdd_ready=true$`

```bash
out=$(curl -s -m 10 http://192.168.10.12:47989/serverinfo); st=$(echo "$out" | sed -n 's/.*<state>\([^<]*\)<.*/\1/p'); vdd=$(echo "$out" | sed -n 's/.*<VirtualDisplayDriverReady>\([^<]*\)<.*/\1/p'); case "$out" in *'status_code="200"'*) echo "VIBEPOLLO_OK state=${st:-?} vdd_ready=${vdd:-?}";; *) printf 'VIBEPOLLO_BAD %.120s\n' "${out:-empty-response}";; esac
```

## `rig-win-moondeck-buddy`

rig Windows mode: MoonDeck Buddy API answers on :59999 (MoonDeck can launch games)

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-10` · **enabled:** True
- **expects:** `^buddy=\{"version":[0-9]+\}$`

```bash
v=$(curl -sk -m 10 https://192.168.10.12:59999/apiVersion); echo "buddy=${v:-no-answer}"
```

## `rig-win-strata-e2e`

rig Windows mode: real Strata completion via LiteLLM -> llama-swap shim -> native Strata

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-02` · **enabled:** True
- **expects:** `^RIGWIN_STRATA_OK `

```bash
bash /opt/verification/bin/rig-win-strata-e2e.sh
```

## `rig-win-tailnet`

rig Windows mode: on the tailnet as rig-win (LiteLLM answers via rig-win.tailb31641.ts.net)

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-06` · **enabled:** True
- **expects:** `^litellm_via_tailnet=200$`

```bash
curl -s -o /dev/null -m 15 -w 'litellm_via_tailnet=%{http_code}\n' http://rig-win.tailb31641.ts.net:4000/health/liveliness
```

## `rig-win-q4u-e2e`

rig Windows mode: real q4u text + image completion with otaku's key via LiteLLM -> llama-swap -> llama.cpp

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-07` · **enabled:** True
- **expects:** `^RIGWIN_Q4U_OK `

```bash
bash /opt/verification/bin/rig-win-q4u-e2e.sh
```

## `rig-win-basalt-e2e`

rig Windows mode: Basalt-Ampere lanes q4u-basalt (text + image) and fn-basalt (text) via llama-swap

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-16` · **enabled:** True
- **expects:** `^RIGWIN_BASALT_OK `

```bash
bash /opt/verification/bin/rig-win-basalt-e2e.sh
```

## `rig-win-glimmer-u-e2e`

rig Windows mode: glimmer-u (uncensored Glimmer 1.5) answers, does not refuse, serves the 512K context Hermes expects

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-17` · **enabled:** True
- **expects:** `^RIGWIN_GLIMMERU_OK `

```bash
bash /opt/verification/bin/rig-win-glimmer-u-e2e.sh
```

## `rig-win-whisperx-e2e`

rig Windows mode: WhisperX lane transcribes + diarizes a two-voice sample via llama-swap, spells Kaelyn

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-09` · **enabled:** True
- **expects:** `^RIGWIN_WHISPERX_OK `

```bash
bash /opt/verification/bin/rig-win-whisperx-e2e.sh
```

## `rig-win-embed-e2e`

rig Windows mode: embed lane (CPU) tells the same news from different news and never takes the card

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-32` · **enabled:** True
- **expects:** `^RIGWIN_EMBED_OK `

```bash
bash /opt/verification/bin/rig-win-embed-e2e.sh
```

## `otaku-e2e`

otaku: signs in via otaku.tabaska.us; Generic provider (llama-swap) lists q4u; writing generic/q4u with its 262144 window

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-08` · **enabled:** False
- **expects:** `^OTAKU_OK `

```bash
bash /opt/verification/bin/otaku-e2e.sh
```

## `containers-manifest-rig-windows`

rig Windows mode: WSL containers match coverage manifest

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-05` · **enabled:** True
- **expects:** `COVERAGE_OK`

```bash
ssh -o BatchMode=yes -o ConnectTimeout=10 rig-win containers | tr -d '\r' | grep -vx whisperx-lane | LC_ALL=C sort | diff /opt/verification/coverage/rig-windows.containers - && echo COVERAGE_OK
```

## `retro-cable-worker-progress`

retro-cable rig worker: progress.json at the LiveTV root updated within 8 h (7 d when idle with an empty queue)

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-03` · **enabled:** True
- **expects:** `^WORKER_PROGRESS_OK `

```bash
f=/mnt/nas-livetv/progress.json; m=$(stat -c %Y "$f" 2>/dev/null || echo 0); age=$(( $(date +%s) - m )); idle=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(int(d.get("state")=="idle" and sum(g["total"]-g["done"] for g in d.get("groups",[]))==0))' "$f" 2>/dev/null || echo 0); if [ "$age" -lt 28800 ]; then echo "WORKER_PROGRESS_OK age=${age}s"; elif [ "$idle" = 1 ] && [ "$age" -lt 604800 ]; then echo "WORKER_PROGRESS_OK idle_drained age=${age}s"; else echo "WORKER_PROGRESS_STALE age=${age}s idle_drained=${idle}"; fi
```

## `rig-win-invokeai-vhost`

InvokeAI: invoke.tabaska.us serves the wake page or the app (never wakes it)

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-11` · **enabled:** True
- **expects:** `^(Starting InvokeAI|<title>Invoke)`

```bash
curl -sk -m 10 --resolve invoke.tabaska.us:443:127.0.0.1 https://invoke.tabaska.us/ | grep -oE 'Starting InvokeAI|<title>Invoke[^<]*' | head -1
```

## `rig-win-invoke-mobile`

InvokeAI Mobile: /mobile/ serves the patched phone app; its Qwen/Z-Image/Klein/Krea-2 graph nodes and the expand-prompt route exist in InvokeAI

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-13` · **enabled:** True
- **expects:** `^INVOKE_MOBILE_OK `

```bash
bash /opt/verification/bin/invoke-mobile-probe.sh
```

## `rig-win-invokeai-lane`

InvokeAI: llama-swap on the rig defines the invokeai lane

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-11` · **enabled:** True
- **expects:** `^LANE_OK$`

```bash
curl -s -m 10 http://192.168.10.12:9292/v1/models | python3 -c "import json,sys; print('LANE_OK' if any(m.get('id')=='invokeai' for m in json.load(sys.stdin)['data']) else 'LANE_MISSING')"
```

## `rig-win-invokeai-e2e`

InvokeAI: wakes via invoke.tabaska.us, makes a 512px Z-Image image, edits it with uncensored Klein 9B, the text LLM confirms the edit, hands the card back

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-11` · **enabled:** True
- **expects:** `^INVOKEAI_E2E_(OK|SKIP_GPU_BUSY)`

```bash
python3 /opt/verification/bin/invokeai-e2e.py
```

## `rig-win-unsloth-vhost`

Unsloth Studio: unsloth.tabaska.us serves the wake page or the app to a browser (never wakes it)

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-18` · **enabled:** True
- **expects:** `^(Starting Unsloth|<title>Unsloth)`

```bash
curl -sk -m 10 -H 'Accept: text/html' --resolve unsloth.tabaska.us:443:127.0.0.1 https://unsloth.tabaska.us/ | grep -oE 'Starting Unsloth|<title>Unsloth' | head -1
```

## `rig-win-unsloth-lane`

Unsloth Studio: llama-swap on the rig defines the unsloth lane

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-18` · **enabled:** True
- **expects:** `^LANE_OK$`

```bash
curl -s -m 10 http://192.168.10.12:9292/v1/models | python3 -c "import json,sys; print('LANE_OK' if any(m.get('id')=='unsloth' for m in json.load(sys.stdin)['data']) else 'LANE_MISSING')"
```

## `rig-win-unsloth-e2e`

Unsloth Studio: an API call wakes it via unsloth.tabaska.us, Z-Image Turbo makes a 512px image, Kokoro speaks a line, hands the card back

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-18` · **enabled:** True
- **expects:** `^UNSLOTH_E2E_(OK|SKIP_GPU_BUSY)`

```bash
python3 /opt/verification/bin/unsloth-e2e.py
```

## `rig-win-aitk-vhost`

ai-toolkit: lora.tabaska.us serves the UI and its API refuses unauthenticated calls

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-12` · **enabled:** True
- **expects:** `^AITK_VHOST_OK `

```bash
python3 /opt/verification/bin/aitk-check.py vhost
```

## `rig-win-aitk-api`

ai-toolkit: signed in through lora.tabaska.us, the jobs API answers

- **host:** `mini` · **severity:** `warn` · **guards task:** `rig-win-12` · **enabled:** True
- **expects:** `^AITK_API_OK `

```bash
python3 /opt/verification/bin/aitk-check.py api
```

## `rig-win-training-mode-consistent`

training mode: llama-swap is only down while an ai-toolkit job is actually running

- **host:** `mini` · **severity:** `crit` · **guards task:** `rig-win-12` · **enabled:** True
- **expects:** `^TRAINING_MODE_OK `

```bash
python3 /opt/verification/bin/aitk-check.py consistent
```

[← All checks](index.md) · [Verification runbook](../../runbooks/verification.md)
