# LoRA training (ai-toolkit)

**ai-toolkit** (ostris) on the rig in **Windows mode** (`rig-win-12`, 2026-12-18), at
**https://lora.tabaska.us**. Train your own LoRA (a subject, a style, a character), then use it in
[InvokeAI](invokeai.md). New LoRAs show up there on their own.

## Train a LoRA

1. Open **lora.tabaska.us** (Homepage → AI → LoRA Trainer). The password is in vault
   `ai_toolkit.ui_password`.
2. **Datasets → New dataset.** Upload 15–40 images of your subject or style.
   - Give each image a caption: a `.txt` file with the same name, or type it in the UI.
   - **Caption with a made-up trigger word plus the scene only**, e.g. `photo of tbskowl, on a
     wooden desk by a window`. **Do not describe the subject itself** ("a teal ceramic owl…").
     Training then credits those words for the look, and the trigger learns almost nothing.
     Measured 2026-12-18: with descriptive captions, step 1000 was still the base model's brown
     owl. With trigger + scene captions, step 1000 was already the teal ceramic owl.
   - Describe only what should stay changeable (background, lighting, pose).
3. **New Job → Model: "Z-Image Turbo (w/ Training Adapter)".** Its preset fills in fp8
   quantization, low-VRAM mode and ostris's training adapter.
   - Pick your dataset and set your trigger word.
   - **Steps:** 1500–3000 for a subject, fewer for a test.
   - **Resolution:** 512 (fast) or 768/1024 (better).
4. **Start** the job, then **start the queue**.

**While it trains, the rig is in training mode.** Every AI model on the rig is off: the chat bots,
Hermes and InvokeAI can't reach a model until the job ends, the same as during a game stream.

**When it finishes,** everything comes back on its own. The finished LoRA is at
`C:\llm\ai-toolkit\output\<job>\<job>.safetensors`.

**Measured on the 3090 Ti** (2026-12-18 acceptance run: Z-Image Turbo preset, 512 px, rank 16):

- **Model load:** about 1 min once cached, about 2 min cold.
- **Speed:** 1.4 s per step.
- **Total for 300 steps:** 7.6 min of training mode.

**3000 steps, end to end (2026-12-18):** 10 images, trigger + scene captions, rank 32, 512 px, 1.4 s/step,
about 73 min of training mode. In InvokeAI at weight 1.0, the same prompt and seed went from a realistic
brown owl (no LoRA) to the trained teal ceramic owl (with the LoRA).

**300 steps is a smoke test, not a LoRA.** The test LoRA was clearly applied (at weight 4 it reshaped the
image) but had not learned the subject yet.

- **Subject:** plan on 1500–3000 steps, about 35–70 min with the AI lanes off.
- **Captions:** use a trigger word in every caption.
- **Memory:** leave *Cache Text Embeddings* **off**. With it on, the Qwen3 text encoder runs next to the
  quantized model and runs out of the 24 GB card.

Qwen-Image training is possible but tight on 24 GB (3-bit quantization plus an accuracy-recovery
adapter). Qwen **Edit** LoRAs need about 32 GB, so they don't fit. The Z-Image base
(`Tongyi-MAI/Z-Image-Turbo`, 33 GB) and the adapter are pre-downloaded.

**Deleting a job in ai-toolkit deletes its output folder, including the LoRA.** Copy the
`.safetensors` somewhere first if you want to keep it. InvokeAI drops the dead entry at its next start.

## Use it in InvokeAI

