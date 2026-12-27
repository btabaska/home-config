# rig — Windows 11 mode (rig-win-01…10)

The rig dual-boots. **CachyOS** (WD SN770, disk 2) is the original host. **Windows 11 IoT
Enterprise LTSC** (WD SN850X, disk 0, `C:`) is the second mode, built 2026-12-07 because
the CachyOS drive keeps hard-locking the box (fix-20 / fix-83 btrfs corruption). Same NIC,
same IP (`192.168.10.12`, DHCP reservation by MAC). Windows mode covers what the fleet needs
from the rig:

| need | Windows mode | CachyOS twin |
|---|---|---|
| Strata (Qwen3.8-Flash-Next IQ3_S) | **native Windows Strata**, task `\rig\rig-strata`, `127.0.0.1:8090` | `strata` container |
| LiteLLM `:4000` | WSL2 docker (`/opt/ai-gateway`), **every text alias → strata**, plus `q4u` | full local-ai-tooling stack |
| llama-swap `:9292` | **native Windows** (task `\rig\rig-llama-swap`), lanes `strata` + `q4u`, one at a time | `llama-swap` container |
| **q4u** — Qwen4-35B-A3B Uncensored GSQ-RCO IQ3_XXS (rig-win-07) | llama.cpp b13083 `llama-server.exe`, 262144 ctx, MTP, vision | — (Windows only) |
| retro-cable transcoding | WSL2 docker, same `ops/rig/compose.yml`, NVENC via CDI | same compose on the host |
| **ai-toolkit** LoRA trainer (rig-win-12) | native, `C:\llm\ai-toolkit` @ e811eda + `C:\llm\ai-toolkit-rig` (task `\rig\rig-ai-toolkit`, :8675 → mini Caddy only), lora.tabaska.us; a training run = training mode (llama-swap off; sitecustomize gate + `\rig\rig-training-reconcile` watchdog); runbook `runbooks/lora-training.md` | — (Windows only) |
| **InvokeAI 7** image generation + editing (rig-win-11) | native, `C:\llm\invokeai` (task `\rig\rig-invokeai`, :9090 → mini Caddy only), invoke.tabaska.us; llama-swap lane `invokeai` owns start/stop; runbook `runbooks/invokeai.md` | — (Windows only) |
| **otaku** RP/story frontend (rig-win-08) — RETIRED 2026-12-18, stopped | WSL2 docker (`/opt/otaku`), :9600, writes with `q4u` via llama-swap | — (Windows only) |
| **whisperx** speech-to-text (rig-win-09) | llama-swap lane → WSL2 docker `whisperx-lane` (`/opt/whisperx`), Whisper large-v3 + pyannote, for Hermes' audio-tools skill — runbook `runbooks/whisperx-transcription.md` | — (Windows only) |
| **game streaming** to the Steam Deck (rig-win-10) | Vibepollo 2.18.9 (service `ApolloService`) + MoonDeck Buddy (task `\rig\rig-moondeck-buddy`); headless virtual display, handheld 1280×800@90 / TV 4K60, AI lanes stopped while a stream runs — runbook `runbooks/rig-windows-streaming.md` | Apollo (AUR) + dummy plug |

Not in Windows mode: OWUI, q38/chat/vision llama.cpp lanes, embed/rerank, ComfyUI, Immich
ML, fleet-mcp, game servers, Syncthing peer, restic, ansible-pull, beszel, the mini
dead-man. Their checks are **skipped** (not failed) while the rig is in Windows —
`verification/bin/rig-mode.sh` + `rig_mode:` in `checks_runner.py`.

Why native Strata and not WSL: under WSL the NVIDIA driver pins only ~1 GB, so experts are
copied from unpinned RAM and prompts slow down (Strata `docs/DETAILS.md`). Native Windows
pins 29.9 GiB and cold-loads in ~25 s.

## Access

