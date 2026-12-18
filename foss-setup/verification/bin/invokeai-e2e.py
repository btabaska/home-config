#!/usr/bin/env python3
"""rig-win-11 consumer e2e: invoke.tabaska.us actually makes an image.

Through the mini Caddy, as a browser would: wake InvokeAI (/__wake -> llama-swap lane), sign in,
generate a 512x512 Z-Image Turbo NSFW v2 image (8 steps), fetch the PNG. Never evicts an LLM: if
another lane holds the card it prints INVOKEAI_E2E_SKIP_GPU_BUSY (the ldr-research-e2e convention).
If this run woke InvokeAI it hands the card back afterwards (llama-swap unload of that lane), so a test never
leaves the lane resident. Env: INVOKEAI_ADMIN_EMAIL / INVOKEAI_ADMIN_PASSWORD (vault invokeai.*).
Output: INVOKEAI_E2E_OK gen=<s> bytes=<n> | INVOKEAI_E2E_SKIP_GPU_BUSY [lanes] | INVOKEAI_E2E_FAIL <why>
"""
import json
import os
import subprocess
import sys
import time

HOST = "invoke.tabaska.us"
SWAP = "http://192.168.10.12:9292"
MODEL, ENCODER, VAE = "Z-Image Turbo NSFW v2 (Q8_0)", "Z-Image Qwen3 Encoder (Q6_K)", "FLUX VAE (ae)"


def curl(url, method="GET", body=None, token=None, timeout=60, raw=False):
    cmd = ["curl", "-sk", "-m", str(timeout), "-X", method, "-w", "\n%{http_code}",
           "--resolve", f"{HOST}:443:127.0.0.1", "-H", "Content-Type: application/json"]
    if token:
        cmd += ["-H", f"Authorization: Bearer {token}"]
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


def fail(why):
    print(f"INVOKEAI_E2E_FAIL {why}")
    sys.exit(0)


def main():
    _, running = curl(f"{SWAP}/running", timeout=10)
    lanes = [m["model"] for m in (running or {}).get("running", [])] if isinstance(running, dict) else []
    if lanes and "invokeai" not in lanes:
        print(f"INVOKEAI_E2E_SKIP_GPU_BUSY {lanes}")
        return
    woke = "invokeai" not in lanes
    base = f"https://{HOST}"
    try:
        if woke:
            code, _ = curl(f"{base}/__wake", timeout=420)
            if code != 200:
                fail(f"wake returned {code}")
        code, r = curl(f"{base}/api/v1/auth/login", "POST",
                       {"email": os.environ["INVOKEAI_ADMIN_EMAIL"], "password": os.environ["INVOKEAI_ADMIN_PASSWORD"]})
        if code != 200:
            fail(f"login {code}")
        tok = r["token"]
        _, models = curl(f"{base}/api/v2/models/", token=tok)
        by = {m["name"]: m for m in models["models"]}
        missing = [n for n in (MODEL, ENCODER, VAE) if n not in by]
        if missing:
            fail(f"models missing {missing}")
        ident = lambda m: {k: m[k] for k in ("key", "hash", "name", "base", "type")}
        graph = {"id": "e2e", "nodes": {
            "loader": {"id": "loader", "type": "z_image_model_loader", "model": ident(by[MODEL]),
                       "qwen3_encoder_model": ident(by[ENCODER]), "vae_model": ident(by[VAE])},
            "pos": {"id": "pos", "type": "z_image_text_encoder", "prompt": "a red apple on a wooden table, photo"},
            "den": {"id": "den", "type": "z_image_denoise", "width": 512, "height": 512, "steps": 8,
                    "seed": 1234, "guidance_scale": 1.0},
            "l2i": {"id": "l2i", "type": "z_image_l2i", "is_intermediate": False},
        }, "edges": [
            {"source": {"node_id": "loader", "field": "transformer"}, "destination": {"node_id": "den", "field": "transformer"}},
            {"source": {"node_id": "loader", "field": "qwen3_encoder"}, "destination": {"node_id": "pos", "field": "qwen3_encoder"}},
            {"source": {"node_id": "pos", "field": "conditioning"}, "destination": {"node_id": "den", "field": "positive_conditioning"}},
            {"source": {"node_id": "den", "field": "latents"}, "destination": {"node_id": "l2i", "field": "latents"}},
            {"source": {"node_id": "loader", "field": "vae"}, "destination": {"node_id": "l2i", "field": "vae"}},
        ]}
        t0 = time.time()
        code, r = curl(f"{base}/api/v1/queue/default/enqueue_batch", "POST",
                       {"batch": {"graph": graph, "runs": 1}, "prepend": False}, tok)
        if code not in (200, 201):
            fail(f"enqueue {code} {str(r)[:160]}")
        item = r["item_ids"][0]
        for _ in range(180):
            time.sleep(2)
            _, q = curl(f"{base}/api/v1/queue/default/i/{item}", token=tok)
            if q.get("status") in ("completed", "failed", "canceled"):
                break
        if q.get("status") != "completed":
            fail(f"queue item {q.get('status')} {str(q.get('error_message') or q.get('error_type'))[:160]}")
        gen = time.time() - t0
        img = next(v["image"]["image_name"] for v in q["session"]["results"].values() if "image" in v)
        code, png = curl(f"{base}/api/v1/images/i/{img}/full", token=tok, raw=True)
        if code != 200 or not png.startswith(b"\x89PNG") or len(png) < 20000:
            fail(f"image fetch {code} {len(png)} bytes")
        print(f"INVOKEAI_E2E_OK gen={gen:.0f}s bytes={len(png)}")
    finally:
        if woke:  # only this lane — a bot may have loaded strata meanwhile
            curl(f"{SWAP}/api/models/unload/invokeai", "POST", timeout=240)


if __name__ == "__main__":
    main()
