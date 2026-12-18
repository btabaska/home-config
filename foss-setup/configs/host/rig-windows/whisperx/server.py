"""WhisperX speech-to-text lane for llama-swap (rig Windows mode, WSL docker).

llama-swap starts this container on demand (lane "whisperx", group "big"), so asking for a
transcript evicts strata/q4u and the card goes back after the ttl. One request at a time.

POST /v1/audio/transcriptions  (multipart, OpenAI-shaped)
  file             audio/video file (anything ffmpeg reads)
  model            whisperx (llama-swap routes on it)
  language         ISO code, or omit to auto-detect
  prompt           names/terms to bias spelling (Whisper initial_prompt); SPELLINGS below
                   always applies on top
  response_format  verbose_json (default) | json | text | srt | vtt
  diarize          true → pyannote speaker labels (SPEAKER_00 …)
  min_speakers / max_speakers / num_speakers   diarization hints
  mode             accurate (default): sequential faster-whisper, ~15x realtime on the 3090 Ti
                   fast: WhisperX batched, ~90x realtime, but it silently skips phrases inside
                   30 s chunks (2026-12-11 bench, Poppy 1: 15.7k vs 16.7k words)
  repair           true (default) → re-transcribe long gaps / hallucinated lines sequentially
GET /health        200 once the ASR model is on the card
"""
import dataclasses
import gc
import json
import os
import re
import tempfile
import threading
import time

import torch
import uvicorn
import whisperx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse

MODEL = os.environ.get("WHISPER_MODEL", "large-v3")
DEVICE = "cuda"
SR = 16000
# The batched pass silently skips stretches the VAD misjudges (Poppy run, 2026-12-10: ~50 windows
# of 15-30 s per 2 h episode) and invents outro lines on music/silence. Gaps longer than this get a
# sequential re-transcription.
GAP_S = 6.0
# Without a prompt, batched Whisper sometimes drops into a lowercase, unpunctuated, "uh"-transcribing
# register for a whole chunk (2026-12-11 Poppy 4 at 1:40). A sentence-cased default prompt keeps the
# fast mode out of it; a caller's prompt (names/terms) replaces it. Accurate mode conditions on its
# own previous text instead: a default prompt there only gets echoed back over near-silence.
STYLE_PROMPT = "Hello, and welcome back. Today we're talking with our guest about the news."
HALLUCINATION = re.compile(
    r"^\s*(thank you( so much)?( for (watching|listening|joining us))?|thanks for watching|"
    r"we'll be right back|i'll see you (in the )?next (time|video)|please subscribe.*|"
    r"subtitles by .*|\.+|you)\s*[.!]?\s*$"
    r"|welcome (back )?to my channel|(like and )?subscribe to (my|the|our) channel", re.I)
# Household names Whisper can't spell from sound alone, rewritten in every transcript: Brandon's
# wife Kaelyn ("Kay-lynn") came out "Kaylin" in Pocket memos (2026-12-17), and "Kalen" with no
# context before it. A faster-whisper `hotwords` bias was tried and dropped (2026-12-18): over room
# noise it gave "Kalen" plus an echoed phrase in the repair pass, where the unbiased model said
# "Kaylin" cleanly.
SPELLINGS = [(re.compile(r"\b(Kaylin|Kaylyn|Kaylynn|Kailyn|Kailynn|Kaelin|Kaelynn|Caelyn|Cailyn|Kalen|Kaylen|Kailen|Kaelen)\b", re.I), "Kaelyn")]

app = FastAPI()
lock = threading.Lock()
asr = whisperx.load_model(MODEL, DEVICE, compute_type="float16")
align_cache = {}
diarizer = None


def detect_language(audio):
    """Language of the voiced parts. whisperx's own detector reads only the first 30 s, which on a
    quiet start (a Pocket room recording) came back "nn"."""
    try:
        lang, prob, _ = asr.model.detect_language(audio, vad_filter=True, language_detection_segments=4)
    except Exception as e:  # nothing voiced at all
        print(f"language detection failed: {e}", flush=True)
        return "en"
    return lang if prob >= 0.5 else "en"


