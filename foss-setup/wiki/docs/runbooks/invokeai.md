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
   for roughly 10–20 s per image. For uncensored Z-Image results, add the **Z-Image NSFW Unlocked
   LoRA (V1)** at weight 0.5–0.9. It has no trigger words.
5. **Edit:** pick **Qwen Image Edit 2511 (Q6_K)**, add your photo as a reference image, and
   describe the change ("make the sky a sunset"). Add **Qwen Image Edit Lightning (8-step)** for
   speed, plus **Qwen Edit NSFW (MCNL) LoRA** for uncensored edits. Add "keep everything else
   unchanged" to stop Qwen over-editing.
6. **Uncensored edit (rig-win-15):** pick **Klein 9B Miraclein 4.5 NSFW (FP8)**, add your photo as a
   reference image and describe the change. It is a FLUX.2 Klein 9B finetune that both makes and edits
   images without the base model's filtering (12 steps, CFG 1). The other Klein option is
   **FLUX.2 Klein 9B (int8)** (the official weights, which also edit). **Klein NSFW Unlocked LoRA (V2)**
   (trigger words *nude*, *naked*) works on either.
7. **Krea 2:** pick **Krea-2 Turbo (int8)** (8 steps, CFG 1) and add **Krea 2 NSFW Unlocked LoRA (V4)**
   at 0.6–1.0 for uncensored results. It makes images from a prompt; it does not edit.
8. **Expand Prompt / Image to Prompt:** in the prompt box, **Expand Prompt** rewrites a short idea into
   a full prompt with **Qwen3.5 4B Uncensored (prompt writer)**, a text model that runs inside InvokeAI
   and can also read an image. **Image to Prompt** describes an image as a prompt with **LLaVA Onevision
   Qwen2 7B**. Both run on the rig; nothing leaves it. Each takes 5–20 s. In Expand Prompt, pick the
   **Uncensored image prompt** system prompt once (the browser remembers it): the built-in *Default* makes
   the 4B model write a markdown story with a title. The model-specific presets (Krea 2, Z-Image, FLUX.2,
   Qwen-Image Edit) also work.
9. **Upscale:** **4xNomos8kSC** (sharpest on photos) and **RealESRGAN_x4plus** are installed. In the
   desktop **Upscale** tab, *Model only* runs just the upscaler (1024² → 4096² in about 2 min); *Refine*
   adds a detail pass (about 3 min).

Every image model comes with its text encoder and VAE pre-selected (Components section), set as model
defaults by `register-models.py` (`PARTS`). Without them the desktop shows **"Invoke · 2 issues"** and
will not run. A choice you save in the UI is kept. Switching models does not change steps or CFG (under
**Render**): Miraclein suggests 12 steps / CFG 1.1 and Krea-2 8 steps, though 4 steps already looks good on both.

It is unavailable when the rig is in CachyOS mode or while a game is streaming to the Deck.

## On your phone

