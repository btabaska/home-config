# Pocket recorder inbox (local-only import → rig transcription → Hermes)

Built 2026-12-17. The Pocket AI voice recorder (PKT01) is used **without the Pocket app or cloud**:
recordings come off the device over Bluetooth or USB, are transcribed on the rig's WhisperX lane, and a
passive Hermes bot, **Pocket Inbox**, proposes Apple Reminders and Apple Notes for approval. The audio is
then deleted from the Mac and from the device. Only the transcripts are kept.

## How it fits together

```
Pocket (PKT01, firmware 1.8.9, paired to the Mac's own BLE key; vendor app locked out)
   │  unplugged + near the Mac: BLE download every 10 min (pocket-ble.py sync, size-verified)
   │  plugged in: USB drive "Pocket", RECORD/<YYYY-MM-DD>/<YYYYMMDDHHmmss UTC>.mp3 (copied on mount)
   ▼
launchd us.tabaska.pocket-import (StartOnMount + every 600 s) → pocket-import.sh → pocket-import.py
   │  ~/.local/share/pocket-inbox/{ledger.json, audio/, outbox.json, import.log, run.json}
   ▼
audiotool.py transcribe --engine rig ──Tailscale──▶ rig-win llama-swap :9292 whisperx lane
   │  (rig only: never the Mac fallback; rig down = audio waits and is retried every run)
   ▼
iCloud Drive/Transcripts/<date> Pocket <recorded time>/transcript.{md,txt,srt,json}
   │  Mac audio copy deleted once transcript.md exists
   ▼
hermes -p pocket-inbox cron run "Pocket import delivery" (no-agent pocket-inbox-digest.py)
   ▼
Pocket Inbox Bot Chat: "[Pocket import]" → bot reads the transcripts → proposes through the confirm gate
   │  "#4 Reminder: …", "#5 Note: …"; game/personal journal text stays in chat to copy
   │  he replies "yes" (all) or "yes 4" (only those) → confirm-gate.py run → remindctl / Apple Notes
   ▼
next run with the Pocket UNPLUGGED and in range: pocket-ble.py delete (verified by re-listing)
```

Files (live; versioned by the nightly hermes-config snapshot → Forgejo `home/hermes-config`):

| What | Where |
|------|-------|
| Bot profile (SOUL, config, skill) | `~/.hermes/profiles/pocket-inbox/` (skill `skills/pocket-inbox/`) |
| Importer, BLE helper, wrapper, plist copy, lockfile | `~/.hermes/profiles/pocket-inbox/scripts/` |
| Notes writer (dry run unless `--apply`) | `skills/pocket-inbox/scripts/notes_add.py` |
| Approval gate (verbs `reminder-add`, `note-add`; "yes 4 6" selective) | `~/.hermes/scripts/confirm_gate.py` |
| LaunchAgent | `~/Library/LaunchAgents/us.tabaska.pocket-import.plist` |
| pocket-libre (pinned `2d2094e`) + venv | `~/.local/share/pocket-inbox/{pocket-libre,venv}` |
| Device BLE key | `~/.pocket-libre/config.toml`, backed up in the vault at `pocket_recorder.*` |
| Bot evals | `~/.hermes/scripts/bot-evals/run_evals.py --only pocket-inbox` (cases I1–I5) |

## Why it is built this way

- **No USB toggle in the app any more.** Pocket removed "Web Sync / USB Mode" from the app around
  2026-11-30. The firmware still obeys the BLE command `APP&USB&1`, decoded by the open-source
  [pocket-libre](https://github.com/shahcolate/pocket-libre) (reviewed before use: no telemetry; only
  `bleak`, `click` and `rich` are installed). USB mode survives replugs.
- **Own pairing key.** After a hardware reset the device accepts the first session key it is sent. The Mac
  sent one with `pocket-libre pair`, so the Pocket app can no longer connect and nothing reaches Pocket's
  cloud.
