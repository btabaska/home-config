#!/usr/bin/env bash
# ==============================================================================
# rclone-manual-copy.sh — the ONE scheduled rclone transfer (manual lane only)
# ==============================================================================
# Phase 2. Runs ON THE NAS (DS920+) on a schedule (e.g. every 15 min).
#
# This is the SINGLE scheduled rclone transfer in the whole system. It exists
# ONLY for the non-*arr / manual downloads lane:
#
#   Seedbox Deluge `manual` label  ->  /home/hd34/btabaska/files/manual
#   this job copies it down to      ->  /volume1/manual
#
# !!! IT MUST NEVER TOUCH THE *ARR LABEL FOLDERS !!!
# *arr-managed media (tv/movies/music/books) arrives via the LIVE rclone mount +
# the *arr import step — NOT via a scheduled copy. This job is scoped strictly to
# the `manual/` subtree so the two lanes never overlap or double-import.
#
# COPY (not move/sync): copy KEEPS the file seeding on the seedbox and is
# re-run-safe (idempotent — only new/changed files transfer). --min-age 5m skips
# files still being written. --transfers 4 bounds concurrency.
#
# THROWAWAY VARIANT (non-seeding public grabs you don't care to seed): use
#   rclone move ... --min-age 5m --transfers 4
# `move` deletes the source after a successful transfer (stops seeding, frees
# seedbox space). Only use `move` for files you deliberately do NOT want to seed.
#
# ROM PACKS ARE NOT THIS JOB'S: game packs grabbed under the `manual` label are
# pulled straight into RomM by /volume1/games/.rom-import/import-rom-packs.py.
# Every pack `src` in its rom-packs-manifest.json is excluded here, otherwise the
# same pack is written to /volume1 twice by two concurrent rclone jobs — that
# pinned the single-disk /volume1 at 100% and made Plex crawl (2026-12-14).
#
# DSM SETUP: Control Panel -> Task Scheduler -> Create -> Scheduled Task ->
#   User-defined script, User = root, repeat every 15 minutes,
#   Command = /volume1/scripts/media/rclone-manual-copy.sh
# On a systemd host instead, use a .service + .timer pair.
#
# Docs: https://rclone.org/commands/rclone_copy/
# ==============================================================================
set -euo pipefail

RCLONE="${RCLONE:-/usr/local/bin/rclone}"               # TODO: adjust (`which rclone`)
RCLONE_CONF="${RCLONE_CONF:-/root/.config/rclone/rclone.conf}"
SRC="${SRC:-seedbox:/home/hd34/btabaska/files/manual}"  # manual label folder ONLY
DST="${DST:-/volume1/manual}"
LOG="${LOG:-/var/log/rclone-manual.log}"
ROM_MANIFEST="${ROM_MANIFEST:-/volume1/games/.rom-import/rom-packs-manifest.json}"

mkdir -p "$DST"

# one anchored --exclude per ROM pack dir (glob metachars escaped for rclone)
EXCLUDES=()
if [[ -r "$ROM_MANIFEST" ]]; then
  while IFS= read -r -d '' src; do
    EXCLUDES+=(--exclude "/${src}/**")
  done < <(python3 -c '
import json, re, sys
for p in json.load(open(sys.argv[1])).get("packs", []):
    sys.stdout.write(re.sub(r"([*?\[\]{}\\])", r"\\\1", p["src"].strip("/")) + "\0")
' "$ROM_MANIFEST")
fi

exec "$RCLONE" copy "$SRC" "$DST" \
  --config "$RCLONE_CONF" \
  --min-age 5m \
  --transfers 4 \
  "${EXCLUDES[@]}" \
  --log-file "$LOG" \
  --log-level INFO
