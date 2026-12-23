# Home / homelab — operating context

This repo (`~/GitHub/Home`, the "Going Analogue" FOSS homelab) drives a 5-host fleet.
The main content is under `foss-setup/`. This file is auto-loaded every session — read it
before touching anything. The rule that matters most: **a fix that changes a live host but
not the repo (or vice-versa) creates drift.** Every change lands in both.

## Fleet access (SSH aliases in `~/.ssh/config`)

| alias | host | notes |
|-------|------|-------|
| `mini` / `server` | Ubuntu Mac mini `192.168.10.2` | Docker host, 38 containers in `/opt/stacks`. **Passwordless sudo + docker.** |
| `nas` | Synology DS920+ `192.168.10.4` | *arr stack + Plex + Immich + CWA. **No docker socket, no passwordless sudo.** sudo needs the vault password piped: `printf '%s\n' "$PW" \| ssh nas 'sudo -S …'`. **SFTP/scp disabled** → move files with `ssh nas 'cat > /path'`. Never add raw cron lines (DSM rewrites `/etc/crontab`) — use `.task` files in `/usr/syno/etc/synoschedule.d/root/`. |
| `rig` | CachyOS `192.168.10.12` | AI stack + game servers. 24/7 (suspend masked). sudo password at vault `sudo.rig_password`. |
| `rig-win` | same box, **Windows 11 mode** | Dual-boot (2026-12-07). Native Strata + native llama-swap (`strata` ⇄ `q4u` = Qwen4-35B-A3B Uncensored on llama.cpp) + WSL2 LiteLLM (all text aliases → strata) + retro-cable worker + **InvokeAI 7** (invoke.tabaska.us; llama-swap lane `invokeai` only starts/stops it — UI is Caddy-direct, runbook `runbooks/invokeai.md`) + **ai-toolkit LoRA trainer** (lora.tabaska.us; a training run stops llama-swap = AI text calls fail until it ends, checks `rig-win-training-mode-consistent`; runbook `runbooks/lora-training.md`) + **game streaming to the Steam Deck** (Vibepollo + MoonDeck Buddy, headless; **a running stream stops llama-swap — AI text calls fail until it ends**, checks `skip_while_streaming`; runbook `runbooks/rig-windows-streaming.md`, web login vault `apollo_windows.*`). On the tailnet as `rig-win.tailb31641.ts.net` (Mac alias uses it). PowerShell login; pipe WSL scripts: `ssh rig-win 'wsl.exe -d Ubuntu -u root -- bash -s'`. `verification/bin/rig-mode.sh` says which OS is up; checks gate on `rig_mode:`. Runbook `wiki/docs/runbooks/rig-windows-mode.md`, files `configs/host/rig-windows/`. |
| `seedbox` | Bytesized "betty" | Deluge only download client; no root; home `/home/hd34/btabaska`. |
| `ha` | Home Assistant `192.168.10.50:8123` | **LAN-only, NOT on the tailnet, SSH port refused** — drive via REST/WS API only (token at vault `hosts.ha.api_token`). |

## Secrets

`foss-setup/.handoff-secrets.yaml` — **gitignored, chmod 600** (so `git ls-files` won't show it;
reference it by path). Read with `python3` + `yaml`, reference by key path, **never paste values
into chat, commits, or docs.** Template: `.handoff-secrets.yaml.example`.

## Anti-drift: which files own which service

- **mini stacks** live in `/opt/stacks/<app>/` (its own git repo → Forgejo `home/docker-stacks`).
  Changing one means: edit live **and** mirror changed files back to
  `foss-setup/configs/docker-stack/stacks/<app>/`, commit+push both.
- **NAS compose** lives in `/volume1/docker/<app>/`; repo mirror under `foss-setup/configs/nas/`.
- **rig** units/config under `foss-setup/configs/host/rig/`; ansible-pull runs on rig too.
- After committing repo changes, **always run `foss-setup/scripts/docs/publish-deploy.sh`**
  (pushes `main` to both `origin` GitHub + `forgejo` mini:2222). On mini, push to forgejo as
  `btabaska`, not root (root lacks the ssh alias).
