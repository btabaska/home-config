# Rig in Windows mode

The rig dual-boots. When it runs **Windows 11** instead of CachyOS, it still serves the two
things the fleet needs from it:

- **Strata (Qwen3.8-Flash-Next IQ3_S)** behind the same LiteLLM `:4000` and llama-swap
  `:9292` on `192.168.10.12`. **Every text model name routes to `strata`** (`q38`, `chat`,
  `chat-fast`, `chat-creative`, `utility`, the roleplay names, and the CachyOS llama-swap
  ids such as `dolphin-venice-24b`). Clients keep their names and keys.
- **Retro Cable transcoding**: the same worker container, converting into the NAS LiveTV
  share (NVENC while the card is idle, x264 while Strata holds it).

Windows-only extras (2026-12-08):

- **`q4u`** — Qwen4-35B-A3B Uncensored (tanarchy's edit of ISTA's GSQ-RCO IQ3_XXS) on llama.cpp,
  262144 context, MTP (~125 tok/s), vision. Its own model name in LiteLLM and llama-swap; asking
  for `q4u` unloads Strata and vice versa (~14 s swap). `rig-win-07`.
- **otaku** (RETIRED 2026-12-18 — container stopped, data kept) — roleplay/story frontend with long-term memory, writing
  with `q4u` through its Generic provider pointed at llama-swap (`generic/q4u`). Its own password
  (vault `otaku.web_password`) gates it. `rig-win-08`.
- **Game streaming to the Steam Deck** — Vibepollo + MoonDeck, headless (virtual display, desk monitor
  off), handheld 1280×800@90 and docked 4K60. **While a stream runs the AI lanes are unloaded and
  llama-swap is stopped** (gaming mode), so text calls fail until it ends. `rig-win-10`, runbook
  [Game streaming to the Steam Deck](rig-windows-streaming.md).

Everything else on the rig (OWUI, vision, embeddings, ComfyUI, Immich ML, game servers,
fleet-mcp, Syncthing, restic) runs only on CachyOS. Its checks are **skipped** while the
rig is in Windows, not failed (see Monitoring). Built 2026-12-07 (`rig-win-01`…`05`, `07`, `08`);
rebuild steps and every file: `foss-setup/configs/host/rig-windows/README.md`.

## How it fits together

```
LAN / mini Caddy (llm.tabaska.us) / Hermes / journaling / station manager
   │
   ▼  192.168.10.12  (WSL2 mirrored networking: WSL listeners are on the Windows IP)
 ┌─ WSL2 Ubuntu 24.04 (docker-ce, systemd) ─────────────────────────────────┐
 │  litellm :4000 (+ litellm-db, 127.0.0.1)   otaku :9600 (Generic provider)   │
 │  retro-cable-rig-worker-1 (NVENC via CDI; NAS tv ro, movies ro, LiveTV rw)  │
 └───────────────┬────────────────────────────────┬───────────────────────────┘
                 └────────────────┬───────────────┘
                                  ▼ 127.0.0.1:9292
   native Windows llama-swap (task \rig\rig-llama-swap; one lane at a time, ttl 30 min)
      ├─ strata ─► strata-shim.ps1 (POST /load) ─► native Strata 127.0.0.1:8090 (task \rig\rig-strata)
      └─ q4u    ─► llama-server.exe (llama.cpp b13083) on 127.0.0.1:10001
```

| what | where |
|---|---|
| Strata data | `C:\llm\strata` (models, pack, draft layer, logs, `secrets\strata.key`) |
| Strata launcher | `C:\llm\strata\strata-serve.ps1`, task `\rig\rig-strata` (boot +60 s) |
| Strata run config | `%LOCALAPPDATA%\Strata\launch\iq3_s-128k.json` (rebuilt every launch) |
| Strata engine log | `%LOCALAPPDATA%\Strata\launch\iq3_s-128k.engine.log` |
| WSL keep-alive | task `\rig\rig-wsl` (boot +30 s) |
| llama-swap | `C:\llm\llama\llama-swap.yaml` (watched), task `\rig\rig-llama-swap` (boot +45 s), log `C:\llm\llama\logs\llama-swap.log` |
| q4u files | `C:\llm\models\q4u` (model, n-gram table as shard 2, mmproj) |
| otaku | WSL `/opt/otaku` (`compose.yaml`, `.env`, `src/` = tag checkout, `data/`) |
| Gateway | WSL `/opt/ai-gateway` (`compose.yaml`, configs, `.env`, `pgdata`) |
| Worker | WSL `/home/btabaska/retro-cable-worker` (`ops/rig/up.sh`) |

