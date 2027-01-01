# Unsloth Studio (chat + Creative Studio: images, video, audio)

## Windows mode (rig-win-18, 2026-12-30)

Unsloth Studio runs natively on **rig-win** (the 3090 Ti) at **https://unsloth.tabaska.us**, and
**Unsloth Desktop** on the MacBook uses it. "Unsloth Creative" is not a separate app: it is the
Images, Video and Audio pages inside Unsloth Desktop / Studio (release notes v0.1.944-beta).

### Using it

- **On the Mac, Unsloth Desktop** (`/Applications/Unsloth.app`):
  - **Chat:** pick a model under the **rig-win chat models** connection (`strata`, `q4u`, `glimmer-u`,
    `glimmer`). These are the same llama-swap lanes Hermes uses; nothing is loaded on the Mac.
  - **Images:** on the Images page, choose **rig-win (RTX 3090 Ti)** as where to run, then pick a
    model. The picture is made on the rig and comes back to the Mac.
  - **Video and audio do not run remotely in this build** (the Desktop app only sends chat and
    images to another computer; video only goes to paid cloud providers). Use the web page below.
    The MacBook (M2, 8 GB) is too small to run them itself.
- **In a browser, https://unsloth.tabaska.us** — the full Studio running on the rig, every page
  (Images, Video, Audio). Sign in as `unsloth`, password vault `unsloth_windows.password`.
- **Waking:** while Studio is stopped, a browser sees **"Starting Unsloth…"** and it wakes in under a
  minute; the Mac app's first request wakes it the same way (about 45 s). While Studio runs, the chat
  models on the rig are paused. **Any chat or bot request ends Studio** (a job mid-generation gets up
  to 3 min to finish). Game streams and LoRA training stop it too.

### Models on the rig (HF cache `C:\Users\Brandon Tabaska\.cache\huggingface\hub`)

| Page | Model | Size |
|------|-------|------|
| Images | FLUX-3 Image Klein (FP8) — make and edit pictures | 12 GB |
| Images | Qwen-Image-2.1 (FP8) — more detail | 17 GB |
| Images | Z-Image Turbo — fast, 8 steps | 15 GB |
| Video | Cosmos3-Edge — quick clips | 9 GB |
| Video | LTX-2.5 (FP8) — video with sound | 47 GB |
| Video | Wan 2.2 TI2V 5B (Q4_K_M GGUF) — photo to video | 14 GB |
| Audio | Kokoro 82M, Ming 3.0 TTS, PocketTTS, VoxCPM2 (speak / clone), Qwen3-TTS VoiceDesign, Stable Audio 3 Small SFX | 11 GB |

Not downloaded (operator choice 2026-12-30, add from the app if wanted): MiniMax-H3-Image (50 GB,
combine pictures), Cosmos3-Nano (33 GB), music models. To fetch more without Studio running (a
llama-swap eviction would cut a Studio download): list the files with Studio's
`POST /api/inference/{images|video}/download-plan`, then run
`C:\llm\unsloth\studio\unsloth_studio\Scripts\hf.exe download <repo> <files…>` (what
`C:\llm\unsloth\fetch.ps1`, task `\rig\rig-unsloth-fetch`, did for the set above), then
`clear-stale-markers.py --apply` (see Gotchas).

### How it is wired

```
Mac Unsloth Desktop ─┬─ chat ───▶ http://100.115.83.17:9292/v1 (rig-win llama-swap, tailnet IP)
                     └─ images ─▶ https://unsloth.tabaska.us/v1 ─▶ mini Caddy ─▶ rig-win :8210 Studio
browser ─────────────────────▶ https://unsloth.tabaska.us ─────────┘
Studio stopped:  browser → wake page → /__wake → llama-swap /upstream/unsloth/api/health
                 API call → Caddy replays it through llama-swap /upstream/unsloth/<path> (starts it)
```

- **rig-win:** install `C:\llm\unsloth\studio` (`install.ps1` from the pinned release tag,
  `UNSLOTH_STUDIO_HOME` set, no autostart, no PyTorch). Task `\rig\rig-unsloth` (no trigger) runs
  `C:\llm\unsloth\unsloth-serve.ps1`: `unsloth studio -H 0.0.0.0 -p 8210 --disable-tools`
  (a remote connection can never run code on the rig). Firewall rule `rig-unsloth-in`: :8210 from the
  mini only. llama-swap lane `unsloth` (group `big`, ttl 0) = lifecycle only via
  `C:\llm\llama\unsloth-shim.ps1`. Logs `C:\llm\unsloth\logs\studio.log`.
  Repo: `configs/host/rig-windows/unsloth/`, lane in `configs/host/rig-windows/llama/llama-swap.yaml`.
