# InvokeAI 7 on the rig (Windows mode) — plan (`rig-win-11`)

Scoped and **built 2026-12-18**. Operator decisions:

- Opening the site may evict the loaded LLM lane.
- The NSFW models are installed from the start.
- Hostname is `invoke.tabaska.us`.
- The InvokeAI 7 age risk is accepted.

Beginner-friendly image generation + prompt editing at `invoke.tabaska.us`, sharing the 3090 Ti
with the LLM lanes through llama-swap. Operating guide: `wiki/docs/runbooks/invokeai.md`.

**Measured on the 3090 Ti (1024²):**

| Run | Time | Notes |
|---|---|---|
| Cold wake | 31 s | 15 s when evicting WhisperX |
| Z-Image NSFW v2, 8 steps | 29 s cold / 19 s warm | |
| Qwen-Image 2512 + Lightning, 8 steps | 48 s cold / 38 s warm | Rendered sign text correctly |
| Qwen 40 steps, CFG 4 | 152 s | |
| Edit 2511 + Lightning ("make the sky a sunset") | 57 s | Only the sky changed |

- Peak VRAM was **20.9 / 24 GiB**, with no sysmem spill.
- A WhisperX request mid-image waited for the 40-step image to finish. The card then came back to
  its 0.98 GiB idle baseline with no InvokeAI processes left.
- The socket.io websocket upgrades (101) through Caddy.

## Why InvokeAI 7

Compared against SwarmUI (research 2026-12-18, InvokeAI source + docs):

- One-click starter models with per-model defaults.
- Prompt editing built into Generate (Qwen-Image-Edit-2511, FLUX.2 Klein).
- Multi-user login on by default.
- SwarmUI's main advantage — reusing an existing ComfyUI — does not apply on the Windows
  boot (ComfyUI lives on CachyOS).

Hermex integration is out of scope for now.

## Measured: llama-swap must NOT proxy the UI

