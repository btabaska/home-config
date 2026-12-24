# Retro Cable (tv.home.tabaska.us)

Retro Cable (retro-cable-01, 2026-11-01): Bay Area cable TV as it was on today's
date in any year 1990–2010 — a browser SPA plus a deterministic scheduling API.
**https://tv.home.tabaska.us** (LAN only), also on the Homepage **Media** group.

It is **not** an `/opt/stacks` stack. Its own private repo
(`btabaska/retro-cable`) owns the compose, deploy and rollback; this repo only
owns the Caddy vhost, the Homepage tile, the catalog row and the checks.

## What it's wired to

```
LAN browser ── tv.home.tabaska.us (AdGuard *.tabaska.us wildcard → mini .2)
   └─▶ caddy (local_tls, abort if not private_ranges)
         └─▶ retro-cable-web:80   (edge network alias; Caddy file_server SPA, proxies /api)
               └─▶ retro-cable-api-1 :8000 (retro-cable_default network)
```

| thing | where |
|-------|-------|
| checkout | mini `/opt/retro-cable` (branch `ops/mini-deploy` until retro-cable PR #3 merges, then `main`) |
| compose | `/opt/retro-cable/ops/compose.yml` (+ `compose.build.yml` when building from source) |
| host settings | `/opt/retro-cable/ops/.env` — `RC_WEB_PORT=8095` (published on **127.0.0.1 only**), `RC_DATA_DIR`, `RC_MEDIA_DIR`, `RC_IMAGE_SOURCE` |
| data | `/opt/retro-cable-data` (DB) — **not** in mini restic `BACKUP_PATHS` (empty as of 2026-11-01; add it once it holds state) |
| containers | `retro-cable-api-1`, `retro-cable-web-1` (in `verification/coverage/mini.containers`) |
| vhost | Caddyfile block `tv.home.tabaska.us` — source of truth is retro-cable `ops/caddy/retro-cable.caddy`; keep the two identical |

The `:8095` loopback publish is deliberately absent from
`verification/assets/expected-listeners/mini.ports`: the listener-drift
baseline only tracks all-interface binds.

## Deploy / roll back

```bash
ssh mini
cd /opt/retro-cable && git pull                       # on the deployed branch
ops/deploy.sh sha-$(git rev-parse --short=7 HEAD)     # snapshot DB, pull/build, start, smoke, auto-rollback on failure
ops/rollback.sh                                       # restore previous version + its DB snapshot
```

`RC_IMAGE_SOURCE=build` builds images from the checkout (the GHCR packages are
private). Once a `read:packages` PAT is in the vault and `docker login ghcr.io`
is done as btabaska on the mini, drop that line from `ops/.env` so deploys pull.

Never recreate the `caddy` container for a vhost change — edit the Caddyfile
in place (it is a single-file bind mount; `sed -i` breaks the inode), then:

```bash
docker exec caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker exec caddy caddy reload   --config /etc/caddy/Caddyfile --adapter caddyfile
```

## Live TV downloads (sonarr-livetv / radarr-livetv)

Shows that Retro Cable needs but Plex doesn't have are downloaded by two
*arr twins in the NAS media stack, never by the Plex Sonarr/Radarr
(operator decision 2026-11-07, `retro-cable-02`).

| | sonarr-livetv | radarr-livetv |
|---|---|---|
| UI | `http://192.168.10.4:8990` | `http://192.168.10.4:7879` |
| Root folder | `/tv` = `/volume1/LiveTV/sources/tv` | `/movies` = `/volume1/LiveTV/sources/movies` |
| Deluge label | `sonarr-livetv` → `files/tv-livetv` | `radarr-livetv` → `files/movies-livetv` |
| Keys / login | vault `arr_api_keys.sonarr_livetv`, `arr_ui.sonarr_livetv` | vault `arr_api_keys.radarr_livetv`, `arr_ui.radarr_livetv` |

- **Out of Plex by construction:** the LiveTV share has a `.plexignore` of
  `*` and no Plex library points at it. The twins can't see `/volume3/tv` or
  `/volume2/movies`.
- **Not Seerr servers.** Seerr keeps one status per title, so a Live TV
  request there would block or mislabel a later Plex request. Retro Cable
  adds series and movies to the twins directly by API. Seerr stays Plex's
  request front end, and Retro Cable's TMDB proxy for air dates.
- **Profile `LiveTV SD`:** SD qualities rank above a 720p fallback, with no
  upgrades. Everything is re-encoded to 480p HEVC anyway.
- **The rig worker runs in either rig OS** (CachyOS host docker, or WSL2 docker in
  [Windows mode](rig-windows-mode.md), with `RC_GPU_MAX_UTIL=25`). Check `retro-cable-worker-progress`
  watches `progress.json` at the LiveTV root in both.
- **Originals are deleted** by the rig worker once the HEVC copy passes its
  whole-encode check. *Unmonitor deleted* is on in both twins, so Sonarr and
  Radarr don't fetch the file again. Plex's folders are never touched.
- Indexers come from Prowlarr (fullSync apps *Sonarr LiveTV* / *Radarr
  LiveTV*). Unpackerr runs them as instances 1 (env in compose, keys in
  `.env`).
- **Checks:** `sonarr-livetv-pipeline-health` and
  `radarr-livetv-pipeline-health` cover plumbing health, and the root folder
  must be the LiveTV one.
- **Trap:** a fresh Radarr health list can stay stale from startup while
  `radarr.servarr.com` returns 521, because the update check throws and aborts
  `CheckHealth`. Restarting the container recomputes it.

## Lifting a Retro Cable title into Plex

Only on Brandon's ask: putting a Retro Cable show into Plex reverses the rule at
the top of this section, so it is his call and not an agent's (first case:
30 Rock, 2026-12-23).