- Concurrent agent sessions happen: `git pull` before committing, re-read before Edit, expect
  intentional `/opt/stacks` drift from another session.

## Tracker & wiki are generated — never hand-edit outputs

- Source of truth: `foss-setup/docs/tasks.json` + `docs/progress.json` (`done` is a dict keyed by
  task id). After editing them, regenerate: `python3 scripts/docs/gen-todo.py` (writes root
  `todo.md`) and `scripts/docs/gen-roadmap-pages.py`. Tracker checkmarks are **not trustworthy** —
  verify live state.
- Wiki: prose for service pages lives in `configs/docker-stack/service-enrichment.yaml` (merged by
  `gen-wiki-services.py`) — **never hand-edit generated `wiki/docs/services/*.md`**. Deploy with
  `scripts/docs/build-wiki.sh` (dockerized mkdocs on the mini, `--strict`).
- Verification: runner on mini `/opt/verification` (`bin/run-checks.sh`); checks in repo
  `foss-setup/verification/checks.d/*.yaml` (each needs `cmd`, `task_id`, `runbook`). Deploy =
  `scp` the yaml to `/opt/verification/checks.d/`. Alerts go to ntfy topic `verification`.

## Standing mandates

1. **Verify end-to-end, not liveness.** "Container up / 200 OK" is not "the feature works." The
   2026-07-16 audit found 30+ services green-but-broken. New checks must probe the *consumer* end.
2. **100% monitoring coverage tripwire** — update the coverage manifest (`verification/coverage/`)
   with **every** service deploy or retire.
3. **Live stack is the source of truth for docs** — document what's running, not what was planned.
4. **Disruptive work → 4–7AM EST window.** Confirm before destructive or user-facing actions.

## Current priority: local-AI ("local Claude") buildout — COMPLETE (2026-08-06)

The researched local-Claude AI stack shipped as tracker ledger `lai-01`…`lai-20` (orchestrated drive,
one subagent per item). **19 done; `lai-15` DEFERRED** (StrategyWiki sits behind Cloudflare
bot-management that fingerprints/403s mwoffliner — self-completing scaffolding + blocked-mode check
shipped; real path = file the openZIM zim-request). Close-out doc:
**`foss-setup/docs/local-ai-buildout-runlog.md`** (shipped-items table, all commits, the 20 e2e checks,
verification triage). New services: **SearXNG** (searxng.tabaska.us), **kiwix** + ZIM library incl. full
Wikipedia (kiwix.tabaska.us), **local-deep-research** (rig :5000, LAN-only), **offline maps** PMTiles+Photon
(maps.tabaska.us), plus OWUI search/RAG/reranker/native-MCP/audio(Kokoro TTS+faster-whisper STT)/
image(ComfyUI)/code-exec(open-terminal)/native-memory, **opencode 1.18.10** pinned on Mac+rig with the
plugin array + skills bundle + DIY memory plugin, and reranker/comfyui/playwright/openzim/osm
MCPs (trilium-mcp retired 2026-08-14 with the read-27 trial). 19 consumer-probing checks live in
`verification/checks.d/local-ai.yaml` (domain `--host local-ai`), all green. Final full-fleet audit-safe run: **363/377 pass, ZERO genuine AI-stack
regressions** (the only lai-introduced fails — 9 new AI ports missing from the fix-51 exposure baseline —
were codified in `verification/assets/expected-listeners/`; the 1 crit + 13 other non-passes are
pre-existing residuals in CLAUDE.md/the `reopened` ledger, or GPU-gated best-effort daily checks).

