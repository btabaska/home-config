# InvokeAI (image generation + editing)

InvokeAI 7 on the rig in **Windows mode** (`rig-win-11`, 2026-12-18), at
**https://invoke.tabaska.us**. Make images from a prompt, or edit one by describing the change.
Plan and measurements: `foss-setup/docs/invokeai-plan.md`.

## Using it

1. Open **invoke.tabaska.us** (Homepage → AI → InvokeAI).
2. If it is asleep you see **"Starting InvokeAI…"**. It wakes on its own in under a minute.
   While it runs, the chat models on the rig are paused. They come back the next time
   something asks for them, and that request ends InvokeAI (an image already being made gets up to 3 min to finish).
3. Sign in. Admin = vault `invokeai.admin_email` / `invokeai.admin_password`. Add more users under
   the admin menu.
4. **Generate:** pick **Qwen Image 2512 (Q6_K)** (best quality) or **Z-Image Turbo NSFW v2**
   (fast, uncensored). Add the **Qwen Image Lightning (8-step)** LoRA, then set steps 8 and CFG 1
   for roughly 10–20 s per image.
5. **Edit:** pick **Qwen Image Edit 2511 (Q6_K)**, add your photo as a reference image, and
   describe the change ("make the sky a sunset"). Add **Qwen Image Edit Lightning (8-step)** for
   speed, plus **Qwen Edit NSFW (MCNL) LoRA** for uncensored edits. Add "keep everything else
   unchanged" to stop Qwen over-editing.

It is unavailable when the rig is in CachyOS mode or while a game is streaming to the Deck.

## How it is wired

| Piece | Where |
|---|---|
| App | `C:\llm\invokeai\.venv` (uv 0.13.11, Python 3.12, `invokeai[cuda]==7.0.0`, torch 2.13.0+cu130) |
| Data | `C:\llm\invokeai\root` (`invokeai.yaml`, databases, outputs) |
| Model files | `C:\llm\invokeai\models-src` (registered in place) |
| Process | task `\rig\rig-invokeai` (no trigger) → `invokeai-serve.ps1` → `:9090` |
| GPU hand-off | llama-swap lane `invokeai` (group `big`), `C:\llm\llama\invoke-shim.ps1`, `ttl: 0` |
| Edge | mini Caddy `invoke.{$DOMAIN}` → `192.168.10.12:9090`; firewall rule `rig-invokeai-in` admits only the mini |
| Wake page | `/opt/stacks/caddy/site/invoke-wake/` (served on 502/503/504), `/__wake` → llama-swap `/upstream/invokeai/…` |
| Gaming mode | `gaming-mode.ps1 enter` stops the task and its processes |

**Why the UI does not go through llama-swap:** with llama-swap v280, an open websocket through
`/upstream/<lane>` keeps that lane loaded forever and **blocks every other lane** in the group
until the tab closes. One forgotten InvokeAI tab would stall Hermes and every bot. So llama-swap
only starts and stops InvokeAI.

Repo files: `configs/host/rig-windows/invokeai/` (install, task, serve, fetch-models,
register-models, `invokeai.yaml`), `configs/host/rig-windows/llama/invoke-shim.ps1` +
`llama-swap.yaml`, `configs/docker-stack/stacks/caddy/site/invoke-wake/`.

## Checks

- `rig-win-invokeai-vhost`: the site answers with the wake page or the app. Never wakes it.
- `rig-win-invokeai-lane`: llama-swap defines the `invokeai` lane.
- `rig-win-invokeai-e2e` (daily): wakes InvokeAI through Caddy, signs in, makes a 512² Z-Image
  image, fetches the PNG, then unloads the lane. **Skips** (`SKIP_GPU_BUSY`) when an LLM lane
  holds the card, so it never interrupts a bot.

All three are gated `rig_mode: windows`. The lane and e2e checks also pause while a game is
streaming.

## Troubleshooting

- **Wake page says the rig answered 404:** the `invokeai` lane is missing from
  `C:\llm\llama\llama-swap.yaml`. llama-swap reloads its config on save.
- **Wake page spins past 5 min:** check `C:\llm\invokeai\logs\invokeai.log` and
  `C:\llm\llama\logs\llama-swap.log`. A failed start usually means low RAM: Strata/q4u
  should have been evicted, so check `/running` on :9292.
- **Images are very slow:** VRAM is spilling into system RAM. The NVIDIA driver profile
  **"InvokeAI (rig-win-11)"** sets *CUDA – Sysmem Fallback Policy* = **Prefer no sysmem fallback**
  (setting `0x10ECECC9` = 1) for the venv launcher and both CPython paths.
  - It is applied headless by `apply-nvidia-profile.ps1`, which runs NVIDIA Profile Inspector
    v3.0.2.1 (`-silentImport`, read back with `-exportCustomized`).
  - Re-run that script after a *clean* driver install, which wipes custom profiles.
  - It applies when a process starts, so restart InvokeAI after re-applying.
  - Undo: delete that profile in Profile Inspector.
  - A pre-change backup of every custom profile is in
    `C:\llm\tools\nvidiaProfileInspector\3.0.2.1\CustomProfiles_2026-12-18_13-39-12.nip`.
- **Card not handed back:** `POST http://192.168.10.12:9292/api/models/unload/invokeai`, or
  `Stop-ScheduledTask \rig\rig-invokeai` and kill python processes under `C:\llm\invokeai`.
- **Upgrade:** back up `root\databases` first. InvokeAI's database migrations are one-way.
  Bump `$invoke` in `install-invokeai.ps1` and re-run it.

## LoRA training

InvokeAI does not train LoRAs. The plan is **ai-toolkit** (ostris), with its own GPU hold outside
the evictable lane. That is a later task, and its LoRAs load in InvokeAI.
