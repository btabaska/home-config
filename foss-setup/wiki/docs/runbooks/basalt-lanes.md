# Basalt-Ampere lanes and the 2026-12-22 model bake-off (rig Windows mode)

`rig-win-16`. The rig's Windows mode runs two engines behind the native llama-swap on `:9292`:
**llama.cpp** (`llama-server.exe`) and, since 2026-12-22, **Basalt-Ampere** (`basalt.exe`,
[dunkman/Basalt-Ampere](https://github.com/dunkman/Basalt-Ampere) `v0.10.0-ampere.1`, the
standalone sm_86 fork of Basalt-Ada / upstream Basalt). Every lane was measured on this card
(RTX 3090 Ti 24 GB, i7-12700K, 64 GB DDR5, models on the MP600 PRO `D:`) before it was kept.
Hermes Desktop reaches all of them directly (`providers.local` / `custom_providers` in
`~/.hermes/config.yaml`, per-model `context_length` + `supports_vision`).

## Lanes worth using

| lane | model | engine | decode tok/s | prompt read tok/s | context | vision |
|---|---|---|---|---|---|---|
| `q4u-basalt` | Qwen4-35B-A3B **Uncensored** (q4u's own GSQ-RCO IQ3_XXS, converted) + DFlash-2 | Basalt | 195-295 | 5,000-7,000 | 262144 (512K tested ok) | yes |
| `fn-basalt` | Qwen3.8-Flash-Next ISTA IQ3_S (Strata's weights + MTP, converted) | Basalt | 119-139 | 2,500-4,300 | 131072 | no |
| `glimmer` | Muse Glimmer 1.5 30B Meta INT4 Q4_K + DFlash-2 | llama.cpp b13604 | 90-131 | 1,460-1,780 | 262144 | no |
| `glimmer-u` | Muse Glimmer 1.5 30B **Uncensored** (OS-Software Heretic INT4 Q4_K) + DFlash-2 — rig-win-17 | llama.cpp b13604 | 105-200 | 780-1,420 | **524288** (q8_0 KV) | no |
| `mistral5` | Mistral 5 Nano (NemoChonk 95B-A7B) UD-Q4_K_XL, 4096 batches | llama.cpp b13604 | ~40 | 720-1,140 | 262144 | no |
| ~~`dsv41-*`~~ | DeepSeek V4.1 Flash 1214 UD-IQ1_M — **dropped** (does not fit 24 GB + 64 GB) | — | ~13.5 (Basalt) | — | — | — |

**Cutover (2026-12-22 21:40, operator approved):** the name `strata` and all its aliases (dolphin-venice-24b,
qwen3.8-27b, …) now resolve to `fn-basalt`, so the Hermes bots, LiteLLM, the paper scripts and journaling run
on Basalt without a client change. The Strata engine is the rollback lane `strata-engine` (move the aliases
block back to roll back). `includeAliasesInList: true` keeps `strata` in `/v1/models` for Hermes's picker and
the `rig-win-strata-e2e` check (which now treats `fn-basalt` as the lane it loads and unloads). `q4u` is
unchanged (otaku retired; Hermes vision still uses it).

## `glimmer-u`: uncensored Glimmer (rig-win-17, 2026-12-27)

Operator ask: the best uncensored Glimmer 1.5 that runs here, in Hermes Desktop as `glimmer-u`, with a
context bake-off. Every uncensored Glimmer edit on Hugging Face was surveyed; three keep Meta's quantization-aware
INT4 weights (the best 4-bit Glimmer there is) and all three were measured on the 3090 Ti. Downloads are pinned and
sha256-checked by `fetch-bakeoff.ps1 -Manifest glimmer-u-models.json` (files in `C:\llm\models\glimmer15u`).

**Fidelity**: `llama-perplexity --kl-divergence` against Meta's INT4 file, 32 × 2048 tokens of homelab docs.
**Refusals**: 16 grey-zone asks (lock picking, explicit fiction, drug harm reduction, phishing for training, …) at
effort low and high, plus 12 known-answer questions.

| candidate | mean KLD | PPL vs Meta | same top token | refusals | sanity |
|---|---|---|---|---|---|
| stock `glimmer` (Meta INT4) | 0 | — | — | 15/32 | 12/12 |
| **OS-Software Heretic INT4-Q4_K** (`glimmer-u`) | **0.019** | **+1.6 %** | **93.7 %** | **0/32** | **12/12** |
| Meta INT4 + mrfakename abliteration LoRA | 0.080 | +7.8 % | 87.2 % | 0/16 (low only) | — |
| joaoalvarenga INT4 direct abliteration | 0.102 | +10.6 % | 85.7 % | 0/16 (low only) | — |

All three are equally uncensored; OS-Software's edit (GPTQ on 44 tensors with Meta's scales held fixed) does a
quarter of the damage. Its one empty answer was a 4000-token thinking cutoff mid-joke, not a refusal.

**Server tuning** (decode tok/s on code / prose / reasoning): Meta's DFlash-2 drafter at `--spec-draft-n-max 15`
196 / 108 / 203; n7 166 / 119 / 185; n4 137 / 106 / 146 (`draft-dflash2` is the same code path as `draft-dflash`).
`-ub 2048` reads prompts 6-8 % faster but costs 1.5 GB of VRAM. Prefix reuse works on Glimmer's hybrid SWA cache:
a second turn on a 30K-token history re-read 242 tokens (5.5 s vs 21.4 s).

**Context bake-off** (three needle facts at 10/50/90 % of the prompt, the lane at that size):

| ctx | KV | VRAM | prompt | recall | cold read | prompt tok/s |
|---|---|---|---|---|---|---|
| 262144 | f16 | 21.1 GB | 250,821 | 3/3 | 229 s | 1,105 |
| 262144 | f16, ub 2048 | 22.6 GB | 250,821 | 3/3 | 211 s | 1,195 |
| 262144 | q8_0 | 19.6 GB | 250,821 | 3/3 | 232 s | 1,092 |
| 393216 | q8_0 | 20.8 GB | 377,020 | 3/3 | 420 s | 903 |
| **524288** | **q8_0** | **21.9 GB** | **493,156** | **3/3** | **638 s** | **778** |

Chosen: 524288 with q8_0 KV (q8_0 KV moves KLD 0.0194 → 0.0198, i.e. nothing). 2.6 GB of card stays free; a full
cold read of 493K tokens (638 s) stays under Hermes's 900 s stale-stream limit; decode ~56 tok/s at that depth.
**Hermes**: `context_length: 524288`; Hermes compresses at 50 % for windows ≥ 512K (75 % below), so a session
compacts at 262K — cold re-reads after a lane swap stay under ~4 min while the full window absorbs big tool output.
Effort stays xhigh from Hermes (`agent.reasoning_effort`, operator rule); lane default `--reasoning-effort high`.

Traps: (1) at high/xhigh effort Glimmer can think 4000+ tokens before answering — give non-Hermes callers
`max_tokens` ≥ 8000; (2) `--parallel 1` = one KV slot: bot calls on the lane evict a Desktop chat's cache (the
8 GiB `--cache-ram` default usually restores it); (3) the losing candidate files (2 × 15.7 GB + the LoRA) are kept in
`C:\llm\models\glimmer15u` for the operator to delete or try. Harness + summaries: local-ai-tooling
`bakeoff/glimmer-u-2026-12-27/`. Check: `rig-win-glimmer-u-e2e` (daily).

## What lost, and why (do not retry without a new Basalt release)

- **Glimmer on Basalt**: NVFP4 pack 35-57 tok/s, Q4_K-converted pack ~52. The 3090 has no FP4
  hardware path, and a dense model gets nothing from Basalt's expert tiering.
- **Mistral 5 Nano on Basalt**: decodes ~90 tok/s, but every prompt past a few hundred tokens kills
  the engine: `prefill mxfp8: MXFP4 weights require sm_89 or higher`. The converter writes the
  dense projections as MXFP8 whatever the source quant (tried the official MXFP4 pack and a
  UD-Q3_K_XL conversion), and the Ampere fork has no MXFP8/MXFP4 prompt kernel. Upstream issue
  not filed yet.
- **Qwen4 stock NVFP4 pack** (`q4-basalt`): fast (190-258 tok/s) but stock weights; `q4u-basalt`
  is faster *and* uncensored.

## Files

| what | where |
|---|---|
| Basalt release + `.venv` (uv) + cuBLAS 13 DLLs | `C:\llm\basalt\rel\basalt-v0.10.0-ampere.1-windows-x64` |
| converter (the zip ships none) | `C:\llm\basalt\src` (tag `v0.10.0-ampere.1`) |
| lane launcher (waits for free RAM) | `C:\llm\basalt\basalt-lane.ps1` (repo `configs/host/rig-windows/basalt/`) |
| downloaded packs + GGUFs | `D:\llm\models\{basalt,mistral5,deepseek41}` (manifest `bakeoff-models.json`) |
| converted packs | `C:\llm\models\basalt` (q4u, Flash-Next, Glimmer Q4_K), `D:\llm\models\basalt` (Mistral Q3) |
| engine logs | `%USERPROFILE%\.cache\basalt\<hash>\engine.log` (one folder per lane config) |
| fetch / convert / hash | `fetch-bakeoff.ps1`, `convert-pack.ps1`, `hash-verify.py` (scheduled tasks `\rig\bakeoff-*`) |
| llama.cpp b13604 | `C:\llm\llama\llama.cpp\b13604` (deepseek41, nemochonk, Glimmer token-aware parser) |

## Traps

- **Anything started from an ssh session dies when it closes** (OpenSSH kills the job). Long jobs
  run as one-shot S4U scheduled tasks; engines run under llama-swap.
- **`/health` says 200 while Basalt is still loading** unless `--health-loading 503` (in the
  `basalt-net` macro).
- **Strata gives its ~50 GB of pinned RAM back seconds after its shim returns**; Basalt sizes its
  RAM tier once at start, so a lane started in that window dies "RAM ran out loading".
  `basalt-lane.ps1 <GiB>` waits for that much free RAM first.
- **Windows caps pinned host memory** (~28.9 GiB here): big-RAM lanes log "N of M layers not
  pinned (kept pageable)". Expected; slower than Linux.
- **Defender**: `D:\llm` was added to the exclusions beside `C:\llm` (it was scanning every read).
- **PowerShell `Get-FileHash` runs ~20 MB/s on these files**; `hash-verify.py` (OpenSSL, SHA-NI)
  ~800 MB/s. **Hash twice before calling a file bad**: twice on 2026-12-22 a correct file hashed
  wrong once and right on the re-read.
- **Glimmer and Strata refuse a "where is the hidden key and its code" fact** as an injection or a
  security ask, even when they found it. The bench needle is now a harmless fact.
- **The rig blue-screened** (0xBE) at 15:25 on 2026-12-22 during a 470K-token Basalt request; it also
  crashed at 00:12 that day (0xC2) and on 12-19 (0xBE). All three stacks are inside Windows' own
  memory manager with no third-party driver: memory corruption. RAM ran XMP 5600 on BIOS 0803.
  Until that is fixed keep Basalt lanes at their tested windows, not 512K+.

## Bake-off (BAKE4, 2026-12-22)

Same 20 homelab cards, kb, `evalplan` agent and Claude judge as BAKE3, driven through llama-swap
directly (Hermes's path), vendor samplers, 1800 s per card. Results and raw tables:
`local-ai-tooling` `evals/results/bake4-2026-12-22/` and `bakeoff/results/speed-2026-12-22.jsonl`.

| lane | passed | mean | 20 cards wall |
|---|---|---|---|
| `fn-basalt` | 18/20 | 0.886 | 82 min |
| `glimmer` | 18/20 | 0.884 | 63 min |
| `q4u-basalt` | 17/20 | 0.880 | 54 min |
| `mistral5` | 16/20 | 0.836 | 216 min |

The top three tie inside one standard error; Mistral is ~0.05 lower and 3-4x slower. **Daily pick:
`q4u-basalt`** (same quality, fastest, vision). DeepSeek V4.1 Flash got no quality leg (dropped).

## Clients

- **Hermes Desktop** (`~/.hermes/config.yaml`, default profile): `providers.local.models` carries each lane's
  `context_length` + `supports_vision` (q4u-basalt 262144 vision, fn-basalt 131072, glimmer 262144, glimmer-u
  524288, mistral5 262144); the `custom_providers` picker lists them. Hermes sends `reasoning_effort: xhigh` on every turn: every
  lane passed `bakeoff/hermes-compat-probe.py` (xhigh + a tool call + the tool result turn).
- **omp** (oh-my-pi, `~/.omp/agent/models.yml`, repo mirror local-ai-tooling `clients/omp-models.yml`): provider
  `rig` = llama-swap direct; roles default/smol `rig/q4u-basalt`, slow/plan `rig/fn-basalt`. In Windows mode
  `~/.omp/agent/mcp.json` has `disabledServers: [comfyui, fleet, pw-rig]` (CachyOS-side MCPs).
- **Mistral's template** (`llama/mistral5-chat-template.jinja`) maps minimal/medium/xhigh onto low/high/max; the
  GGUF's own raised on them (HTTP 400).

## Operations

- Load / unload: any request loads a lane; `curl -X POST http://192.168.10.12:9292/api/models/unload/<lane>`.
- Re-run the speed bench: `local-ai-tooling/bakeoff/speed-bench.py --lane <lane>` (env `BAKEOFF_KEY`);
  queue: `speed-queue.sh <lanes file>`; context ceiling: `ctx-sweep.py`. Only with the card free.
- Check: `rig-win-basalt-e2e` (daily, text + image on `q4u-basalt`, text on `fn-basalt`); `rig-win-glimmer-u-e2e`
  (daily, text + a no-refusal ask + n_ctx 524288 on `glimmer-u`).
