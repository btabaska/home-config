# Alfred

Personal-assistant PWA (repo `~/GitHub/alfred`) in front of the MacBook's Hermes Agent.
URL: **https://alfred.tabaska.us** (home network). Login password: vault `alfred.app_password`.

```
phone/browser ──https──▶ mini Caddy (alfred.tabaska.us) ──tailnet──▶ MacBook 100.81.199.6:8790
                                                                     Alfred server (launchd us.tabaska.alfred)
                                                                       │ loopback, bearer key
                                                                       ▼
                                                                     Hermes API server 127.0.0.1:8642
                                                                     (API_SERVER_* in ~/.hermes/.env)
Hermes ──MCP (127.0.0.1:8788, MCP_TOKEN)──▶ Alfred tools: feed_post, goal_*, idea_add, artifact_register, …
```

| Thing | Where |
|---|---|
| Settings (secrets) | `~/GitHub/alfred/.env` (600). Keys mirrored in vault `alfred.*` |
| Database | `~/Alfred/data/alfred.db` |
| Library files | `~/Alfred/workspace` |
| Logs | `~/Alfred/logs/server.log`, `~/Alfred/logs/nightly.log` |
| Backups | nightly 02:30 (launchd `us.tabaska.alfred.nightly`): encrypted set (app DB + workspace + Hermes home minus code/caches) to `~/Alfred/data/backups` (14) and `mini:/opt/stacks/backups/alfred` (30, then restic → B2). Restore check every Sunday. Passphrase: vault `alfred.backup_passphrase` |

## Operate

- Status: `curl -s https://alfred.tabaska.us/api/health` (shows Hermes reachability and key).
- Restart: `launchctl kickstart -k gui/$UID/us.tabaska.alfred`.
- After pulling new code: `pnpm install && pnpm build`, then restart.
- Change the login password: `pnpm hash-password`, paste into `APP_PASSWORD_HASH` in `.env`, restart, update the vault.
- Backup by hand: `scripts/backup.sh`; prove it: `scripts/restore-check.sh`; host checks: `scripts/doctor.sh`.

## Known limits

- **Down while the Mac sleeps** (it is a laptop). `alfred-health` is `info` for that reason.
- **Home network only.** `*.tabaska.us` resolves via AdGuard on the LAN; the tailnet has no split DNS
  or subnet route for it, so the phone off Wi-Fi can't resolve it (same as every other internal site).
- Hermes's API key lives in `~/.hermes/.env` and `~/GitHub/alfred/.env`; rotate both together.

## Failure → fix

| `alfred-health` says | Means | Fix |
|---|---|---|
| `ALFRED_DOWN` | Caddy got no answer | Mac asleep/off, or launchd job dead: check `server.log`, kickstart |
| `ALFRED_BAD hermes=Can't reach Hermes…` | Hermes gateway down | `launchctl kickstart -k gui/$UID/ai.hermes.gateway` |
| `ALFRED_BAD hermes=Hermes rejected the API key.` | keys differ | make `HERMES_API_KEY` (Alfred) equal `API_SERVER_KEY` (Hermes), restart both |