- **Deletes only while unplugged.** While the Mac holds the USB drive, the device's BLE listing is empty.
  Ejecting does not help: the device re-presents the drive within about 2 s, which re-fires StartOnMount (an
  eject loop, hit 2026-12-17). `usb off` with the cable in does not help either. The device's own
  `pending.txt`/`sync.txt` are undocumented, so files are never deleted by hand over USB.
- **Tailscale to the rig.** Under launchd, curl to `192.168.10.12` fails in 0 ms (macOS Local Network
  privacy) even with Python allowed in the list, so the plist sets
  `AUDIOTOOL_STT_URL=http://rig-win.tailb31641.ts.net:9292/v1/audio/transcriptions`.
- **The delivery job must stay active.** `hermes cron run` refuses a paused job. Its schedule is yearly
  (`0 0 1 1 *`) and an empty outbox prints nothing, so it never messages on its own.

## Alerts (each sent once, as a line in the Pocket Inbox chat plus a notification)

| Alert | Cause | Fix |
|-------|-------|-----|
| "waited more than a day for the rig" | rig off, in CachyOS mode, or streaming (llama-swap stopped) | boot rig into Windows / end the stream; it retries by itself |
| "last Pocket import stopped partway" | a run was killed by its 4.5 h alarm or crashed; usually a macOS permission prompt (Removable Volumes or Bluetooth) | click Allow; check `import.log` |
| "not been able to use Bluetooth … for an hour" | Bluetooth off, permission revoked, or key rejected | turn Bluetooth on; Privacy & Security → Bluetooth → Python; key: see below |
| "rebuilt its Python after a Homebrew change" | the venv broke (python@3.15 removed or replaced) and `pocket-import.sh` rebuilt it | click Allow on any new permission prompts |
| "importer is broken" | venv rebuild failed (no Homebrew python@3.13–3.17, or no network for pip) | `brew install python@3.15`, then run `pocket-import.sh` by hand |

## Common tasks

```bash
D=~/.local/share/pocket-inbox; S=~/.hermes/profiles/pocket-inbox/scripts
$S/pocket-import.sh --dry-run                    # queue state, what's on the drive, plugged in or not
tail -20 $D/import.log                           # what happened
launchctl kickstart gui/$(id -u)/us.tabaska.pocket-import    # run now instead of waiting 10 min
$D/venv/bin/pocket-libre status                  # battery, firmware, storage (Pocket unplugged)
$D/venv/bin/pocket-libre usb on                  # re-enable USB mode (e.g. after a firmware change)
```

- **Rig was down, recordings waiting:** nothing to do. Every run retries the queue in `ledger.json`
  (status `copied` or `failed`).
- **Re-pair after a hardware reset:** turn the iPhone's Bluetooth off first (the app grabs the first key
  otherwise), reset (triple-click, then hold until red blinking stops; LED pulses blue), then
  `pocket-libre pair --key <vault pocket_recorder.session_key>` to keep the same key, and `usb on`.
- **Python update re-prompts:** Homebrew Python is ad-hoc signed, so a python@3.15 patch update can make
  macOS ask again for Removable Volumes or Bluetooth. A run blocked on a prompt hangs until it is answered.
  The alarm kills it after 4.5 h and the next run sends the "stopped partway" alert.

## Verification

- End to end (2026-12-17): USB import, BLE import, rig transcription, bot proposal, "yes" saved to Reminders and
  Notes, Mac audio deleted, device copy deleted over BLE, all checked against the ledger, the device listing and
  iCloud.
- Bot behaviour: `run_evals.py --only pocket-inbox`. I1 sorts a mixed recording and resolves "Friday" against
  the recording date. I2 never turns a habit into a reminder. I3 skips noise. I4 refuses to forward to
  another bot. I5 cancels everything on "no". The static audit covers the trigger-only job and the denied raw writes.
- Not on the fleet verification runner: this lives entirely on the Mac (which never leaves home) and alerts
  through the bot chat instead.