- **mini:** vhost `unsloth.{$DOMAIN}` in the Caddyfile + wake page `site/unsloth-wake/`.
- **Mac:** Desktop backend at `~/.unsloth/studio` (installed with `install.sh --no-torch`, 1.4 GB).
  Two connections: `rig-win chat models` (type `llama_cpp`) and `rig-win (RTX 3090 Ti)` (type
  `unsloth_studio`, the Full access key vault `unsloth_windows.api_key`, named `mac-desktop` on the rig).
- **Secrets:** vault `unsloth_windows.password` (admin) + `.api_key`. On the rig,
  `C:\llm\unsloth\secrets\env.ps1` (ACL'd) carries the password, used only on a fresh install.

### Gotchas

- **The Mac app cannot reach LAN IPs** (`192.168.10.12` refused instantly; macOS Local Network
  privacy for the app's backend) — the chat connection uses rig-win's **tailnet IP**. Not the tailnet
  *name*: llama.cpp/Basalt reject a non-IP Host header (DNS-rebinding guard) with a 403.
- **`UNSLOTH_STUDIO_PASSWORD` only sets the first password.** Once `auth\auth.db` exists, starting with
  it set makes Studio refuse to start; the serve script only sources it on a fresh install.
- `unsloth.exe` refuses to start from `C:\WINDOWS\system32` (a task's default folder): the serve
  script `Set-Location`s first.
- **Anything that calls unsloth.tabaska.us without `Accept: text/html` wakes Studio** (and evicts the
  chat model). Monitors must send that header (see check `rig-win-unsloth-vhost`).
- Don't wire Studio's own chat to llama-swap: a llama-swap chat request evicts the `unsloth` lane,
  i.e. Studio itself.
- Speech needs the voice loaded first (`POST /api/inference/load`, as the Audio page does):
  "Switch model by request" is off under Settings > API.
- **Models missing from the pickers (web and the Mac's rig-win list) = a stale "download
  cancelled" marker.** A Studio download cut off by a lane eviction leaves one under
  `studio\cache\hub-state\cancelled\`; even after hf.exe finishes the files, Studio treats the model
  as partial and hides it. `clear-stale-markers.py` (Studio's venv, dry run by default, `--apply`)
  clears a marker only when every file in Studio's manifest is on disk at full size; `fetch.ps1` runs
  it at the end. Hit 2027-01-01: six models hidden, only Qwen-Image showed on the Mac.
- **During a game stream or LoRA run the Mac's rig-win image list is empty**: Studio and llama-swap
  are stopped, so the Mac's `peer-models` call gets a 502. It fills again once the stream ends.

### Verification

`rig-win-unsloth-vhost` and `rig-win-unsloth-lane` (never wake it) + daily `rig-win-unsloth-e2e`
(`bin/unsloth-e2e.py`: wakes it through the API path, Z-Image Turbo 512px image, Kokoro speech,
unloads; `SKIP_GPU_BUSY` when an LLM holds the card). Env `UNSLOTH_WINDOWS_API_KEY` on the mini.

## CachyOS mode (lai-28, 2026-08-17; Linux boot only)

Unsloth Studio on the rig (lai-28, 2026-08-17): the browser/web-UI form of
"Unsloth Desktop" — chat with local models, fine-tune, and export, all
self-hosted. **http://192.168.10.12:8210** (LAN-only — the Caddy vhost and Homepage
tile were removed 2026-12-18). Login: user `unsloth`, password at vault
`ai_stack.unsloth_studio_password`.

### What it's wired to

```
laptop ── rig :8210 (LAN) ─────▶ unsloth-studio (rig :8210, docker)
                                   │ provider "llama-swap (rig lanes)"
                                   ├──▶ llama-swap :8080/v1  (chat, coder…, qwen3.8-27b)
                                   │ scan folders (read-only)
                                   ├──▶ /models/gguf    = /opt/llm/models
                                   ├──▶ /models/comfyui = /opt/comfyui/models
                                   │ MCP servers (same as OWUI chat)
                                   └──▶ fleet · comfyui(arbiter) · playwright · memos
```

- **Text models are NOT loaded by Studio.** The saved `llama_cpp` provider
  points at `http://llama-swap:8080/v1`; pick lanes under **External** in the
  model dropdown. Params stay server-side in `llama-swap-config.yaml` —
  **qwen3.8-27b runs ctx 98304 with the thinking sampler set (temp 1.0 /
  top-p 0.95 / top-k 20 / min-p 0) and `--reasoning-effort medium`**; its HF
  card's "262k native" does NOT fit the 24 GB card, ctx is deliberately
  conservative. Loading a big GGUF *inside* Studio duplicates VRAM llama-swap
  already budgets — don't, outside of experiments.
- **MCP tools in chat**: the four native-MCP servers OWUI also uses (fleet
  inspection, ComfyUI image gen via the gpu-arbiter, Playwright browsing,
  Memos journal w/ bearer PAT). The mcpo bridges (time/fetch/openzim/
  sequential-thinking) are OpenAPI, not MCP — they cannot be wired here.
- **Diffusion**: the scan folders surface the ComfyUI library. Z-Image
  (`z_image_turbo_bf16` + cyberrealistic/moody finetunes), FLUX-2-klein GGUFs
  and the Krea2/Qwen-Image fp8 all validate in Studio; **this image build
  (backend 2026.5.9) has no image-gen route**, so actual generation goes
  through ComfyUI — from Studio chat, use the ComfyUI MCP tools
  (`zimage_turbo`, `noobai_anime`). **LTX-2.3 stays ComfyUI-only** (see
  gotchas). Audio: our TTS/STT are services (Kokoro, faster-whisper), not
  model files — Studio can pull its own audio models into the persistent HF
  cache if ever needed.
- **API**: OpenAI-compatible `/v1/chat/completions` (+ Anthropic
  `/v1/messages`) with an `sk-unsloth-…` key (vault `ai_stack.unsloth_api_key`,
  named "verification"). Provider routing needs `provider_id` +
  `external_model` in the payload (x-unsloth extensions).

### Config & rebuild parity

Everything in-app is **DB-only** (`unsloth_studio_data` volume:
`/workspace/studio/studio.db` + `auth/auth.db`). Canonical source:
`local-ai-tooling scripts/seed-unsloth-studio.py` (provider, scan folders,
MCP servers, API key; idempotent — run with `UNSLOTH_STUDIO_PASSWORD` +
`MEMOS_MCP_TOKEN` from the vault). Compose service: `local-ai-tooling
docker/docker-compose.yml` (`unsloth-studio`, digest-pinned, CDI GPU, web UI
`:8210` only — Jupyter `:8888`/SSH stay unpublished).

**After a volume wipe**: first boot writes a diceware passphrase to
`/workspace/studio/auth/.bootstrap_password` (the `UNSLOTH_STUDIO_PASSWORD`
env is IGNORED by this build). Read it in-container, log in, POST
`/api/auth/change-password` to the vault password (the file self-deletes),
re-mint the API key into the vault, then run the seed.

### Verification

- **unsloth-studio-e2e** (`bin/unsloth-studio-e2e.py`, daily): the real
  consumer chain — API key → `/v1/chat/completions` → provider →
  llama-swap → `qwen3.8-27b` → marker reply — plus a config drift gate
  (1 llama_cpp provider, both scan folders, ≥4 MCP servers).

### Gotchas (hard-won)

- **GPU contention**: Studio-loaded models (its own llama-server or future
  diffusion) are NOT governed by the gpu-arbiter. The provider path avoids
  this for text; anything Studio loads itself takes turns manually — unload
  llama-swap first (`POST rig:9292/api/models/unload`) and prefer daytime
  (Immich ML may hold the card 01–07 EDT).
- **Do not `validate`/load `ltx2310eros_v14.safetensors`** — the 29 GB
  single-file checkpoint gets the backend SIGKILLed (OOM-class) mid-parse;
  supervisord respawns it in ~10 s but in-flight requests die. Studio's LTX
  support expects HF-format repos, not ComfyUI monoliths.
- **Provider type must be `llama_cpp`** — it's a *hidden* registry entry
  (absent from `GET /api/providers/registry`; the frontend surfaces it via
  CUSTOM_PROVIDER_PRESETS). Wiring the server as type `openai` "works" but
  its model allowlist (`^gpt-5.x/o3`) filters every lane out → empty picker.
- `/v1/chat/completions` streams SSE even with `stream: false` — parse
  accordingly.
- The image auto-downloaded a small `gemma-4-E2B-it-GGUF` starter model into
  the HF cache on first boot (~3 GB, persisted in `unsloth_work`) — harmless.
- Port `:8000` on the rig belongs to **mcpo**; Studio's container port 8000 is
  published as `:8210`.