1. Open **invoke.tabaska.us/mobile/** (Homepage → AI → InvokeAI Mobile). The desktop app at
   invoke.tabaska.us is unchanged.
2. To make it an app: in Safari tap **Share → Add to Home Screen**. It opens full screen as **Invoke**.
3. If InvokeAI is asleep you see the same **"Starting InvokeAI…"** page. When it is ready, the
   phone app opens by itself.
4. Sign in with your InvokeAI email and password. The phone remembers the sign-in.
5. **Edit a photo:** pick **Klein 9B Miraclein 4.5 NSFW** (uncensored, about 40 s) or **Qwen Image
   Edit 2511** (about 1 minute), tap the camera box, choose a photo, keep **Edit photo** selected, and
   type the change ("make the scarf blue"). With a Klein model in Edit mode an **Outfit reference**
   slot appears: add a photo of an outfit and the person in your photo is shown wearing it.
6. **Make an image without a photo:** pick **Z-Image Turbo** (about 15 s), **Klein 9B Miraclein**
   (about 25 s), **Krea-2 Turbo** (about 25 s) or **Qwen Image 2512** (slower, better text and detail).
   Leave the photo box empty and pick a shape. If a photo is already there, tap **✕ No photo**.
7. **Restyle:** with a photo and **Restyle** (or Z-Image / Qwen Image 2512), the whole photo is
   redrawn. **Advanced → Strength** sets how far it moves from the original.

The Lightning LoRA switches on by itself the first time you pick each Qwen model (8 steps, CFG 1).
Turning it off sets 30 steps at CFG 4, which is about 3 minutes per image. Images land in the 🕘
history and in the desktop app's gallery. **Keep face & hair** (on by default) adds a likeness clause
to the prompt when there is a photo. Turn it off for scenes without a person.

**✨ Improve prompt** (under the prompt) turns a rough idea into a full prompt and suggests LoRAs. It
runs on the text model inside InvokeAI (Qwen3.5 4B Uncensored), sees your photo, and needs no key.
**🛠 Fix it** on a result does the same for "what went wrong". Both wait while an image is being made,
because they share the GPU. **⬆︎ 2×** upscales with 4xNomos8kSC (⚙ Settings → Upscaler to change).
The NSFW LoRAs say "NSFW only" in their descriptions, so Improve leaves them off for other ideas.

If a message says **"InvokeAI is asleep"**, a chat model took the GPU back. Reload the page to wake it.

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
| Phone UI (rig-win-13) | [mbriney/InvokeAI-Mobile](https://github.com/mbriney/InvokeAI-Mobile) pinned `0aac561` + `qwen-zimage.patch`, built by `/opt/stacks/caddy/invoke-mobile/build.sh` into `/opt/stacks/caddy/site/invoke-mobile/` (gitignored), served at `/mobile/` by the same vhost |

**Phone UI notes.** It is served from the same origin as the API, so `invokeai.yaml` needs no CORS
entry. The page itself (`/mobile/`, `/mobile/index.html`) sits behind a Caddy `forward_auth` probe of
`:9090/api/v1/app/version`. If InvokeAI is down, the probe 502s, the wake page is served, and it
reloads back into the app. Upstream only knows SD/SDXL/FLUX and needs a photo for every image. The
patch adds Qwen Image (Edit) and Z-Image graphs that copy Invoke 7's own `buildQwenImageGraph`
(the photo goes to the VL encoder plus ~1 MP `reference_latents`). It also adds text-to-image with
no photo, and splits Edit and Generate LoRAs by name, because these LoRA records have no variant.
rig-win-15 added a Krea-2 graph, text-to-image for Klein, the Klein Qwen3 encoder picked by the model's
variant (Klein 9B needs the 8B encoder, Klein 4B the 4B one), and moved ✨ Improve / 🛠 Fix it from xAI
Grok to InvokeAI's own `POST /api/v1/utilities/expand-prompt` (one image at most; an xAI key in
Settings is only a fallback when no text LLM is installed).
Upstream has **no license**: only `build.sh` and the patch are in git, never the built files.
**Upgrade:** bump `PIN` in `build.sh` and run it on the mini. If `git apply` fails, re-apply
the edits on the new upstream and regenerate the patch with `git diff -U2`.

**Why the UI does not go through llama-swap:** with llama-swap v280, an open websocket through
`/upstream/<lane>` keeps that lane loaded forever and **blocks every other lane** in the group
until the tab closes. One forgotten InvokeAI tab would stall Hermes and every bot. So llama-swap
only starts and stops InvokeAI.

**Civitai LoRAs** (rig-win-14) need the Civitai API token (vault `civitai.api_key`), which stays on
the Mac. To add one, put its version id, file id, name and SHA256 (from
`https://civitai.com/api/v1/models/<id>`) in `fetch-civitai-loras.sh`, add a display name to `NAMES`
in `register-models.py`, then run the script from `foss-setup/`. It downloads, checks the hash on the
Mac and on the rig, copies to `models-src\civitai__<version>` with the `.ok` marker, and registers it.
A Civitai LoRA only loads on its own base model. A Krea 2 or FLUX file will not run on Qwen or Z-Image.
Whole checkpoints work the same way (Miraclein, rig-win-15). Some Civitai files are shop-only and the API
download returns 401 (Big Love K-Edit1): those cannot be fetched this way.

**Folder models** (rig-win-15): a transformers or diffusers folder (the text LLM, LLaVA, the FLUX.2 VAE) is
fetched file by file with `keep = $true` in `fetch-models.ps1` and listed in `FOLDERS` in
`register-models.py`, which registers the folder once every file in it has its `.ok`. `SETTINGS` there
sets default steps, trigger words and descriptions the first time a model is registered.

Repo files: `configs/host/rig-windows/invokeai/` (install, task, serve, fetch-models,
fetch-civitai-loras, register-models, `invokeai.yaml`), `configs/host/rig-windows/llama/invoke-shim.ps1` +
`llama-swap.yaml`, `configs/docker-stack/stacks/caddy/site/invoke-wake/`.

## Checks

- `rig-win-invokeai-vhost`: the site answers with the wake page or the app. Never wakes it.
- `rig-win-invokeai-lane`: llama-swap defines the `invokeai` lane.
- `rig-win-invokeai-e2e` (daily): wakes InvokeAI through Caddy, signs in, makes a 512² Z-Image
  image of a red apple, edits it with Klein 9B Miraclein ("make the apple bright green", the phone's
  Edit graph), then asks the text LLM what colour the edited apple is and needs "green". One answer
  proves the edit model, the text model and its vision. Random seed each run (a fixed seed hits
  InvokeAI's result cache). Then unloads the lane. **Skips** (`SKIP_GPU_BUSY`) when an LLM lane
  holds the card, so it never interrupts a bot. It also fails (`desktop parts unset`) when a main model
  has no default encoder + VAE, which would block the desktop UI.

- `rig-win-invoke-mobile`: `/mobile/` serves the patched phone app (never wakes it). While
  InvokeAI is already up, it also checks that every node type and field the patch sends still
  exists in InvokeAI's schema, plus the expand-prompt route. That catches an InvokeAI upgrade that would
  silently break the phone.

All four are gated `rig_mode: windows`. The lane and e2e checks also pause while a game is
streaming.

## Troubleshooting

- **Wake page says the rig answered 404:** the `invokeai` lane is missing from
  `C:\llm\llama\llama-swap.yaml`. llama-swap reloads its config on save.
- **Wake page spins past 5 min:** check `C:\llm\invokeai\logs\invokeai.log` and
  `C:\llm\llama\logs\llama-swap.log`. A failed start usually means low RAM: Strata/q4u
  should have been evicted, so check `/running` on :9292.
- **`invokeai.log` ends with `[Errno 10048] error while attempting to bind on ... 9090`:** an older
  InvokeAI was still running but not answering, so the new one could not take the port. Since
  2027-01-01 `invoke-shim.ps1 load` ends any InvokeAI process that does not answer within 10 s
  before it starts a fresh one.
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
- **Phone app shows no models, or "not the patched build":** re-run
  `/opt/stacks/caddy/invoke-mobile/build.sh` on the mini. On an iPhone, delete and re-add the
  Home Screen icon if it keeps showing an old version.
- **`rig-win-invoke-mobile` reports schema drift after an InvokeAI upgrade:** the listed node or
  field was renamed. Update `qwenGraph`/`zImageGraph` in the patch to Invoke's new
  `buildQwenImageGraph.ts` / `buildZImageGraph.ts` (`frontend/webv1/.../graph/generation/`) and rebuild.
- **Card not handed back:** `POST http://192.168.10.12:9292/api/models/unload/invokeai`, or
  `Stop-ScheduledTask \rig\rig-invokeai` and kill python processes under `C:\llm\invokeai`.
- **Upgrade:** back up `root\databases` first. InvokeAI's database migrations are one-way.
  Bump `$invoke` in `install-invokeai.ps1` and re-run it.

## LoRA training

InvokeAI does not train LoRAs. The plan is **ai-toolkit** (ostris), with its own GPU hold outside
the evictable lane. That is a later task, and its LoRAs load in InvokeAI.