## Operate

From the Mac: `ssh rig-win` (PowerShell). For WSL, pipe a script:

```bash
ssh rig-win 'wsl.exe -d Ubuntu -u root -- bash -s' <<'EOF'
docker ps; docker logs --tail 20 retro-cable-rig-worker-1
curl -s 127.0.0.1:9292/running
EOF
```

- **Which mode is the rig in?** `foss-setup/verification/bin/rig-mode.sh` prints
  `linux`, `windows` or `down` (it reads the sshd banner).
- **What is loaded:** `curl -s http://192.168.10.12:9292/running`. Load by asking for the model;
  unload one with `curl -X POST …:9292/api/models/unload/<strata|q4u>`, all with `curl …:9292/unload`.
- **Restart Strata:** `strata launch --stop` (PowerShell, full path
  `%LOCALAPPDATA%\Strata\terminal\current\bin\strata.cmd`), then
  `Start-ScheduledTask -TaskPath \rig\ -TaskName rig-strata`.
- **Restart WSL services:** `wsl --shutdown`, then `Start-ScheduledTask -TaskPath \rig\ -TaskName rig-wsl`.
  The containers come back through `restart: unless-stopped`.
  **Hung WSL VM** (2026-12-18 23:26): every new `wsl.exe` fails `Wsl/Service/0x8007274c`, `vmmemWSL`
  burns ~20 cores, LiteLLM :4000 times out (`rig-win-gateway` → `litellm=000`), and a whisperx
  request sits in flight with the GPU at 0 %. llama-swap won't swap while that request is open, so
  every Hermes strata call queues behind it (one waited 54 min). Kill the client holding the
  request (`pgrep -f audio/transcriptions` on the Mac), then do the restart above; it took 31 s.
  It began with a whisperx lane stop and restart during a lane swap (q4u probe vs the nightly Chapo
  queue). The VM was gone before the cause inside it could be read.
