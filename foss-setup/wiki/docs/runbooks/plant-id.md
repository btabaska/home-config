# Plant / species identification (BioCLIP 2 + OWUI)

Fully-local organism identification (lai-22, 2026-08-16): snap a photo, attach it
to an Open WebUI chat, ask "what plant is this?" — no cloud API involved.

## How to use it (household)

**One-tap flow — 🌿 Plant Scout (added 2026-08-17):**

1. Open Open WebUI at **http://192.168.10.12:3000** on your phone (LAN-only
   since the ai.tabaska.us vhost was removed 2026-12-18).
2. New chat → pick **🌿 Plant Scout** from the model dropdown (tap the star in
   the dropdown to make it your default, then this step disappears).
3. Tap the `+`/camera button, take the picture, hit **send — no text needed**.
4. You get the full report: 🌿 species ID (BioCLIP) → 🚨 invasive/native
   status for Rochester NY (zone 6) → 🪴 care → 🔬 a botany lesson → ⚠️
   toxicity/lookalike safety. Follow-up questions in the same chat go deeper.

Plant Scout is a workspace model preset riding the `chat-vision` lane (the
2026-08-17 split: gemma + mmproj at ctx 49152 lives on its own LiteLLM group
while plain `chat` reverted to text-only ctx 65536 — vision is Plant Scout's
lane by operator decision) with `identify_plant` pre-attached via
`meta.toolIds` (the frontend merges those into every request) and a
Rochester-aware system prompt. Canonical source:
`local-ai-tooling scripts/seed-owui-plant-scout.py`.

**Manual flow** (any model): attach a photo and ask *"What plant is this? Use
the identify_plant tool."* **chat-vision** has native vision (sees the photo
directly); **chat** is text-only since the split (the photo goes to the tool,
not the model); **cydonia / dolphin-venice / goetia** also have native vision.
The coder lanes left OWUI 2026-08-17 (open-webui LiteLLM key scoped —
opencode-only now); **coder-swarm** remains the pinned tool-caller for the
e2e check. For species-level ID trust BioCLIP over the LLM's eyeballing.
4. The model calls the **identify_plant** tool, which finds the newest image in
   the chat and returns the top-k ranked taxa; the model narrates the best match
   with its common name and confidence.
5. Optional: ask for a coarser rank ("identify at genus level") — the tool
   accepts `species | genus | family | order | class | phylum | kingdom`.

Works for any organism (animals, fungi, insects), not just plants — the model
behind it covers ~925k taxa.

## Architecture

```
phone/browser → OWUI (rig :3000) → identify_plant workspace tool
                    │ (in-process: __messages__/__files__ → Files/Storage)
                    └─HTTP──▶ bioclip-api (rig :8199, docker) → BioCLIP 2
```

- **bioclip-api** — `local-ai-tooling docker/bioclip-api/` (FastAPI +
  pybioclip 2.1.6, BioCLIP 2 / TreeOfLife-200M). Lazy-loads the model on first
  `/identify`; weights (~2 GB) cache in the `bioclip_data` volume (offline
  afterwards). `GET /health`, `POST /identify?k=5&rank=species` (multipart
  `file`).
- **CPU inference BY DESIGN** (`BIOCLIP_DEVICE=cpu`): the 3090 Ti is fully
  budgeted for llama-swap — the big LLM lanes are measured <1 GiB-headroom edge
  fits, so a resident 2 GB CUDA context would break them. ViT-L/14 on CPU is
  ~0.6 s warm, ~20-30 s on first load. GPU mode = rebuild the image without the
  CPU torch index + set `BIOCLIP_DEVICE=cuda` + a `gpus:` reservation.
- **identify_plant tool** — DB-only (OWUI workspace tool). Canonical source:
  `local-ai-tooling owui-tools/identify_plant.py`, re-seeded idempotently by
  `scripts/seed-owui-identify-plant.sh` (same rebuild-parity contract as
  `seed-owui-tool-servers.sh`; key = vault `ai_stack.openwebui_rag_sync_api_key`).
  It resolves the newest chat-attached image (data-URI paste or uploaded file
  record, via the in-process Files/Storage API — verified against the 0.11.0
  backend) and POSTs it to `http://bioclip-api:8199`.

## Verification

Three-stage, `checks.d/local-ai.yaml`, all `tier: daily`:

- **bioclip-identify-consumer** — golden Wikimedia dandelion
  (`assets/plant-id-dandelion.jpg`) straight at rig `:8199`; top-1 **genus**
  must be `Taraxacum`. Genus on purpose: Taraxacum microspecies are genuinely
  ambiguous (top-3 all agree on genus), species-level would flap.
- **owui-plant-id-e2e** (`bin/owui-plant-id-e2e.py`) — the raw-API call path:
  upload via the OWUI files API → chat completion with
  `tool_ids=["identify_plant"]` → reply must name Taraxacum.
- **owui-plant-id-ui-path** (`bin/owui-plant-id-ui-path.py`) — the UI-native
  attach shape the e2e check cannot see (added 2026-08-17 after it bit the
  household, see gotcha below): pulls the **live** tool source from the OWUI
  DB and runs it in the open-webui container with a post-payload UI message
  (image only as an `image_url` content part, `files` stripped) → returned
  taxa must name Taraxacum.

## Gotchas (hard-won)

- **API tool execution needs `stream: true` + `params.function_calling:
  "legacy"`.** On 0.11.0, native function calling only *executes* tools inside
  UI sessions (`session_id` present) — a raw `/api/chat/completions` caller gets
  the unexecuted `tool_calls` deltas back. Legacy mode runs
  `chat_completion_tools_handler` server-side pre-completion. UI chats are
  unaffected (native mode works there).
- **The gemma lane VRAM story (2026-08-16 two rounds, split 2026-08-17).**
  Round 1: gemma at ctx 73728 stopped fitting once desktop residents grew
  (ComfyUI's CUDA context + Apollo NVENC + Steam/kwin ≈ 0.8 G) — `upstream
  command exited prematurely` — fixed by trimming to 65536. Round 2 (same day):
  native **vision** added — the unsloth mmproj-F16 (1.2 G, sha256-verified in
  models.manifest) needed another trim to **49152** (57344+mmproj OOMed at the
  1.14 G clip buffer; board ≈ 24.0 G, ~0.5 G headroom — same margin class as
  the Mistral trio). Round 3 (2026-08-17): the 49k window proved tight for
  tool-heavy chats (ZIM lookups), so the lane **split**: `chat` = text-only ctx
  65536, `chat-vision` = mmproj + ctx 49152 (llama-swap
  `gemma4-31b-qat`/`-vision`, same weights — switching lanes swaps the model,
  ~30-60 s). Rule of thumb: only 10/60 gemma layers are global attention, so
  each 8 k of ctx frees ~340 M KV + buffer growth. If a load-fail recurs, ctx
  is the knob.
- **Vision capability flags must be TRUTHFUL** — the OWUI frontend embeds
  attached images as `image_url` parts only when the model record says
  `vision=true`; a lying flag is exactly the household's
  `image input is not supported ... mmproj` 500, and a missing flag hides real
  vision. Flags are DB-only; canonical source =
  `local-ai-tooling scripts/seed-owui-model-capabilities.sh`
  (vision=true: chat-vision, cydonia, dolphin-venice, goetia; everything else —
  including chat and rig-thinker since the 2026-08-17 split — false). NOTE the
  0.11 models/tools APIs both want `access_grants` (list), not the old
  `access_control`.
- Guarded by **owui-chat-vision** (`bin/owui-chat-vision.py`, daily): sends the
  golden image as an image_url part through OWUI to `chat-vision` and requires
  a plant-ish description back.
- **Tool returns "No attached image found"** → the user asked before attaching,
  or the attachment isn't an image. Attach the photo and re-ask in the same
  chat.
- **"No attached image found" on EVERY UI chat while owui-plant-id-e2e stays
  green** (bit the household 2026-08-17, tool 0.1.0 → 0.1.1): the 0.11.0
  backend reloads saved-chat messages from the chat DB, injects attached
  images into content as `image_url` **parts**, then strips
  `message["files"]` (`middleware.py` `message.pop("files", None)`) — all
  before tools receive `__messages__`, for both legacy and native execution.
  So in UI chats the image is findable **only** as an `image_url` content
  part; `__messages__[*]["files"]`/`__files__` shapes exist only for raw API
  callers (whose messages pass through untouched — which is exactly why the
  e2e check kept passing). The tool must scan both shapes; guarded by
  **owui-plant-id-ui-path**.
- **First identify after a volume wipe is slow** — it re-downloads ~2 GB of
  weights from Hugging Face; needs outbound internet once.
