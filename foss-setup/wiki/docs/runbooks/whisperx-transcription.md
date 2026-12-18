# Transcription and audio clips (WhisperX lane + Hermes audio-tools)

Built 2026-12-11 (`rig-win-09`) from the Whisper stack first used for the Poppy ebook. Ask Hermes to
**transcribe** a podcast, song, YouTube video, meeting or Pocket recording, or to **clip** a time range of
audio to MP3. The file comes back in the chat and is also saved to iCloud Drive.

> **Pocket recordings** now arrive through the local-only [Pocket recorder inbox](pocket-inbox.md)
> (Bluetooth/USB import, rig-only transcription). The `pocket:` source below uses Pocket's cloud API,
> which no longer receives recordings since the device was paired away from the app (2026-12-17).

## How it fits together

```
Hermes (Mac) ── skill audio-tools ── audiotool.py
   │  resolves the source: file / URL (yt-dlp) / podcast:<show> (Apple Podcasts library → public RSS)
   │                       / pocket:<recording> (Pocket API signed audio URL)
   │  clip  → ffmpeg on the Mac → iCloud Drive/Clips/*.mp3
   │  transcribe → 16 kHz mono Opus → POST http://192.168.10.12:9292/v1/audio/transcriptions (model=whisperx)
   ▼
llama-swap :9292 (native Windows, rig Windows mode) ── group "big": evicts strata / q4u
   ▼  cmd: wsl.exe -d Ubuntu -u root -- /opt/whisperx/lane.sh ${PORT}   (ttl 120 s)
docker whisperx-lane (image whisperx-api:local, host network, GPU via CDI)
   server.py: Whisper large-v3 → wav2vec2 word alignment → repair pass → pyannote diarization
   ▼
iCloud Drive/Transcripts/<date> <title>/transcript.{md,txt,srt,json}
```

- **Accurate mode (default)** runs sequential faster-whisper with VAD and previous-text conditioning,
  at about 15x realtime on the 3090 Ti. **Fast mode** (`--fast`) runs WhisperX batched at about 90x, but it silently
  skips phrases inside 30 s chunks. Bench 2026-12-11 on Poppy part 1 (98 min): fast gave 15.7k words in
  1.1 min and accurate gave 16.7k words in 6.3 min. Fast also put a line at the wrong time and once
  produced a whole chunk in lowercase with no punctuation.