- **Change the gateway:** edit `configs/host/rig-windows/wsl/ai-gateway/` in the repo,
  copy to `C:\llm\wsl\ai-gateway\`, then in WSL `install` the files into `/opt/ai-gateway`
  and `docker compose up -d --force-recreate litellm` (a replaced bind-mounted file is not seen
  by a plain `up -d`).
- **Change a model lane:** edit `configs/host/rig-windows/llama/llama-swap.yaml`, copy it to
  `C:\llm\llama\` — llama-swap reloads it. Restart: `Stop-ScheduledTask` / `Start-ScheduledTask
  -TaskPath \rig\ -TaskName rig-llama-swap` (the launcher clears orphaned `llama-server.exe`).
- **otaku:** `cd /opt/otaku && docker compose restart` in WSL; logs `docker logs otaku`. Settings
  live in `data/configs/*.toml` (stop the container before editing). Tuned for q4u (2026-12-08):
  Qwen4's thinking-mode sampler, thinking `high`, `max_tokens` 16384, prompt budget 64K tokens
  (~19 s worst-case re-read at ~3500 tok/s prefill). Long stories looping → raise
  `presence_penalty` in the model settings.

## Monitoring

`checks_runner.py` asks `bin/rig-mode.sh` for the mode once per run. A check declares
`rig_mode: linux|windows|any`. Without the key, a check that runs on the rig (`host: rig`)
or probes it (the CachyOS tailnet name, `192.168.10.12`, `ssh rig`) counts as `linux`.
Checks that reach the rig only indirectly carry an explicit `rig_mode: linux`, for example
anything that needs Open WebUI through `$OWUI_URL` or a helper script. **Tag every new check
that depends on a CachyOS-only service.**
The other mode's checks are reported **skipped**, and the summary shows `Rig mode:`.
**A rig that is down runs and fails everything**, so a real outage still pages.

Windows-mode checks (`checks.d/rig-windows.yaml`):

- `rig-mode-known` (fast tier) — the banner reads as CachyOS or Windows.
- `rig-win-gateway` (quick tier) — LiteLLM liveliness 200 and llama-swap lists `strata`, `q4u` and `whisperx`.
- `rig-win-strata-e2e` (daily) — a real completion with the ops-agent virtual key through
  LiteLLM → shim → Strata (`bin/rig-win-strata-e2e.sh`); unloads afterwards if it was cold.
- `rig-win-tailnet` — the mini reaches LiteLLM through `rig-win.tailb31641.ts.net`.
- `rig-win-stream-serverinfo`, `rig-win-moondeck-buddy` — game streaming (Vibepollo answers with its
  virtual display driver ready; MoonDeck Buddy answers). The AI-lane checks are **skipped** while a
  stream runs (`skip_while_streaming`, see [Game streaming](rig-windows-streaming.md#monitoring)).
- `rig-win-q4u-e2e` (daily) — a real text and image completion on `q4u` with otaku's key
  (`bin/rig-win-q4u-e2e.sh`); unloads afterwards if it was cold.
- `otaku-e2e` (disabled — otaku retired 2026-12-18) — signed in through otaku.tabaska.us and asks otaku what it sees: its Generic
  provider lists `q4u`, the writing model is `generic/q4u`, and the window is 262144
  (`bin/otaku-e2e.sh`, read-only).
- `rig-win-whisperx-e2e` (daily) — a two-voice sample through llama-swap's `whisperx` lane comes back
  word-perfect with two speakers (`bin/rig-win-whisperx-e2e.sh`; see
  [Transcription and audio clips](whisperx-transcription.md)).
- `containers-manifest-rig-windows` — the WSL containers equal
  `coverage/rig-windows.containers` (the on-demand `whisperx-lane` is ignored). The mini's key is forced-command on the rig and can
  only list container names.
- `retro-cable-worker-progress` (both modes) — `progress.json` at the LiveTV root is under 8 h old.

## Gotchas

- **Keys minted in one mode do not exist in the other.** The LiteLLM DB was copied from
  CachyOS on 2026-12-07, so every key and scope from before then works in both. Mint new
  keys in both, or move the gateway off the rig.
- **Two retro-cable worker databases.** Before the CachyOS worker runs again, copy WSL
  `ops/rig/data/retro-cable.db` back to CachyOS (or stop the container there). The
  CachyOS copy is frozen at 2026-12-07 10:47.
- **CachyOS won't mount its root as-is** (corrupt btrfs tree-log, found 2026-12-07). It
  needs `btrfs rescue zero-log` before it boots. Read-only access from Windows:
  `wsl --mount \\.\PHYSICALDRIVE2 --partition 2 --type btrfs --options "ro,rescue=nologreplay,subvolid=5"`,
  then `wsl --unmount \\.\PHYSICALDRIVE2`.
- **GPU idle bar is 25 %** (`RC_GPU_MAX_UTIL=25` in the worker `.env`, retro-cable PR #31).
  Windows `nvidia-smi` reads 11–16 % utilization at idle, above the default bar of 10 %, so
  without it `auto` never picked NVENC. With Strata loaded the free-VRAM rule still picks x264.
- **RAM:** Strata keeps ~30–33 GiB of experts in page-locked RAM. The WSL cap is 5 GB
  because WSL's page cache grows to the cap and holds it. Steam, Discord, Epic and Docker
  Desktop no longer start at logon (disabled 2026-12-07, Task Manager → Startup apps).
- **Clock:** `RealTimeIsUniversal=1` is set, so Windows and CachyOS agree that the RTC is UTC.
- **Docker Desktop** is still installed; its Ubuntu integration is off. Leave it off.
- **otaku must see q4u's context window.** "The story does not fit the context limit … the
  context is 8,192 tokens" = otaku does not know the window (it falls back to 8192). That happened
  through LiteLLM, whose `/v1/models` has no `context_length`; otaku now lists models from
  llama-swap, which has it. `otaku-e2e` guards it. Use otaku's **Generic** provider for llama-swap,
  never its llama.cpp one: "q4u did not load on llamacpp" = that provider asked llama-swap for a
  llama.cpp-router `/models/load`, which llama-swap does not have.
- **q4u reasoning levels:** Qwen4 grades `xhigh/high/low/off`; the rig's template also accepts
  `none/minimal/medium/max` (mapped), which the stock template rejected with a 500.
- **otaku's stories are not backed up off the box** (WSL `/opt/otaku/data`; rig restic is
  CachyOS-only). otaku keeps 7 daily DB snapshots of its own on the same disk.
- **Tailscale:** the Windows side is its own tailnet node, `rig-win.tailb31641.ts.net` (`tag:server`,
  unattended, so it is up before anyone logs on). The CachyOS side stays `cachyos`. `ssh rig-win`
  from the Mac uses the tailnet name. Checked by `rig-win-tailnet`.