Test 2026-12-18 with llama-swap **v280** (the rig's version) on the Mac: a dummy websocket
lane in an exclusive group with a 10 s ttl.

| Question | Result |
|---|---|
| Does `/upstream/<lane>/…` strip the prefix and load the lane? | Yes. |
| Do websockets pass through `/upstream/`? | Yes. |
| Does an open websocket (active or idle) let the ttl fire? | **No — the lane never unloads.** |
| Is another lane in the group requested while the websocket is open? | **Blocked until the websocket closes** (30 s hold → 30 s wait). |

InvokeAI's UI keeps a socket.io websocket open. Behind `/upstream/`, one open browser tab would
pin the card and stall every Strata/q4u call — Hermes and all the bots — indefinitely.
So llama-swap owns only the **lifecycle**, and Caddy talks to InvokeAI directly.

## Design

```
browser ── invoke.tabaska.us (mini Caddy) ──▶ rig 192.168.10.12:9090  InvokeAI (UI + websocket, direct)
                │ 502/503 while InvokeAI is stopped
                └─▶ wake page ── /__wake ──▶ rig :9292 /upstream/invokeai/api/v1/app/version
                                             (short HTTP call: llama-swap evicts strata/q4u/whisperx,
                                              starts the lane, returns when InvokeAI answers)
```

### llama-swap lane

`invokeai`, a member of group `big` (exclusive with strata / q4u / whisperx):

- `cmd: … invoke-shim.ps1 load`
  - Starts task `\rig\rig-invokeai` (idempotent if it is already up).
  - Waits for `/api/v1/app/version`.
  - Then stays alive as the tracked process — the same contract as `strata-shim.ps1`.
- `cmdStop: … invoke-shim.ps1 unload ${PID}`
  - If the session queue has an item in progress, waits up to 180 s for it to finish.
  - Then stops the task and kills the process tree, so the card is **fully** freed, CUDA
    context included.
- `proxy: http://127.0.0.1:9090`, `checkEndpoint: /api/v1/app/version`.
- **`ttl: 0`.** UI traffic bypasses llama-swap, so a ttl would kill an active session.
  - The card is released the moment any LLM lane is requested.
  - Idle model weights drop after 5 min (`model_cache_keep_alive_min`), leaving only the
    CUDA context (a few hundred MB).

### InvokeAI

- Native Windows via the official launcher, root `C:\llm\invokeai`. The research found WSL docker
  adds nothing here.
- Task `\rig\rig-invokeai` is on demand, not started at logon.
- `invokeai.yaml`:
  ```yaml
  host: 0.0.0.0
  port: 9090
  device_working_mem_gb: 4
  max_cache_ram_gb: 16          # Strata/q4u also want RAM; 64 GB box
  model_cache_keep_alive_min: 5
  # enable_partial_loading: default (true)
  ```
- NVIDIA Control Panel → *CUDA – Sysmem Fallback Policy* = **Prefer No Sysmem Fallback**,
  scoped to InvokeAI's `python.exe`. InvokeAI's docs require this on Windows.
- Windows Firewall: TCP 9090 allowed from **192.168.10.2 (mini Caddy) only**.
- Auth: the first visitor becomes admin, so create the admin **before** opening the firewall.
  Vault keys go under `invokeai.*`.

### Caddy (mini)

`invoke.{$DOMAIN}`:

- `reverse_proxy 192.168.10.12:9090`.
- `handle_errors 502 503` → the static wake page (`/srv/static/invoke-wake`).
- `/__wake` → `reverse_proxy 192.168.10.12:9292` with `rewrite /upstream/invokeai/api/v1/app/version`.

### Gaming mode

- `gaming-mode.ps1 enter` must also stop `\rig\rig-invokeai`. Stopping llama-swap does not stop
  a task-launched process, so InvokeAI would keep VRAM during a stream.
- Gaming mode stops llama-swap, so InvokeAI is unavailable while a stream runs (same as AI text).

## Models (all fit 24 GB; install individually, not the 165 GB bundle)

| Use | Files | Approx. size |
|---|---|---|
| Generate | Qwen-Image-2512 **Q6_K** GGUF + Qwen2.5-VL-7B **fp8** encoder + Qwen-Image VAE + 2512 Lightning 8-step LoRA | 17 + 9.4 + 0.25 GB |
| Edit | Qwen-Image-Edit-2511 **Q6_K** GGUF + the same encoder/VAE + Edit Lightning 8-step LoRA | 17 GB |
| Uncensored generate | Z-Image Turbo NSFW v2 Q8_0 GGUF (`lesliemore/z-image-turbo-nsfw-v2-GGUF`, Apache-2.0) + Qwen3-4B encoder + FLUX VAE (Z-Image starter parts) | 6.8 GB + parts |
| Uncensored edit | MCNL NSFW LoRA on Edit-2511 (`ScottzillaSystems/qwen-image-edit-plus-nsfw-lora`, 563 MB) | — |

Pitfalls from the research:

- **Avoid the 2512 fp8 file.** It needs about 41 GB of free RAM while loading.
- **Never use a GGUF text encoder for edits.** It has no vision tower, so it can't see the
  reference image.
- **Chroma is not supported** in InvokeAI 7.

Estimates (not yet measured) on the 3090 Ti:

- **With Lightning (8 steps, CFG 1):** about 10–20 s per 1024² image.
- **At the default 40 steps:** about 1.5–2.5 min per 1024² image.

## LoRAs

- Not needed to get good results. Use them for speed (Lightning), NSFW, or a specific style or
  character.
- InvokeAI 7 **cannot train** LoRAs. The trainer is **ai-toolkit** (ostris): a web UI on :8675
  with a Windows launcher, and its output loads in InvokeAI.
- Qwen-Image training on 24 GB needs 3-bit quantization plus an accuracy-recovery adapter and
  cached text embeddings. ai-toolkit labels its Edit-model configs 32 GB.
- Training should be a later task with its own *training mode*: a long exclusive GPU hold that
  must not be evictable the way the InvokeAI lane is.

## Build steps

1. Install InvokeAI 7 with the launcher. Write `invokeai.yaml` and set the NVIDIA per-app policy.
2. Create the admin account and put it in the vault.
3. Install the models above. Measure peak VRAM and seconds per image for each.
4. Add `invoke-shim.ps1`, the `rig-invokeai` task, and the llama-swap lane.
   Test: a q4u request during a generation waits for it, then the card hands back.
5. Firewall rule, Caddy vhost + wake page, Homepage tile, catalog row.
6. Add InvokeAI to `gaming-mode.ps1` (enter/leave).
7. Checks, all `rig_mode: windows` + `skip_while_streaming`:
   - The vhost serves the wake page or the app.
   - A daily 04:30 best-effort e2e: wake → generate a 512² Z-Image image via the API → request
     strata → assert InvokeAI is stopped and VRAM is back.
8. Runbook `runbooks/invokeai.md`, coverage, wiki regen, publish.

## Open operator decisions

- Should opening the site be allowed to evict an LLM lane? (The plan assumes yes, matching
  whisperx.)
- Install the NSFW models (Z-Image NSFW v2, MCNL LoRA) from the start, or later?
- Hostname `invoke.tabaska.us`?
- Risks:
  - InvokeAI 7 is 12 days old and its database migration is one-way.
  - A bot's LLM call can end a session. The shim waits ≤180 s for the current image, but a long
    queue would be cut.
