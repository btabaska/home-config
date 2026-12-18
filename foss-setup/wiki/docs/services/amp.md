# amp

**RETIRED 2026-09-10 (retire-gaming-02) — AMP + MinecraftCross01 stopped; world archived to amp-minecraftcross01-final-20260910.tar.gz (rig + NAS + B2); 30-day grace, deletion in retire-gaming-03, revival via compose up -d.**

AMP (CubeCoders) game panel — containerized so it never touches the CachyOS host (ImageGenius image).

| | |
|---|---|
| **Host** | [rig](../hosts/rig.md) |
| **URL** | — (no web UI / not proxied) |
| **Source** | `foss-setup/configs/gaming/amp/compose.yaml` |
| **Notes** | Caddy vhost removed 2026-12-18. RETIRED 2026-09-10 (retire-gaming-02) — stopped; world archived to amp-minecraftcross01-final-20260910.tar.gz (rig + NAS + B2). 30-day grace, deletion in retire-gaming-03, revival via compose up -d. CubeCoders AMP game panel (MinecraftCross Java+Bedrock instance). Licence is hostname-pinned — never change the compose hostname casually. |

## About

> **RETIRED 2026-09-10 (retire-gaming-02, temporary).** AMP +
> MinecraftCross01 stopped; world archived to
> amp-minecraftcross01-final-20260910.tar.gz (rig + NAS + B2, sha256 in
> progress.json). Checks disabled; 30-day grace — deletion in
> retire-gaming-03, revival via `compose up -d`. Everything below
> describes it as it was.

CubeCoders AMP game panel running on the 24/7 `rig` (192.168.10.12) as the ImageGenius container `ghcr.io/imagegenius/amp:latest`, deployed from `foss-setup/configs/gaming/amp/compose.yaml` at `/opt/stacks/amp` (its Caddy vhost was removed 2026-12-18). It runs the ADS module (the panel that provisions/monitors game instances) plus a `MinecraftCross01` Java+Bedrock (Geyser) instance, exposing `8080` (web panel), `25565/tcp` (Java), `19132/udp` (Bedrock) and `8000-8010/udp` for provisioned games. Runs as the `abc` user and driven via the `ampinstmgr` CLI; the base Alpine image ships no Java, so `openjdk21-jre-headless` is added via the `linuxserver/mods:universal-package-install` DOCKER_MOD and Minecraft 26.x additionally uses a persisted Temurin musl Java 25 at `/config/java/jdk-25.0.3+9-jre` behind a `java25-paperfix.sh` wrapper. The critical decision: AMP's licence is machine-id-bound, so both `hostname: c5f46f35aee3` AND `mac_address: 5e:c4:36:bf:b4:43` are pinned in compose — and empty-server sleep-mode is disabled because Bedrock clients cannot wake a sleeping server. Backups (fix-34): MinecraftCross01 takes an hourly local zip into `Backups/` with `Limits.MaxBackupCount=24` + `Limits.ReplacePolicy=ReplaceOldest` ("Delete Single Oldest") — a rolling 24 h of restore points (~7 G). The policy must NEVER be `DoNothing`: paired with a count limit it silently refuses every backup once the limit fills (H10 froze backups for 5 days with only a log-line warning). The zips are a local-only convenience tier — restic deliberately excludes `instances/*/Backups` (compressed zips dedup terribly and once bloated B2 by ~12 G) and snapshots the live world dir nightly instead. Guarded by `game-amp-backup-fresh`, `game-amp-backup-policy` and the restic-snapshot-hygiene BLOAT scan.

## Containers

| Service | Image (pinned) | Ports |
|---|---|---|
| `amp` | `ghcr.io/imagegenius/amp:latest` | `8080:8080`, `8000-8010:8000-8010/udp`, `25565:25565`, `19132:19132/udp` |

## Volumes

| Service | Volume |
|---|---|
| `amp` | `./config:/config` |

## Troubleshooting

- **After a `compose up` recreate or a Docker daemon restart both instances die with NoMatchingMachineId / exit 32 NO_LICENCE despite Start-on-Boot.** — AMP's machine fingerprint includes BOTH hostname and MAC; Docker 26+ assigns a random MAC per (re)start. Keep `hostname: c5f46f35aee3` and `mac_address: 5e:c4:36:bf:b4:43` pinned in compose (never change casually). If the licence still breaks, reactivate: `ssh rig 'sudo docker exec -u abc amp ampinstmgr reactivate <Instance> <key>'` (key: vault `cubecoders_amp.license_key`).
- **Server appears to go to sleep and Bedrock clients cannot reconnect / wake it.** — AMP's empty-server sleep-mode is a trap for Bedrock — it must stay disabled. The rig is 24/7 so there is no reason to sleep; leave sleep-mode off in the instance settings.
- **Minecraft (Paper 26.x) instance fails to launch or logs a bad-flag error about `--log-strip-color`.** — Paper 26.x removed `--log-strip-color` but AMP's module still passes it. The instance's Java.JavaVersion must point at the wrapper `/config/java/java25-paperfix.sh` (which strips the flag and invokes the persisted Temurin musl Java 25 at `/config/java/jdk-25.0.3+9-jre`), not at a raw jdk binary.
- **`ampinstmgr: /usr/lib/libstdc++.so.6: no version information available` spam in the logs.** — Benign — this is a cosmetic linker warning from the ImageGenius Alpine build and does not affect AMP or the instances (both Main and MinecraftCross01 run normally alongside it). No action needed.

## Operations

```bash
ssh rig 'cd /opt/stacks/amp && sudo docker compose ps'
ssh rig 'cd /opt/stacks/amp && sudo docker compose logs --tail 50'
ssh rig 'cd /opt/stacks/amp && sudo docker compose pull && sudo docker compose up -d'
```

Update procedure: [Runbooks → Update images](../runbooks/update-images.md). Full add/change loop: [Runbooks → Add a service](../runbooks/add-a-service.md).

*Generated by `scripts/docs/gen-wiki-services.py` — do not edit by hand; edit the compose file and regenerate.*