**Open human follow-ups (none actioned):** **[SECURITY, urgent]** rotate `sudo.rig_password` (a lai-13
cached-sudo stdin fall-through exposed the value in a subagent transcript; cred file since rewritten
clean — follow `security-change-guard`); subscribe a phone to ntfy topic **`opencode`** (daily ~07:15
"Agent Idle" ping is expected); ~~register an operator account at **ldr.tabaska.us**~~ (DONE 2026-08-07
— `btabaska` account created); file the public **openZIM zim-request for strategywiki.org** then add the
`.zim` to the NAS `zim-download-queue.sh` (unblocks `lai-15`); ~~**Trilium-vs-Obsidian** decision~~
(DECIDED 2026-08-14 — Obsidian; Trilium + lai-16 trilium-mcp fully reverted, notes data kept at mini
`/opt/retired/trilium-20260814` pending purge); decide whether **Kagi** is retired or kept as a fallback engine; ~~schedule the **OWUI 0.11.0**
upgrade~~ (DONE 2026-08-16 — `lai-21`, v0.11.0 digest-pinned, all owui+journaling checks green; also shipped
`lai-22` **plant/species ID**: bioclip-api on rig :8199 [BioCLIP 2, CPU by design] + OWUI `identify_plant`
tool + 2 consumer checks — runbook `runbooks/plant-id.md`. the chat-lane VRAM squeeze found during e2e was RESOLVED same day; vision then
**SPLIT to its own lane 2026-08-17** [operator decision after the 49k window blew on gamefaqs-ZIM tool chains]:
`chat` = text-only ctx 65536, new `chat-vision` = mmproj ctx 49152 [llama-swap `gemma4-31b-qat`/`-vision`, same
weights — lane switch swaps the model], Plant Scout preset rides chat-vision; **coder/code/coder-strong/rig-coder
removed from OWUI** [opencode-only — open-webui LiteLLM key scoped via `seed-litellm-owui-key-scope.py`; plant e2e
check re-pinned to coder-swarm]; vision flags truthful via `seed-owui-model-capabilities.sh` [vision=true:
chat-vision/cydonia/dolphin-venice/goetia only]; guarded by `owui-chat-vision`; openzim mcpo lane capped 24k-char
gets + 1k snippets; the gamefaqs ZIM rebuilt CHUNKED same day [~16k-char part-articles — whole-doc Xapian ranking was
returning junk]; `seed-owui-chat-tools.py` pins ALL tool servers except identify_plant on chat [no per-chat toggling;
identify_plant = Plant Scout-only] — all local-ai checks green post-split).

**Model roster COLLAPSED 2026-09-01 (`lai-30`) — the above lane names are historical.** Live roster is now
exactly: **`q38`** (the sole Qwen chat/code model — ISTA-DASLab GSQ-RCO **IQ3_S+MTP**, ctx **245760**; won a
20-card bake-off vs unsloth UD-Q4_K_XL v3.0 — level on quality when both answered cleanly, but ~2x the ctx and
5 GiB less card) + the **embed/rerank** Qwen pair; **`chat`** = gemma-4-31B-it-uncensored-**heretic** Q4_K_S
@65536; **`chat-vision`** = same weights + *that repo's own* mmproj @**40960**; **`chat-fast`** = HauhauCS
Gemma4-12B-QAT + MTP drafter @**262144** (native max, 11.7 GiB card free), carrying the same pinned tool belt
as `chat`. **DELETED: `coder`/`code`/`coder-strong`/`coder-swarm`/`fast`** — everything agentic now points at
`q38` (opencode, ops-agent, LDR, llm_triage, Plant Scout e2e). 153.76 GiB of GGUFs removed (btrfs has not
reclaimed it — 51 snapper snapshots pin the extents). **+ `strata` (2026-10-22, `lai-31`)**: Qwen3.8-Flash-Next 125B-A6B ISTA IQ3_S on the **Strata** engine
(GPU+RAM expert tiering, ~120 tok/s) — compose service `strata`, data in subvolume `/opt/llm/strata`, idles LAZY; llama-swap
owns the card via a `strata` load/unload shim in the big group (strata ⇄ q38/chat evict each other). Upstream REQUIRES
`STRATA_API_KEY` (LiteLLM alias + Hermes `key_env` send it). Runbook `wiki/docs/runbooks/strata.md`. **Trap worth remembering: `/health` LIES for vision
lanes** — llama-server logs a failed CLIP-buffer cudaMalloc, reports "model loaded" + 200, then SEGFAULTS on
the first image; size vision ctx with `bakeoff/vision-probe.sh` (scores a real image), never a load probe.