- The usable files are the rig worker's output at
  `/volume1/LiveTV/tv/<slug>/sNN/<slug>-sNNeNN.mp4` (480p HEVC, ~160 MB for a
  22-minute episode, one `.json` sidecar each). `sources/` is empty afterwards,
  because the worker deletes originals, so never copy from there.
- The `<slug>` numbering already matches TheTVDB, since the twins fetched it from
  TVDB. For episode titles read a copy of the twin's DB
  (`/volume3/fast/docker/sonarr-livetv/config/sonarr.db` **and** its `-wal`, or
  the rows look stale) and query `Episodes`.
- Target layout: `/volume3/tv/<Title> (YYYY)/Season NN/<Title> - SNNEN - <TVDB
  title>.mp4`. Sonarr's title token strips apostrophes and accents and turns `:`
  into ` -`, so match that. Plex's scanner and Jellyfin both take the name as is,
  and the folder matches the Plex Sonarr series path, so a later folder rescan
  adopts the files instead of re-grabbing them.
- Stage inside the Plex root (`/volume3/tv/.livetv-staging/`) with a
  `.plexignore` of `*` in that folder so Plex never indexes partial files, verify
  every staged size against the source, then `mv` into place. Same volume, so the
  move is a rename rather than a second 16 GB write.
- Leave every new season dir at `755`. Do not tighten it to `770`. Plex runs on
  this box as user `PlexMediaServer` (groups `PlexMediaServer`, `synopkgs`,
  `videodriver`), which is **not** in `users`, and it reaches `/volume3/tv`
  through the ACL that the folders created earlier carry (they show `+` in
  `ls -ld`). A dir created fresh by a lift script inherits no ACL, so `770`
  locks Plex out of it entirely. The failure is invisible: the folder scan still
  inserts `directories` rows for the seasons, but creates zero `media_parts`, and
  the next section refresh then purges the whole show. Caught on
  2026-12-24 (Pokémon S01-S03): 4.5 hours of `leafCount` 0, `directories` rows
  present, `media_parts` count 0 for the path, and the already-imported 1080p
  episode dropped out too. `chmod 755` on the three season dirs plus a folder
  refresh produced all 156 `media_parts` inside 60 seconds.