def align_model(lang):
    if lang not in align_cache:
        try:
            align_cache[lang] = whisperx.load_align_model(language_code=lang, device=DEVICE)
        except Exception as e:  # no wav2vec2 model for this language: keep segment-level times
            print(f"no align model for {lang}: {e}", flush=True)
            align_cache[lang] = None
    return align_cache[lang]


def same_words(a, b):
    """One line contains the other (4+ words, so a stray "yeah" never swallows new speech)."""
    a, b = (" ".join(re.findall(r"\w+", x.lower())) for x in (a, b))
    short, long_ = sorted((a, b), key=len)
    return len(short.split()) >= 4 and short in long_


def repair(audio, segments, lang, prompt):
    """Re-transcribe long gaps and hallucinated lines sequentially (no VAD batching).

    Runs on ALIGNED segments: a batched segment spans its whole VAD chunk, so speech it dropped
    only shows up as a gap once the words have real timestamps."""
    dur = len(audio) / SR
    kept, windows, prev_end = [], [], 0.0
    for s in segments:
        if HALLUCINATION.search(s["text"]) or same_words(s["text"], STYLE_PROMPT):
            windows.append((prev_end, s["end"]))
            continue
        if s["start"] - prev_end > GAP_S:
            windows.append((prev_end, s["start"]))
        kept.append(s)
        prev_end = max(prev_end, s["end"])
    if dur - prev_end > GAP_S:
        windows.append((prev_end, dur))
    merged = []  # a gap window and a restyle window often touch; transcribing both doubles the text
    for a, b in sorted((max(0.0, a - 1.0), min(dur, b + 1.0)) for a, b in windows):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    added = []
    for a, b in merged:
        segs, _ = asr.model.transcribe(audio[int(a * SR):int(b * SR)], language=lang, beam_size=5,
                                       vad_filter=False, condition_on_previous_text=False,
                                       initial_prompt=prompt)
        for s in segs:
            t = s.text.strip()
            if not t or HALLUCINATION.search(t) or same_words(t, STYLE_PROMPT) or s.no_speech_prob > 0.6 or s.avg_logprob < -1.0:
                continue
            st, en = round(a + s.start, 3), round(a + s.end, 3)
            # the padded window overlaps its neighbours; skip text they already hold (by time, or
            # by words when alignment smeared a line across music: 2026-12-11 Poppy 4 cold open)
            near = [k for k in kept + added if k["start"] - 20 < en and st < k["end"] + 20]
            if any(min(en, k["end"]) - max(st, k["start"]) > 0.5 * (en - st) for k in near):
                continue
            if any(same_words(t, k["text"]) for k in near):
                continue
            added.append({"start": st, "end": en, "text": t})
    return kept, added, len(windows)


def spell(t):
    for pat, name in SPELLINGS:
        t = pat.sub(name, t)
    return t


def ts(sec, sep):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def subtitles(segments, vtt):
    out = ["WEBVTT", ""] if vtt else []
    for i, s in enumerate(segments, 1):
        spk = f"[{s['speaker']}] " if s.get("speaker") else ""
        if not vtt:
            out.append(str(i))
        out += [f"{ts(s['start'], '.' if vtt else ',')} --> {ts(s['end'], '.' if vtt else ',')}",
                spk + s["text"].strip(), ""]
    return "\n".join(out)


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL}


@app.get("/v1/models")
def models():
    return {"object": "list", "data": [{"id": "whisperx", "object": "model", "owned_by": "local"}]}