**+ homelab library (2026-12-23, `lai-32`)**: library.tabaska.us on the MINI (mode-independent) = the MCP Hermes Desktop
+ omp use for Chapo Trap House 2026 transcripts/player/clips, saved references (store+recall), Kiwix, wiki, maps, SearXNG;
nightly "Tabaska Library" ZIM into Kiwix. Hermes web_search = SearXNG. n8n MCP still needs the operator to enable it.
Runbook `wiki/docs/runbooks/library.md`, checks `library.yaml`.

Prior fleet-sweep follow-ups still stand (mini kernel reboot 4-7AM, rig
Windows `RealTimeIsUniversal`, off-mini dead-man/`alert-drill` ntfy subscribe, optional Bazarr subtitle
key).

## Current priority: 2026-08-23 ultracode fleet-sweep remediation queue (`fix-82`…`fix-104`)

The 2026-08-23 **ultracode full-fleet holistic audit** (read-only, 6-phase, ~222 lanes; **nothing was
modified on any host** beyond authorized self-cleaning e2e probes + a first-ever restic single-file
restore drill) shipped a fresh fix queue. Docs: **`foss-setup/docs/fleet-sweep-2026-08-23.md`** (951
findings — 4 crit / 4 high / 121 med / 251 low / 571 info; 11 refuted, 18 severity-adjusted), machine
twin `…-2026-08-23.json`, clusters/waves in `…-2026-08-23-worklist.md`. **23 new clusters `fix-82`…
`fix-104`**; 56 findings reconfirm 17 open tasks (no new id). Drive with **`/resolve-finding fix-82`**
(lowest open = next). **ON FIRE (wave 0, do first): `fix-82`** B2 restic object-lock immutability
DECAYED — 1239 versions expired incl. both repos' config+keys, a live delete is no longer refused;
ransomware-resistance void for all backup data >30d (fix-22 regression, non-disruptive). **`fix-83`**
rig btrfs data-checksum corruption incrementing on the single-device no-ECC root NVMe (`corruption_errs`
3→5 *during* the audit) — leading edge of the fix-20 RO-cascade (disruptive: scrub+memtest, 4-7AM).
Wave 1 security: **`fix-84`** a live playit `SECRET_KEY` is committed to git history on both remotes
(rotate + history-scrub, follow `security-change-guard`). Refuted a false-CRIT (the `/volume1/docker`
0777 is the DSM synoacl display quirk — read+traverse only) and downgraded the NAS "IO-storm
regression" + sonarr "427MB WAL" to a transient Saturday Hyper-Backup-window artifact that self-clears
(**SUPERSEDED 2026-09-27**: the S3 Hyper Backup was in fact **daily** at 19:10 EDT and froze /volume1
nightly — kernel-proven btrfs fsync stalls >120s; it was the root cause of the Kobo Forma "Sync Failed.
No Internet access" — rescheduled to 01:10 daily / Sat 08:10 integrity, stranded book re-flowed; RCA +
fix log in `foss-setup/docs/kobo-sync-rca-2026-09-27.md`, follow-up check fix = `media-14`).
Verified GREEN end-to-end: movies/TV, music Subsonic stream, books→Kobo, journaling loop, AI
chat/ops/web-search, kiwix ZIM, Plant Scout, edge/DNS posture, game-server protocol pings.

Next work is this queue (`fix-82` first) then the pre-existing open queue (`ha-19`, `fix-24`, `game-*`,
`media-09/10/13`, `fix-70`…`fix-81`, sec-09/10/11) via **`/build-next`** or **`/resolve-finding`**.

Prior priority (fleet-sweep 2026-08-02 remediation, `fix-49`…`fix-69` + `sec-12`) remains **COMPLETE**
(commits `667e361`…`25567cf`); its residuals are folded into the 2026-08-23 queue (reconfirms list).