| from | how |
|---|---|
| Mac | `ssh rig-win` (via `rig-win.tailb31641.ts.net`, so it works off the LAN too; Windows OpenSSH, key `homelab-maint`, PowerShell login shell; `HostKeyAlias rig-win` keeps the Windows host key apart from CachyOS's). WSL: `ssh rig-win 'wsl.exe -d Ubuntu -u root -- bash -s' <<'EOF' … EOF` (pipe scripts: PowerShell mangles nested quotes). |
| mini | `ssh rig-win` — the `mini-verification` key is **forced-command**: it can only print the WSL container names (`containers-manifest-rig-windows`). |

**q4u numbers** (2026-12-08, RTX 3090 Ti under WDDM): 262144 ctx with q8_0 KV uses 21.2 of
24.6 GB (f16 KV left 0.9 GB, rejected); cold load 8 s; ~125 tok/s with MTP (acceptance
0.40–0.60); a 1024 px image costs 0.16 GB and the lane stays up; tool calls work with two system
messages (the opencode shape). The 41 GB BF16 n-gram table stays memory-mapped in Windows RAM
(that is why llama-swap moved out of WSL). Swapping strata → q4u takes ~14 s.

## Files (repo → live)

| repo | live | applied by |
|---|---|---|
| `bootstrap-ssh.ps1` | — | once, at the console (`irm … \| iex`, elevated): OpenSSH (key-only, LAN+tailnet), ping, 24/7 power, Fast Startup off |
| `strata/strata-serve.ps1` | `C:\llm\strata\strata-serve.ps1` | task `\rig\rig-strata` at boot (+60 s) |
| `strata/install-strata-task.ps1` | `C:\llm\strata\` | once (elevated): Lock-pages-in-memory right, Defender exclusion `C:\llm`, registers the task |
| `wsl/wslconfig` | `%USERPROFILE%\.wslconfig` | `apply-wsl.ps1`, then `wsl --shutdown` |
| `wsl/apply-wsl.ps1` | `C:\llm\wsl\` | once (elevated): `.wslconfig`, Hyper-V firewall rule `rig-wsl-ai-in` (4000 LiteLLM + 9600 otaku from LAN+tailnet), task `\rig\rig-wsl` |
| `wsl/wsl.conf` | Ubuntu `/etc/wsl.conf` | copy; systemd on, Windows PATH off, `mountFsTab=false` |
| `wsl/make-rshared.service` | Ubuntu `/etc/systemd/system/` | `systemctl enable --now` (docker `rslave` binds need `/` shared) |
| `wsl/ai-gateway/{compose.yaml,litellm-config.yaml}` | Ubuntu `/opt/ai-gateway/` (via `C:\llm\wsl\ai-gateway\`) | `docker compose up -d --force-recreate litellm` |
| `llama/fetch-runtime.ps1` | `C:\llm\llama\` | once per bump: llama.cpp CUDA 13.5 build + cudart, llama-swap for Windows (sha256-checked) |
| `llama/fetch-q4u.ps1` | `C:\llm\llama\` | once: q4u model, n-gram table (as shard 2), mmproj → `C:\llm\models\q4u` (sha256-checked, pinned revisions) |
| `llama/llama-swap.yaml` | `C:\llm\llama\llama-swap.yaml` | copy; llama-swap watches it (no restart) |
| `llama/q4u-chat-template.jinja` | `C:\llm\llama\` | copy; the GGUF's template + `none/minimal/medium/max` → `off/low/high/xhigh` |
| `llama/{llama-swap-serve,strata-shim}.ps1` | `C:\llm\llama\` | copy |
| `llama/install-llama-swap-task.ps1` | `C:\llm\llama\` | once (elevated): firewall rule `rig-llama-swap-in` (9292 from LAN+tailnet), task `\rig\rig-llama-swap` (boot +45 s) |
| `wsl/otaku/compose.yaml` | Ubuntu `/opt/otaku/` (via `C:\llm\wsl\otaku\`) | `docker compose up -d --build` |
| `whisperx/{server.py,lane.sh,Dockerfile}` | Ubuntu `/opt/whisperx/` | copy; `docker build -t whisperx-api:local /opt/whisperx` after a Dockerfile change; `lane.sh stop` reloads server.py. `Dockerfile.base` rebuilds `whisperx:local` |
| `streaming/install-streaming.ps1` | `C:\rig\streaming\` | once (elevated, console user): pinned sha256-checked Vibepollo + MoonDeck Buddy, config, task `\rig\rig-moondeck-buddy`, firewall rule `MoonDeck Buddy (LAN)` |
| `streaming/{sunshine.conf,apps.json}` | `C:\Program Files\Apollo\config\` (via `C:\rig\streaming\`) | stop `ApolloService`, copy, start |
| `streaming/{gaming-mode,moondeck-cleanup}.ps1` | `C:\rig\streaming\` | copy; Vibepollo runs them as prep commands |
| `streaming/gta6.ps1` | `C:\rig\streaming\` | copy; command of the Vibepollo `GTA VI` app (LarpCity) |
| `streaming/larp-user.ps1` | `D:\games\LarpCity\Larp\user.ps1` (via `C:\rig\streaming\`) | copy; on a stream start, sets LarpCity's render size to the client's and borderless fullscreen |
| `streaming/deck/stream-app.sh` | Deck `~/.local/bin/` | `ssh deck 'cat > ~/.local/bin/stream-app.sh'`; library shortcuts for games outside Steam |
| `streaming/moondeck-buddy-settings.json` | `C:\rig\streaming\MoonDeckBuddy\bin\settings.json` | copy, restart the Buddy task |

Not in git (secrets / other repos):

- `C:\llm\strata\secrets\strata.key` — vault `ai_stack.strata_api_key` (ACL: user, SYSTEM, Administrators).
- `/opt/ai-gateway/.env` (0600) — `LITELLM_MASTER_KEY`, `LITELLM_SALT_KEY`, `POSTGRES_USER/PASSWORD/DB`,
  `STRATA_API_KEY`; vault `ai_stack.litellm_master_key`, `litellm_salt_key`, `litellm_postgres_*`.
- `/opt/ai-gateway/pgdata` — the LiteLLM DB carried over from the CachyOS volume
  `docker_litellm_pgdata` (pristine copy: `/opt/rig-salvage/`). Every virtual key kept its
  value and model scope. **Keys minted in one mode do not exist in the other.**
- `/home/btabaska/retro-cable-worker` — the retro-cable checkout (detached at `fef6dfe`,
  `m5/station-manager` + PR #31), copied with its `ops/rig/.env` and `ops/rig/data/retro-cable.db`
  from CachyOS. The `.env` gained a `rig-win-03` block: `RC_GPU_MAX_UTIL=25`, `RC_GPU_QUEUE_URL=`
  (encoder stays `auto`). WSL has no GitHub credentials: update it with a `git bundle` from the
  Mac (`git bundle create x.bundle origin/m5/station-manager ^<deployed>`, scp to `C:\llm\wsl\`,
  `git fetch <bundle> origin/m5/station-manager && git checkout FETCH_HEAD`, `ops/rig/up.sh`).
- `/etc/samba/cred-nas` + three `/etc/fstab` lines (TV ro, movies ro, LiveTV rw) — same as CachyOS.
- `/opt/otaku/src` — `git clone --branch v0.11.1 https://github.com/enclavum/otaku.git` (no published
  image). `/opt/otaku/.env` (0600): `OTAKU_WEB_PASSWORD` (vault `otaku.web_password`),
  `OTAKU_LITELLM_KEY` (vault `ai_stack.otaku_litellm_key`, LiteLLM alias `otaku`, scope `[q4u]`;
  used by the `rig-win-q4u-e2e` probe).
  `/opt/otaku/data` (uid 1000) = otaku's home; set after the first launch:
  `configs/providers.toml` `[generic] url = "http://127.0.0.1:9292/v1"` (llama-swap: its listing
  carries `context_length` 262144 — through LiteLLM otaku saw no window and cut every story to its
  8192 default; otaku's `[llamacpp]` provider is NOT usable on llama-swap: the listing's `status`
  makes it act as a llama.cpp router and `POST /models/load`, a 404, so a cold q4u never loads),
  `configs/state.toml` `writing = "generic/q4u"`, `configs/config.toml`
  `max_context = 65536` (prefill is ~3500 tok/s, and once a long story drops middle messages each
  turn re-reads from there: 64K ≈ 19 s worst case; 196K would be ~57 s). `configs/models.toml`
  `[q4u]` = Qwen4's thinking-mode sampler from its model card (`temperature 1.0, top_p 0.95,
  top_k 20, min_p 0.0, presence_penalty 0.0, repetition_penalty 1.0`), `think = "high"` (the
  model's default; ~5 s a turn), `max_tokens 16384` (card: give `high` thinking 8K+); set through
  `PATCH /api/providers/generic/models/q4u/settings` (models.toml is keyed by bare model name). If long stories start looping, raise
  `presence_penalty` (card: 0–2; high values can mix languages). otaku reaches llama-swap
  directly (no LiteLLM key gate — llama-swap is LAN/tailnet-open anyway). The Generic provider
  never learns capabilities, so otaku sends no pictures to q4u. **Not backed up off the box** (rig restic is CachyOS-only; otaku keeps 7
  daily DB snapshots in `data/database/backups/`).
- `/opt/whisperx/.env` (0600) — `HF_TOKEN` (vault `ai_stack.hf_token`, pyannote gated models);
  `/opt/whisperx/cache` (3 GB) — Whisper/align/pyannote weights, re-downloaded on first use if lost.
- `C:\llm\models\q4u` (57 GB) and `C:\llm\llama\{llama.cpp,llama-swap}` — re-fetch with the two scripts.

## Rebuild from scratch

1. Console, elevated: `irm http://<mac>:8765/bootstrap-ssh.ps1 | iex` (serve this dir from the Mac).
2. Strata: verify + run the installer (`install.ps1` from the release; check its sha256 against
   the release page), `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, put the key file,
   write `%APPDATA%\Strata\run-defaults.json` = `{ "lazy_load": true }`, copy the two
   `strata/` scripts, run `install-strata-task.ps1`, `Start-ScheduledTask \rig\rig-strata`
   (first run downloads ~89 GB: model 83.6 + draft layer 5.2).
3. WSL: copy `wsl/*`, run `apply-wsl.ps1`, copy `wsl.conf`, `wsl --shutdown`, start `\rig\rig-wsl`.
   In Ubuntu: docker-ce + compose plugin + nvidia-container-toolkit from their apt repos,
   `/etc/docker/daemon.json` = `{"features":{"cdi":true}}` + json-file log caps,
   `nvidia-ctk cdi generate --mode=wsl --output=/etc/cdi/nvidia.yaml`, the rshared unit,
   user `btabaska` uid 1000 in group docker. Remove `credsStore` from `~/.docker/config.json`
   (Docker Desktop leftover) and keep Docker Desktop's WSL integration **off**.
4. Gateway: `/opt/ai-gateway` = the three files + `.env` + `pgdata` (uid 70, 0700), `docker compose up -d`.
5. Worker: NAS creds + fstab lines, checkout + `.env` + `data/`, `ops/rig/up.sh`.
6. llama-swap + q4u: `llama/fetch-runtime.ps1`, `llama/fetch-q4u.ps1`, copy the `llama/` files to
   `C:\llm\llama\`, run `install-llama-swap-task.ps1`, `Start-ScheduledTask \rig\rig-llama-swap`.
7. otaku: clone the tag to `/opt/otaku/src`, compose + `.env`, `docker compose up -d --build`, the
   three config edits above, `docker compose restart`.

## Gotchas

- **llama-swap on Windows:** it splits `cmd` POSIX-style, so paths in `llama-swap.yaml` use forward
  slashes (backslashes are eaten). Windows does not end children with their parent: a killed
  llama-swap leaves `llama-server.exe` holding the card, so `llama-swap-serve.ps1` clears leftover
  `llama-server.exe` and Strata-shim processes before it starts. Unload all = `GET /unload`.
- **Qwen4's stock template raises on any `reasoning_effort` outside `xhigh/high/low/off`** — OpenAI's
  `none/minimal/medium` (otaku's "off" is `none`) came back as HTTP 500. `q4u-chat-template.jinja`
  (`--chat-template-file`) maps them; re-extract the base from `/upstream/q4u/props` if the GGUF changes.
- **A docker bind-mounted file keeps the old inode:** after `install`-ing a new
  `litellm-config.yaml`, `docker compose up -d` does not notice — use `--force-recreate litellm`.

- **The CachyOS root no longer mounts normally** (2026-12-07): its btrfs tree-log is
  corrupt (`btrfs_replay_log … errno=-5`, `corrupt 12`). Read-only access works with
  `wsl --mount \\.\PHYSICALDRIVE2 --partition 2 --type btrfs --options "ro,rescue=nologreplay,subvolid=5"`.
  Booting CachyOS needs `btrfs rescue zero-log` first (drops the last un-replayed fsyncs).
- **Two worker databases.** CachyOS's `~/retro-cable-worker/ops/rig/data/retro-cable.db` is
  frozen at 2026-12-07 10:47. Before the CachyOS worker runs again, copy the WSL one back
  (or stop that container): a stale DB re-encodes and mis-tracks deleted Live TV sources.
- `nvidia-smi` under WDDM reports 11-16 % "utilization" at idle P8 clocks (Windows' own GPU
  counters: desktop <1 %), above retro-cable's default idle bar of 10, so `auto` never picked
  NVENC. Fixed by retro-cable PR #31 (`RC_GPU_MAX_UTIL`, 25 here): verified idle -> nvenc,
  Strata loaded (~1.2 GiB VRAM free) -> x264.
- WSL's page cache fills whatever `memory=` allows (the worker reads video over CIFS). At
  10 GB it starved Strata out of its full resident-RAM mode; the cap is 5 GB.
- Strata's run config (`%LOCALAPPDATA%\Strata\launch\iq3_s-128k.json`) is rebuilt on every
  launch. The CachyOS hand flags go in through `--set resident-experts=on --set
  vram-reserve-mib=1200` in `strata-serve.ps1`; `lazy_load` through `run-defaults.json`.
- The scheduled tasks are S4U (no stored password) at **highest** privileges and priority
  4 (Normal): Below-normal throttles Strata's expert load ~25x, and without highest
  privileges the task loses `SeLockMemoryPrivilege`.
- `ssh` under Windows has no `USERDOMAIN`; use `[Security.Principal.WindowsIdentity]::GetCurrent().Name`.
- Docker Desktop is still installed; its Ubuntu integration is off (`settings-store.json`).
  Turning it back on would shadow docker-ce's socket.
- **Tailscale** 1.106.4 (2026-12-08): node `rig-win` (`rig-win.tailb31641.ts.net`, 100.115.83.17),
  `tag:server` (no key expiry), unattended (up with nobody logged on), `--accept-routes=false`. The
  Mac `rig-win` alias uses the tailnet name; the mini's stays on the LAN IP. sshd, 4000, 9292 and
  9600 allow `100.64.0.0/10`; the Tailscale adapter is a Private network. Re-login if ever needed:
  `tailscale up --unattended --hostname=rig-win --advertise-tags=tag:server --accept-routes=false`.
- Logon autostart of **Steam, Discord, Epic Games Launcher and Docker Desktop is disabled**
  (2026-12-07, operator request, for Strata's RAM): `03` flags under
  `HKCU\…\Explorer\StartupApproved\Run`, as Task Manager's Startup tab writes them, so it
  holds even when an app rewrites its `Run` value. Re-enable in Task Manager → Startup apps.
  Battle.net still autostarts.
