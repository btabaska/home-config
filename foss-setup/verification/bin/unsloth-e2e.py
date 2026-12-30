#!/usr/bin/env python3
"""rig-win-18 consumer e2e: unsloth.tabaska.us actually makes an image and speaks.

Through the mini Caddy, the way the Mac Unsloth Desktop's Remote Unsloth connection reaches it: an API request to
a sleeping Studio is replayed through llama-swap /upstream/unsloth, which starts the lane. Then, with the Full
access key the Mac uses (vault unsloth_windows.api_key, env UNSLOTH_WINDOWS_API_KEY): load Z-Image Turbo, make a
512x512 image (8 steps), fetch the PNG; load Kokoro and speak one line (MP3). Never evicts an LLM: if
another lane holds the card at the start, or takes it mid-run, it prints UNSLOTH_E2E_SKIP_GPU_BUSY (the
invokeai-e2e convention). If this run woke Studio it hands the card back afterwards (llama-swap unload).
Output: UNSLOTH_E2E_OK image=<s> png=<n> speech=<s> audio=<n> | UNSLOTH_E2E_SKIP_GPU_BUSY [lanes] | UNSLOTH_E2E_FAIL <why>
"""
import json
import os
import subprocess
import sys
import time

HOST = "unsloth.tabaska.us"
SWAP = "http://192.168.10.12:9292"
IMAGE_MODEL = "unsloth/Z-Image-Turbo"
TTS_MODEL = "audio-cpp/audio.cpp-gguf/Kokoro-82M-GGUF"
TTS_VARIANT = "Kokoro-82M-GGUF/kokoro-82m-q8_0.gguf"
CPU_LANES = {"embed"}
KEY = os.environ.get("UNSLOTH_WINDOWS_API_KEY", "")


def curl(url, method="GET", body=None, timeout=60, raw=False):
    cmd = ["curl", "-sk", "-m", str(timeout), "-X", method, "-w", "\n%{http_code}", "-H", "Accept: application/json",
           "-H", "Content-Type: application/json"]
    if url.startswith("https://"):
        cmd += ["--resolve", f"{HOST}:443:127.0.0.1", "-H", f"Authorization: Bearer {KEY}"]
    if body is not None:
        cmd += ["--data-binary", json.dumps(body)]
    out = subprocess.run(cmd + [url], capture_output=True, timeout=timeout + 10).stdout
    data, _, code = out.rpartition(b"\n")
    if raw:
        return int(code or 0), data
    try:
        return int(code or 0), json.loads(data or b"null")
    except ValueError:
        return int(code or 0), data[:200].decode(errors="replace")


def gpu_lanes():
    _, running = curl(f"{SWAP}/running", timeout=10)
    lanes = [m["model"] for m in (running or {}).get("running", [])] if isinstance(running, dict) else []
    return [x for x in lanes if x not in CPU_LANES]


def fail(why):
    # An LLM call mid-run takes the card from Studio (as it should): a busy GPU, not a broken Studio.
    lanes = [x for x in gpu_lanes() if x != "unsloth"]
    if lanes:
        print(f"UNSLOTH_E2E_SKIP_GPU_BUSY {lanes} took the card mid-run ({why[:80]})")
    else:
        print(f"UNSLOTH_E2E_FAIL {why}")
    sys.exit(0)


def main():
    if not KEY:
        print("UNSLOTH_E2E_FAIL UNSLOTH_WINDOWS_API_KEY not set")
        return
    lanes = gpu_lanes()
    busy = [x for x in lanes if x != "unsloth"]
    if busy:
        print(f"UNSLOTH_E2E_SKIP_GPU_BUSY {busy}")
        return
    woke = "unsloth" not in lanes
    base = f"https://{HOST}"
    try:
        code, health = curl(f"{base}/api/health", timeout=600)
        if code != 200 or not isinstance(health, dict) or health.get("status") != "healthy":
            fail(f"wake: {code} {str(health)[:120]}")

        t = time.time()
        code, r = curl(f"{base}/api/inference/images/load", "POST", {"model_path": IMAGE_MODEL}, timeout=900)
        if code != 200:
            fail(f"image load {code}: {str(r)[:160]}")
        # The load returns at once and runs in the background; generating before it lands is a 409.
        deadline = time.time() + 900
        while True:
            _, st = curl(f"{base}/api/inference/images/status", timeout=30)
            # Until the new load lands, status still reports the previous model as loaded.
            if isinstance(st, dict) and st.get("loaded") and IMAGE_MODEL in (st.get("repo_id"), st.get("display_repo_id")):
                break
            _, prog = curl(f"{base}/api/inference/images/load-progress", timeout=30)
            if isinstance(prog, dict) and prog.get("phase") == "error":
                fail(f"image load: {str(prog.get('error'))[:160]}")
            if time.time() > deadline:
                fail(f"image load not done after 900 s: {str(st)[:120]}")
            time.sleep(5)
        code, r = curl(f"{base}/api/inference/images/generate", "POST",
                       {"prompt": "a red apple on a wooden table, studio photo", "width": 512, "height": 512,
                        "steps": 8, "guidance": 0, "seed": 1234}, timeout=600)
        if code != 200 or not r.get("images"):
            fail(f"image generate {code}: {str(r)[:160]}")
        code, png = curl(base + r["images"][0]["url"], raw=True, timeout=60)
        if code != 200 or not png.startswith(b"\x89PNG") or len(png) < 20000:
            fail(f"image fetch {code} {len(png)} bytes")
        t_img = round(time.time() - t)

        t = time.time()
        # "Switch model by request" stays off (Settings > API), so load the voice the way the Audio page does.
        code, r = curl(f"{base}/api/inference/load", "POST",
                       {"model_path": TTS_MODEL, "gguf_variant": TTS_VARIANT, "alongside": True, "load_in_4bit": False,
                        "is_lora": False, "audio_device": "auto", "max_seq_length": 4096}, timeout=600)
        if code != 200:
            fail(f"speech load {code}: {str(r)[:160]}")
        code, audio = curl(f"{base}/v1/audio/speech", "POST",
                           {"model": TTS_MODEL, "input": "The homelab check is working.", "voice": "af_heart"},
                           timeout=600, raw=True)
        # ~1.5 s of 64 kbps MP3 (the default format) is ~9 KB; an error body is a few hundred bytes.
        if code != 200 or len(audio) < 5000:
            fail(f"speech {code}: {audio[:160].decode(errors='replace')}")
        t_tts = round(time.time() - t)
        print(f"UNSLOTH_E2E_OK image={t_img}s png={len(png)} speech={t_tts}s audio={len(audio)}")
    finally:
        if woke:
            curl(f"{SWAP}/api/models/unload/unsloth", "POST", timeout=240)


if __name__ == "__main__":
    main()
