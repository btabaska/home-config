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
| `mistral5` | Mistral 5 Nano (NemoChonk 95B-A7B) UD-Q4_K_XL, 4096 batches | llama.cpp b13604 | ~40 | 720-1,140 | 262144 | no |
| ~~`dsv41-*`~~ | DeepSeek V4.1 Flash 1214 UD-IQ1_M — **dropped** (does not fit 24 GB + 64 GB) | — | ~13.5 (Basalt) | — | — | — |

**Cutover (2026-12-22 21:40, operator approved):** the name `strata` and all its aliases (dolphin-venice-24b,
qwen3.8-27b, …) now resolve to `fn-basalt`, so the Hermes bots, LiteLLM, the paper scripts and journaling run
on Basalt without a client change. The Strata engine is the rollback lane `strata-engine` (move the aliases
block back to roll back). `includeAliasesInList: true` keeps `strata` in `/v1/models` for Hermes's picker and
the `rig-win-strata-e2e` check (which now treats `fn-basalt` as the lane it loads and unloads). `q4u` is
unchanged (otaku retired; Hermes vision still uses it).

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
  `context_length` + `supports_vision` (q4u-basalt 262144 vision, fn-basalt 131072, glimmer 262144, mistral5
  262144); the `custom_providers` picker lists them. Hermes sends `reasoning_effort: xhigh` on every turn: every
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
- Check: `rig-win-basalt-e2e` (daily, text + image on `q4u-basalt`, text on `fn-basalt`).