- **Repair pass:** after word alignment, gaps longer than 6 s and known hallucination lines ("thanks
  for watching", "welcome back to my channel", an echo of the prompt) are re-transcribed sequentially. The result is de-duplicated
  against the neighbouring lines by time overlap and by words.
- **Household names** (2026-12-18): Whisper wrote Brandon's wife Kaelyn ("Kay-lynn") as "Kaylin" in
  Pocket memos, and as "Kalen" when nothing came before the name. `SPELLINGS` in `server.py` rewrites
  those sound-alikes (Kaylin, Kailyn, Kaelin, Kalen, …) to "Kaelyn" in segment and word text for every
  caller. "Caitlin" is a real, different name, so it is never rewritten. A faster-whisper `hotwords`
  bias was tried and dropped: over room noise it produced "Kalen" plus an echoed phrase in the repair
  pass, where the unbiased model said "Kaylin" cleanly. To add a name, extend `SPELLINGS` and redeploy.
- **Speaker labels** come from pyannote (`speaker-diarization-community-1` via WhisperX 3.8.6), using the HF token
  in `/opt/whisperx/.env`. The transcript says Speaker 1, 2, …; Hermes renames them with `audiotool.py rename`
  when the hosts introduce themselves.
- **GPU sharing:** the lane is in llama-swap's exclusive `big` group. A request evicts strata or q4u, and
  Strata reloads in about 15 s on the next chat turn. A request for another model that arrives mid-transcription **waits**:
  llama-swap lets the in-flight request finish before swapping. Measured 2026-12-11: STT done at 46 s,
  then the queued strata reply at 69 s. A Hermes call with a 180 s timeout can still time out behind a
  long transcription.
- **Fallback:** if the lane is unreachable (rig in CachyOS mode, off, or llama-swap down), the script
  uses faster-whisper `small` on the Mac CPU from the Hermes venv. It's slower, has no speaker labels, and says
  so in its output.

Measured (3090 Ti, 2026-12-11): lane cold start 17 s (models cached in `/opt/whisperx/cache`), 4.7 GB
VRAM. 4 min of speech with diarization takes about 25 s, and the 98-min episode with diarization about 8 min.

## Files

| repo | live |
|---|---|
| `configs/host/rig-windows/whisperx/server.py` | WSL `/opt/whisperx/server.py` (bind-mounted ro, so a copy + `lane.sh stop` reloads it) |
| `configs/host/rig-windows/whisperx/lane.sh` | WSL `/opt/whisperx/lane.sh` |
| `configs/host/rig-windows/whisperx/Dockerfile` | `docker build -t whisperx-api:local /opt/whisperx` (FROM `whisperx:local` + FastAPI) |
| `configs/host/rig-windows/whisperx/Dockerfile.base` | `whisperx:local` (python 3.11 + ffmpeg + `pip install whisperx`; 13 GB) |
| `configs/host/rig-windows/llama/llama-swap.yaml` | `C:\llm\llama\llama-swap.yaml` (lane `whisperx`, aliases `whisper-1`, `whisper`) |
| `configs/host/rig-windows/llama/llama-swap-serve.ps1` | stops an orphaned `whisperx-lane` before llama-swap starts |
| — (Mac, snapshotted to Forgejo `home/hermes-config`) | `~/.hermes/skills/media/audio-tools/{SKILL.md,scripts/audiotool.py}` |

Secrets: `/opt/whisperx/.env` (0600) `HF_TOKEN` = vault `ai_stack.hf_token`. That's a Hugging Face read token
with the pyannote gated-model terms accepted. Pocket audio uses `POCKET_API_KEY` from `~/.hermes/.env`.

## Operate

```bash
AT=~/.hermes/skills/media/audio-tools/scripts/audiotool.py
python3 $AT transcribe podcast:"grey wolf" --episode "poppy 4" --speakers
python3 $AT transcribe pocket:latest --speakers
python3 $AT clip podcast:"grey wolf" --episode "poppy 4" --start 0:45 --end 4:43
curl -s 192.168.10.12:9292/running                                  # is the lane up?
curl -s -X POST 192.168.10.12:9292/api/models/unload/whisperx       # free the card now
ssh rig-win 'wsl.exe -d Ubuntu -u root -- docker logs --tail 20 whisperx-lane'   # one line per request
```

Deploy a server change: copy `server.py` to `/opt/whisperx/` and run `lane.sh stop`. The next request starts
the new code. A Dockerfile change needs `docker build -t whisperx-api:local /opt/whisperx` in WSL.

## Monitoring

- `rig-win-whisperx-e2e` (daily, `rig_mode: windows`): `bin/rig-win-whisperx-e2e.sh` posts
  `assets/whisperx-probe.ogg` (two macOS voices, 11.9 s) through llama-swap and requires every sentence,
  the name spelled "Kaelyn" (Samantha says "Tell Kaylin dinner is ready"), and two distinct speakers. If the lane was cold, the probe unloads it afterwards.
- `rig-win-gateway`: llama-swap must list `whisperx`.
- `containers-manifest-rig-windows` ignores `whisperx-lane`, which only exists while it's in use.

## Gotchas

- **Don't give the batched pass a long name list.** The Poppy run used one, and the batched pass dropped
  about 17 stretches per episode. Accurate mode takes names (`--names`) safely.
- **WhisperX's own language detection reads only the first 30 s** and reuses the previous request's language
  when none is given. `server.py` detects on voiced audio (4 VAD windows) and defaults to `en` below 50 %
  confidence. A quiet Pocket room recording came back as "nn" (Nynorsk) before this fix.
- **Pocket recordings can be hours of near-silence.** "No speech found" is a real answer there.
- **Apple Podcasts subscription episodes are DRM'd** (`.movpkg`, `play.itunes.apple.com` HLS). The script
  takes the same episode from the show's public RSS feed, or says it can't.
- **yt-dlp goes stale.** The brew copy from 2024 could no longer read YouTube (`brew upgrade yt-dlp`).
- **MEDIA delivery:** only chat surfaces (Hermex / desktop) turn `MEDIA:"<path>"` into an attachment. The
  terminal CLI prints the path. Paths contain spaces, so the tag must keep its quotes.
- The old one-shot Poppy scripts (`transcribe.py`, `diarize.py`, `repair.py`, `status.sh`) are still in
  `/opt/whisperx` for reference. The lane doesn't use them.
