# rig — Windows 11 mode (rig-win-01…05)

The rig dual-boots. **CachyOS** (WD SN770, disk 2) is the original host. **Windows 11 IoT
Enterprise LTSC** (WD SN850X, disk 0, `C:`) is the second mode, built 2026-12-07 because
the CachyOS drive keeps hard-locking the box (fix-20 / fix-83 btrfs corruption). Same NIC,
same IP (`192.168.10.12`, DHCP reservation by MAC). Windows mode covers what the fleet needs
from the rig:

| need | Windows mode | CachyOS twin |
|---|---|---|
| Strata (Qwen3.8-Flash-Next IQ3_S) | **native Windows Strata**, task `\rig\rig-strata`, `127.0.0.1:8090` | `strata` container |
| LiteLLM `:4000` + llama-swap `:9292` | WSL2 docker (`/opt/ai-gateway`), **every text alias → strata** | full local-ai-tooling stack |
| retro-cable transcoding | WSL2 docker, same `ops/rig/compose.yml`, NVENC via CDI | same compose on the host |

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
| Mac | `ssh rig-win` (Windows OpenSSH, key `homelab-maint`, PowerShell login shell; `HostKeyAlias rig-win` keeps the Windows host key apart from CachyOS's). WSL: `ssh rig-win 'wsl.exe -d Ubuntu -u root -- bash -s' <<'EOF' … EOF` (pipe scripts: PowerShell mangles nested quotes). |
| mini | `ssh rig-win` — the `mini-verification` key is **forced-command**: it can only print the WSL container names (`containers-manifest-rig-windows`). |

## Files (repo → live)

| repo | live | applied by |
|---|---|---|
| `bootstrap-ssh.ps1` | — | once, at the console (`irm … \| iex`, elevated): OpenSSH (key-only, LAN+tailnet), ping, 24/7 power, Fast Startup off |
| `strata/strata-serve.ps1` | `C:\llm\strata\strata-serve.ps1` | task `\rig\rig-strata` at boot (+60 s) |
| `strata/install-strata-task.ps1` | `C:\llm\strata\` | once (elevated): Lock-pages-in-memory right, Defender exclusion `C:\llm`, registers the task |
| `wsl/wslconfig` | `%USERPROFILE%\.wslconfig` | `apply-wsl.ps1`, then `wsl --shutdown` |
| `wsl/apply-wsl.ps1` | `C:\llm\wsl\` | once (elevated): `.wslconfig`, Hyper-V firewall rule `rig-wsl-ai-in` (4000/9292 from LAN+tailnet), task `\rig\rig-wsl` |
| `wsl/wsl.conf` | Ubuntu `/etc/wsl.conf` | copy; systemd on, Windows PATH off, `mountFsTab=false` |
| `wsl/make-rshared.service` | Ubuntu `/etc/systemd/system/` | `systemctl enable --now` (docker `rslave` binds need `/` shared) |
| `wsl/ai-gateway/{compose.yaml,litellm-config.yaml,llama-swap-config.yaml}` | Ubuntu `/opt/ai-gateway/` | `docker compose up -d` |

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

## Gotchas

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
- Logon autostart of **Steam, Discord, Epic Games Launcher and Docker Desktop is disabled**
  (2026-12-07, operator request, for Strata's RAM): `03` flags under
  `HKCU\…\Explorer\StartupApproved\Run`, as Task Manager's Startup tab writes them, so it
  holds even when an app rewrites its `Run` value. Re-enable in Task Manager → Startup apps.
  Battle.net still autostarts.