- Test readability as Plex before blaming the scanner:
  `su -s /bin/bash PlexMediaServer -c "ls '<season dir>' | wc -l"`. If that
  prints nothing where `ls` as root prints files, it is the mode, not Plex.
- Verify through Plex, not by eye: refresh the TV section
  (`POST /library/sections/<tv key>/refresh`), compare per-season `leafCount`
  against the file counts, then take a part `key` from an episode and do a
  `Range: bytes=0-1048575` GET expecting `206`, with Plex's `size` equal to the
  on-disk size.
- Plex Sonarr (8989) does not need the series at all for this, and adding one
  over its API is how you end up debugging Sonarr instead of shipping media. One
  POST hung with no reply, its retry reported *already added*, and the app
  process died shortly after. Two things that turned out to be separate:
  `database is locked` (`code = Busy (5)`) on this box is chronic, 36 hits in one
  day's log and 160 in a single rotated file, first occurrence 18:35 that same
  day, hours before the series add, so it is the spindle IO contention and not
  the API call. And the app recovers by itself: the log shows hard deaths (no
  shutdown line) with fresh `Starting Sonarr` at 21:46:30 and 22:13:57, then a
  clean `Application is shutting down...` at 22:26:14 followed by
  `Now listening` at 22:26:55. It answered 200 again within half an hour with no
  operator action, so read the tail of `sonarr.txt` before asking to restart the
  container.
- The series row that add left behind is worth knowing: `monitored=false` at the
  series level while every season row says `monitored=true`, quality profile
  `Any`, and zero episode files even though 102 mp4 sit in its path. Sonarr
  ignores it for RSS (no grabs, empty queue) and does not manage those files. If
  the entry ever gets monitored, it will hunt 200 episodes of its own. Either
  delete the row and let Plex own the copy, or scan the folder and import the
  files before touching the monitor switch.
- 30 Rock landed as seasons 1-5, 102 files, 16.5 GB, and Plex shows
  21/15/22/22/22. Season 5 file `E20` is the 42-minute `100` special (both parts
  in one file), so there is no separate `S5E21`, and seasons 6-7 never went
  through Retro Cable at all.

## Checks

Both run from the mini through the real consumer path (AdGuard → Caddy TLS →
web → API), in `verification/checks.d/mini-services.yaml`:

- `retro-cable-health` (fast tier) — `/api/health` returns `"status":"ok"`.
- `retro-cable-version` — `/api/version` parses with a version and a ≥7-char
  commit, and `/` serves the SPA shell (`id="root"`).

## Troubleshooting

- **502 from tv.home** — `docker ps | grep retro-cable`; confirm Caddy can
  reach it: `docker exec caddy wget -qO- http://retro-cable-web/api/version`.
  If that fails, the web container lost its `edge` network alias — redeploy
  with `ops/deploy.sh`.
- **Connection reset / empty reply** — you are not on a private range (the
  `@not_lan` matcher aborts). Expected off-LAN. Never add a port forward.

- **`/api/health` ok but `/api/version` fails** — the API is up but the
  build is broken or stale; check `docker logs retro-cable-api-1` and roll back.
- **Cert error** — `local_tls` is Let's Encrypt via Cloudflare DNS-01; check
  `docker logs caddy | grep tv.home`.

!!! warning "LAN-only is LAN + tailnet in practice"
    Caddy publishes :443 through docker-proxy, so requests arriving on the
    mini's **tailnet** address (100.x / fd7a:…) reach Caddy with source
    `172.25.0.1` (the `edge` bridge gateway) — inside `private_ranges` — and
    the abort does **not** fire (verified 2026-11-01). WAN is genuinely closed
    (no :443 forward, no public DNS). Real LAN clients keep their IP. To make
    it strictly LAN, change the matcher to `not remote_ip 192.168.10.0/24` in
    retro-cable `ops/caddy/retro-cable.caddy` **and** here, or disable the
    docker userland proxy on the mini (4–7AM window).