@app.post("/v1/audio/transcriptions")
def transcribe(file: UploadFile = File(...), model: str = Form("whisperx"),
               language: str = Form(None), prompt: str = Form(None),
               response_format: str = Form("verbose_json"), diarize: bool = Form(False),
               min_speakers: int = Form(None), max_speakers: int = Form(None),
               num_speakers: int = Form(None), repair_gaps: bool = Form(True, alias="repair"),
               mode: str = Form("accurate")):
    global diarizer
    if mode not in ("accurate", "fast"):
        raise HTTPException(400, f"unsupported mode {mode}")
    if response_format not in ("verbose_json", "json", "text", "srt", "vtt"):
        raise HTTPException(400, f"unsupported response_format {response_format}")
    suffix = os.path.splitext(file.filename or "")[1] or ".audio"
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp, lock:
        while chunk := file.file.read(1 << 20):
            tmp.write(chunk)
        tmp.flush()
        t0 = time.time()
        try:
            audio = whisperx.load_audio(tmp.name)
        except Exception as e:
            raise HTTPException(400, "could not decode audio: " + " | ".join(str(e).strip().splitlines()[-2:]))
        timings = {}
        asr.options = dataclasses.replace(asr.options, initial_prompt=prompt or STYLE_PROMPT)
        # whisperx reuses the previous request's language when none is given, so detect explicitly
        lang = language or detect_language(audio)
        if mode == "fast":
            res = asr.transcribe(audio, batch_size=16, language=lang)
            segs = [{"start": s["start"], "end": s["end"], "text": s["text"].strip()} for s in res["segments"]]
        else:
            it, _ = asr.model.transcribe(audio, language=lang, beam_size=5, vad_filter=True,
                                         condition_on_previous_text=True, initial_prompt=prompt)
            segs = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in it if s.text.strip()]
        timings["asr"] = round(time.time() - t0, 1)
        am = align_model(lang)

        def align(ss):
            if not (am and ss):
                return ss
            return whisperx.align(ss, am[0], am[1], audio, DEVICE, return_char_alignments=False)["segments"]

        t = time.time()
        segs = align(segs)
        timings["align"] = round(time.time() - t, 1)
        windows = recovered = 0
        if repair_gaps:
            t = time.time()
            segs, added, windows = repair(audio, segs, lang, prompt)
            recovered = len(added)
            segs = sorted(segs + align(added), key=lambda s: s["start"])
            timings["repair"] = round(time.time() - t, 1)
        speakers = []
        if diarize and segs:
            t = time.time()
            if diarizer is None:
                from whisperx.diarize import DiarizationPipeline
                diarizer = DiarizationPipeline(token=os.environ["HF_TOKEN"], device=DEVICE)
            turns = diarizer(audio, num_speakers=num_speakers, min_speakers=min_speakers,
                             max_speakers=max_speakers)
            segs = whisperx.assign_word_speakers(turns, {"segments": segs})["segments"]
            speakers = sorted(turns.speaker.unique().tolist())
            timings["diarize"] = round(time.time() - t, 1)
        duration = round(len(audio) / SR, 2)
        del audio
        gc.collect()
        torch.cuda.empty_cache()
    for s in segs:
        s["text"] = spell(s["text"].strip())
        s["start"], s["end"] = round(float(s["start"]), 3), round(float(s["end"]), 3)
        for w in s.get("words", []):  # numpy floats / NaN-free for JSON
            w["word"] = spell(w["word"])
            for k in ("start", "end", "score"):
                if k in w:
                    w[k] = round(float(w[k]), 3)
    text = " ".join(s["text"] for s in segs)
    timings["total"] = round(time.time() - t0, 1)
    print(f"done {file.filename} {duration}s audio mode={mode} lang={lang} segs={len(segs)} "
          f"repaired={recovered}/{windows} speakers={len(speakers)} {timings}", flush=True)
    if response_format == "text":
        return PlainTextResponse(text)
    if response_format in ("srt", "vtt"):
        return PlainTextResponse(subtitles(segs, response_format == "vtt"))
    if response_format == "json":
        return {"text": text}
    return JSONResponse({"task": "transcribe", "language": lang, "duration": duration, "text": text,
                         "segments": segs, "speakers": speakers, "model": f"{MODEL} ({mode})",
                         "repair": {"windows": windows, "recovered": recovered}, "timings": timings})


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["PORT"]), log_level="warning")
