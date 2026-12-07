# Rig in Windows mode

The rig dual-boots. When it runs **Windows 11** instead of CachyOS, it still serves the two
things the fleet needs from it:

- **Strata (Qwen3.8-Flash-Next IQ3_S)** behind the same LiteLLM `:4000` and llama-swap
  `:9292` on `192.168.10.12`. **Every text model name routes to `strata`** (`q38`, `chat`,
  `chat-fast`, `chat-creative`, `utility`, the roleplay names, and the CachyOS llama-swap
  ids such as `dolphin-venice-24b`). Clients keep their names and keys.
- **Retro Cable transcoding**: the same worker container, converting into the NAS LiveTV
  share (NVENC while the card is idle, x264 while Strata holds it).

Everything else on the rig (OWUI, vision, embeddings, ComfyUI, Immich ML, game servers,
fleet-mcp, Syncthing, restic) runs only on CachyOS. Its checks are **skipped** while the
rig is in Windows, not failed (see Monitoring). Built 2026-12-07 (`rig-win-01`…`05`);
rebuild steps and every file: `foss-setup/configs/host/rig-windows/README.md`.

## How it fits together

```
LAN / mini Caddy (llm.tabaska.us) / Hermes / journaling / retro-cable station manager
   │
   ▼  192.168.10.12  (WSL2 mirrored networking: WSL listeners are on the Windows IP)
 ┌─ WSL2 Ubuntu 24.04 (docker-ce, systemd) ───────────────────────────────┐
 │  litellm :4000  ──►  llama-swap :9292  (`strata` shim: POST /load, ttl 30 min)
 │  litellm-db (postgres, 127.0.0.1)                     │                │
 │  retro-cable-rig-worker-1  (NVENC via CDI)            │                │
 │      NAS: tv ro, movies ro, LiveTV rw (CIFS automount)│                │
 └───────────────────────────────────────────────────────┼────────────────┘
                                                         ▼ 127.0.0.1:8090
                         native Windows Strata (task \rig\rig-strata, lazy, key required)
```

| what | where |
|---|---|
| Strata data | `C:\llm\strata` (models, pack, draft layer, logs, `secrets\strata.key`) |
| Strata launcher | `C:\llm\strata\strata-serve.ps1`, task `\rig\rig-strata` (boot +60 s) |
| Strata run config | `%LOCALAPPDATA%\Strata\launch\iq3_s-128k.json` (rebuilt every launch) |
| Strata engine log | `%LOCALAPPDATA%\Strata\launch\iq3_s-128k.engine.log` |
| WSL keep-alive | task `\rig\rig-wsl` (boot +30 s) |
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
- **Strata status:** `curl -s 127.0.0.1:9292/running` in WSL. Load by asking for the model;
  unload with `curl -X POST 127.0.0.1:9292/api/models/unload/strata`.
- **Restart Strata:** `strata launch --stop` (PowerShell, full path
  `%LOCALAPPDATA%\Strata\terminal\current\bin\strata.cmd`), then
  `Start-ScheduledTask -TaskPath \rig\ -TaskName rig-strata`.
- **Restart WSL services:** `wsl --shutdown`, then `Start-ScheduledTask -TaskPath \rig\ -TaskName rig-wsl`.
  The containers come back through `restart: unless-stopped`.
- **Change the gateway:** edit `configs/host/rig-windows/wsl/ai-gateway/` in the repo,
  copy to `C:\llm\wsl\ai-gateway\`, then in WSL `install` the files into `/opt/ai-gateway`
  and `docker compose up -d`.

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
- `rig-win-gateway` (quick tier) — LiteLLM liveliness 200 and llama-swap lists `strata`.
- `rig-win-strata-e2e` (daily) — a real completion with the ops-agent virtual key through
  LiteLLM → shim → Strata (`bin/rig-win-strata-e2e.sh`); unloads afterwards if it was cold.
- `containers-manifest-rig-windows` — the WSL containers equal
  `coverage/rig-windows.containers`. The mini's key is forced-command on the rig and can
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
