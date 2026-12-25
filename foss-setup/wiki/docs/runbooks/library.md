# Homelab library (library.tabaska.us)

Built 2026-12-23 (`lai-32`). One MCP endpoint on the mini that **Hermes Desktop** and **omp** use to:

- search, read and clip the **Chapo Trap House 2026** archive (119 episodes, ~164 h, Whisper transcripts)
- **store and recall** reference material (`library_save` / `library_search` / `library_read` / `library_delete`)
- reach the other LAN sources: **Kiwix** (NAS), the **homelab wiki**, the **offline maps** geocoder (photon),
  and **SearXNG**

It runs on the mini, not the rig, so it works whichever OS the rig is booted into. (The older
openzim-mcp / fleet-mcp lanes live on CachyOS and are down in Windows mode.)

## How it fits together

```
Mac: queue.py (WhisperX on rig-win) ─► ~/PodcastArchive/chapo-2026/{transcripts,index.sqlite}
        │ nightly.sh 22:30 rsync
        ▼
mini /srv/podcast-archive/chapo-trap-house/2026/{audio/*.mp3, transcripts/, index.sqlite}
        │ read-only bind /archive
        ▼
library container (stacks/library, edge network, :8080, no host port)
  /mcp            ◄── Hermes (mcp_servers.library) / omp (mcp.json "library") — bearer token
  / /chapo/<slug>?t=N /audio/… /clip.mp3 /notes/<id>   ◄── browsers (LAN + tailnet only)
  data/library.sqlite   saved references (back up with the stack)
  data/clips/           clip cache, pruned after 14 days
  data/zim/             nightly ZIM build
        │ library-zim.timer 04:40 → ship-zim.sh → ssh nas 'cat >' /volume1/zim
        ▼
NAS kiwix-library-refresh.sh 05:15 → Kiwix book "Tabaska Library" (tabaska_en_library)
```

## Where things live

| What | Where |
|------|-------|
| Stack | mini `/opt/stacks/library` (mirror `configs/docker-stack/stacks/library/`) |
| Caddy vhost | `library.{$DOMAIN}`: `local_tls`, aborts anything not in `private_ranges` or `100.64.0.0/10` |
| Token | vault `library.mcp_token` → mini `/opt/stacks/library/.env`, Mac `~/.hermes/.env` (`LIBRARY_MCP_TOKEN`), Mac `~/.zshenv` (omp expands `${LIBRARY_MCP_TOKEN}`), mini `/etc/verification/env` |
| Hermes | `~/.hermes/config.yaml` `mcp_servers.library` (`lazy: true`, `tools.exclude: [web_search]`), skills `media/chapo-corpus-search-cut` + `research/homelab-library`; `web.search_backend: searxng` + `SEARXNG_URL` makes the built-in web search use SearXNG; `web.extract_backend: keenable` keeps page reads working |
| omp | `~/.omp/agent/mcp.json` `library` (http) |
| ZIM timer | `configs/host/mini/library-zim/` → `/etc/systemd/system/library-zim.{service,timer}` |
| Checks | `verification/checks.d/library.yaml`: `library-chapo-e2e`, `library-sources-e2e` (fast), `library-zim-served` (daily) |

## MCP tools

| Tool | Does |
|------|------|
| `chapo_search` | FTS5 over every Whisper segment (prefix match, `exact_phrase` option, optional `episode`); merges hits within 20 s into windows with context text, `listen_url`, `clip_url` |
| `chapo_transcript` | timestamped text of one episode (number, slug or title words), `start`/`end`, pages at ~20k chars |
| `chapo_episodes` | the episode list with links |
| `chapo_clip` | one MP3 from one or more `{episode,start,end}` bits, snapped to segment edges, ≤ 60 min |
| `library_save` / `_search` / `_read` / `_delete` | saved references (SQLite FTS5); in the ZIM the next morning |
| `kiwix_books` / `kiwix_search` / `kiwix_read` | the NAS Kiwix library; pass `book` (all-books search takes ~30 s) |
| `wiki_search` / `wiki_read` | the wiki's mkdocs `search_index.json`, cached 1 h |
| `maps_geocode` / `maps_reverse` | photon (US extract), returns `maps.tabaska.us/#16/lat/lon` links |
| `web_search` | SearXNG JSON (omp uses it; Hermes excludes it and uses its native SearXNG backend) |

## Common jobs

```bash
# health: episode/segment/note counts + last ZIM build
curl -s https://library.tabaska.us/healthz

# redeploy after a code change (edit the repo mirror, then)
rsync -a --exclude __pycache__ foss-setup/configs/docker-stack/stacks/library/ mini:/opt/stacks/library/
ssh mini 'cd /opt/stacks/library && docker compose up -d --build'   # app/ is bind-mounted: a code-only change needs just `docker restart library`

# build + ship the ZIM now, then let Kiwix pick it up without waiting for 05:15
ssh mini 'sudo systemctl start library-zim.service; journalctl -u library-zim -n 5 --no-pager'
printf '%s\n' "$NAS_SUDO_PW" | ssh nas 'sudo -S -p "" sh /volume1/docker/kiwix/kiwix-library-refresh.sh'

# run the checks the way the runner does
ssh mini 'cd /opt/verification && sudo -u btabaska bin/run-checks.sh --host library --no-notify'
```

## Gotchas

- **Whisper prompt echo.** `queue.py` gives Whisper an initial prompt of names. Over near-silence Whisper writes
  it back out as speech ("Guests, Patreon, the DMs, the Fed, AOC, Mamdani."), about 290 segments in 40 episodes.
  `store.clean()` strips that run at read time and `chapo_search` drops hits that matched only the echo
  ("mamdani" went 139 → 33 real windows). The stored transcripts are untouched.
- **The mini index is a copy.** The Mac's `~/PodcastArchive/chapo-2026/index.sqlite` is canonical; the mini
  gets it at 22:30. The server opens it `mode=ro` per call, so a fresh rsync is seen at once.
- **Kiwix can't hot-add.** A new ZIM appears only after the NAS refresh restarts kiwix-serve. The ZIM filename
  carries the build minute, so every build changes the ZIM set and the refresh always notices.
- **MCP 2.x.** `mcp==2.4.1` renamed FastMCP to `MCPServer` (`mcp.server.mcpserver`). The app runs
  `stateless_http=True, json_response=True`, so client sessions survive container restarts, and sets an explicit
  `allowed_hosts` list (DNS-rebinding protection is on).
- **Hermes picks up config without a restart.** The gateway reconciles `mcp_servers` on config change and reads
  `.env` values through its config layer, so no restart is needed (and a restart would cut off a live chat).
- **SEARXNG_URL steals web_extract.** With `SEARXNG_URL` in `~/.hermes/.env`, Hermes autodetect picks SearXNG for
  `web_extract` too, and SearXNG is search-only ("SearXNG is a search-only backend and cannot extract URL content").
  From 12-23 to 12-25 every page read failed that way. `web.extract_backend: keenable` (keyless free tier) pins page
  reads back to Keenable; keep it next to `search_backend: searxng`.
- **Paid audio.** The archive is the Patreon feed. Keep the vhost LAN/tailnet-only and never commit transcripts
  or the manifest (the manifest's enclosure URLs carry the feed token).