Open InvokeAI. Every time it starts, it registers each finished LoRA in
`C:\llm\ai-toolkit\output\` as **"<job> (my LoRA)"**. Step checkpoints (`…_000000500`) are
skipped. In Generate, pick **Z-Image Turbo NSFW v2**, add your LoRA, and use your trigger
word in the prompt. InvokeAI identifies ai-toolkit's LoRAs as `z-image` / `lycoris` and applies
them (verified). Start at weight 1.0 and raise it if the effect is weak.

To use a LoRA from elsewhere (Civitai, Hugging Face), use InvokeAI's Model Manager → add by URL
or file path.

## How it is wired

| Piece | Where |
|---|---|
| Code | `C:\llm\ai-toolkit` (git clone pinned at `e811eda`, 2026-12-01) |
| Python | `.venv`: uv 0.13.11, CPython 3.12, torch 2.13.0+cu130, `requirements.txt` |
| UI | Node v26.14.0 (`C:\llm\ai-toolkit-rig\tools`); `npm ci` from the lockfile, built once |
| Rig glue | `C:\llm\ai-toolkit-rig` (outside the clone, so updates never touch it) |
| UI process | task `\rig\rig-ai-toolkit` (boot) → `aitk-serve.ps1` → `:8675`; firewall `rig-ai-toolkit-in` admits only the mini |
| Base models | `C:\llm\ai-toolkit-rig\hf-cache` (`HF_HOME`), from `fetch-base-models.ps1` |
| Edge | mini Caddy `lora.{$DOMAIN}` → `192.168.10.12:8675` |
| Auth | `AI_TOOLKIT_AUTH` from `C:\llm\ai-toolkit-rig\secrets\auth.txt` (vault `ai_toolkit.ui_password`) |

**Training mode.** The UI launches every job as `.venv\Scripts\pythonw.exe run.py <config>`.
`sitecustomize.py`, installed in that venv, runs at interpreter start, *before* `run.py`. For
`run.py`, and nothing else, it calls `training-mode.ps1 enter`, which:

- unloads every llama-swap lane (an InvokeAI image already in progress gets up to 180 s to
  finish);
- stops llama-swap and InvokeAI;
- pauses the retro-cable worker;
- waits until VRAM is actually free.

If the card can't be freed in 5 minutes, the job aborts with a clear message and the lanes come
back. When the job exits, `leave` restores everything. Task `\rig\rig-training-reconcile` runs
every 2 minutes as a watchdog: training mode on with no `run.py` alive (crash, kill, reboot)
→ restore.

Gaming mode and training mode leave llama-swap to each other: neither restarts it while the
other is active. **Don't start a game stream during a training run**, because both want the card.

## Checks

- `rig-win-aitk-vhost`: the UI answers and its API refuses unauthenticated calls.
- `rig-win-aitk-api`: signed in through Caddy, the jobs API answers.
- `rig-win-training-mode-consistent` (**crit**): if llama-swap is down, an ai-toolkit job must be
  running. Otherwise training mode is stuck and the bots are silently offline.

## Acceptance test

`configs/host/rig-windows/ai-toolkit/acceptance-test.py <out-dir>` runs from the Mac:

1. InvokeAI makes a 10-image dataset.
2. A 300-step Z-Image LoRA is trained through the UI's own API.
3. The script asserts that training mode engaged and released.
4. It asserts that InvokeAI auto-registered the LoRA.
5. It saves before and after images with the same seed.

The AI lanes are off for about 15 minutes.

## Troubleshooting

- **Bots are offline and nothing is training:** check `C:\llm\ai-toolkit-rig\logs\training-mode.log`
  and run `training-mode.ps1 reconcile` by hand. Deleting
  `C:\llm\ai-toolkit-rig\state\training.json` and starting `\rig\rig-llama-swap` also works.
- **A job aborts at once with "the GPU could not be freed":** something outside llama-swap holds
  VRAM (a game, or a manually started app). `nvidia-smi` shows what.
- **Disable the gate** (expert/debug only): set `AITK_TRAINING_MODE_GATE=off` in the UI task's
  environment. Training will then collide with the LLM lanes.
- **Update ai-toolkit:** bump `$commit` in `install-ai-toolkit.ps1` and re-run it. Re-check the
  README's torch pins first. The `sitecustomize` gate is re-copied automatically.
