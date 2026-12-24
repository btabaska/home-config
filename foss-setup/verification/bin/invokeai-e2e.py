#!/usr/bin/env python3
"""rig-win-11 consumer e2e: invoke.tabaska.us actually makes an image.

Through the mini Caddy, as a browser would: wake InvokeAI (/__wake -> llama-swap lane), sign in,
generate a 512x512 Z-Image Turbo NSFW v2 image (8 steps), fetch the PNG. rig-win-15: then edit it with the
uncensored Klein 9B ("make the apple green", the photo as a reference image, as the phone's Edit does) and ask the
prompt helper (Expand Prompt + the text LLM) what colour the edited apple is, so one answer proves the edit
model, the text model and its vision all work. Never evicts an LLM: if
another lane holds the card, at the start or after taking it mid-run, it prints INVOKEAI_E2E_SKIP_GPU_BUSY
(the ldr-research-e2e convention).
If this run woke InvokeAI it hands the card back afterwards (llama-swap unload of that lane), so a test never
leaves the lane resident. Env: INVOKEAI_ADMIN_EMAIL / INVOKEAI_ADMIN_PASSWORD (vault invokeai.*).
Also fails when a main model has no default encoder + VAE (the desktop UI would show "Invoke - 2 issues").
Output: INVOKEAI_E2E_OK gen=<s> edit=<s> llm=<s> bytes=<n> | INVOKEAI_E2E_SKIP_GPU_BUSY [lanes] | INVOKEAI_E2E_FAIL <why>
"""
import json
import os
import random
import subprocess
import sys
import time

HOST = "invoke.tabaska.us"
SWAP = "http://192.168.10.12:9292"
MODEL, ENCODER, VAE = "Z-Image Turbo NSFW v2 (Q8_0)", "Z-Image Qwen3 Encoder (Q6_K)", "FLUX VAE (ae)"
KLEIN, KLEIN_ENC, KLEIN_VAE = "Klein 9B Miraclein 4.5 NSFW (FP8)", "FLUX.2 Klein Qwen3 8B Encoder (int8)", "FLUX.2 VAE"
TEXT_LLM = os.environ.get("INVOKEAI_E2E_TEXT_LLM", "Qwen3.5 4B Uncensored (prompt writer)")  # env: negative tests
E = lambda s, sf, d, df: {"source": {"node_id": s, "field": sf}, "destination": {"node_id": d, "field": df}}
# Lanes outside llama-swap's exclusive "big" group (CPU only) never hold the card. 2026-12-24 the daily run
# skipped as GPU_BUSY ['embed'] because rig-win-embed-e2e had just loaded the read-32 embed lane.
CPU_LANES = {"embed"}


def gpu_lanes():
    _, running = curl(f"{SWAP}/running", timeout=10)
    lanes = [m["model"] for m in (running or {}).get("running", [])] if isinstance(running, dict) else []
    return [x for x in lanes if x not in CPU_LANES]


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
    # An LLM call mid-run takes the card from InvokeAI (as it should): that is a busy GPU, not a broken
    # InvokeAI. 2026-12-21 the daily run "failed" because chef-bot chats loaded strata during the edit check.
    lanes = gpu_lanes()
    if lanes and "invokeai" not in lanes:
        print(f"INVOKEAI_E2E_SKIP_GPU_BUSY {lanes} took the card mid-run ({why[:80]})")
        sys.exit(0)
    print(f"INVOKEAI_E2E_FAIL {why}")
    sys.exit(0)


def main():
    lanes = gpu_lanes()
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
        missing = [n for n in (MODEL, ENCODER, VAE, KLEIN, KLEIN_ENC, KLEIN_VAE, TEXT_LLM) if n not in by]
        if missing:
            fail(f"models missing {missing}")
        # The desktop UI blocks Invoke ("2 issues") on a main model with no default encoder + VAE (register-models.py PARTS)
        bare = [m["name"] for m in models["models"] if m["type"] == "main"
                and not ((m.get("default_settings") or {}).get("vae") and (m.get("default_settings") or {}).get("components"))]
        if bare:
            fail(f"desktop parts unset {bare}")
        ident = lambda m: {k: m[k] for k in ("key", "hash", "name", "base", "type")}
        seed = random.randrange(2**31)  # a fixed seed hits InvokeAI's result cache (~2 s) and tests nothing

        def run(graph, what):
            t0 = time.time()
            code, r = curl(f"{base}/api/v1/queue/default/enqueue_batch", "POST",
                           {"batch": {"graph": graph, "runs": 1}, "prepend": False}, tok)
            if code not in (200, 201):
                fail(f"{what} enqueue {code} {str(r)[:160]}")
            item = r["item_ids"][0]
            for _ in range(180):
                time.sleep(2)
                _, q = curl(f"{base}/api/v1/queue/default/i/{item}", token=tok)
                if q.get("status") in ("completed", "failed", "canceled"):
                    break
            if q.get("status") != "completed":
                fail(f"{what} queue item {q.get('status')} {str(q.get('error_message') or q.get('error_type'))[:160]}")
            img = next(v["image"]["image_name"] for v in q["session"]["results"].values() if "image" in v)
            code, png = curl(f"{base}/api/v1/images/i/{img}/full", token=tok, raw=True)
            if code != 200 or not png.startswith(b"\x89PNG") or len(png) < 20000:
                fail(f"{what} image fetch {code} {len(png)} bytes")
            return img, time.time() - t0, len(png)

        img, gen, size = run({"id": "e2e", "nodes": {
            "loader": {"id": "loader", "type": "z_image_model_loader", "model": ident(by[MODEL]),
                       "qwen3_encoder_model": ident(by[ENCODER]), "vae_model": ident(by[VAE])},
            "pos": {"id": "pos", "type": "z_image_text_encoder", "prompt": "a red apple on a wooden table, photo"},
            "den": {"id": "den", "type": "z_image_denoise", "width": 512, "height": 512, "steps": 8,
                    "seed": seed, "guidance_scale": 1.0},
            "l2i": {"id": "l2i", "type": "z_image_l2i", "is_intermediate": False},
        }, "edges": [
            E("loader", "transformer", "den", "transformer"),
            E("loader", "qwen3_encoder", "pos", "qwen3_encoder"),
            E("pos", "conditioning", "den", "positive_conditioning"),
            E("den", "latents", "l2i", "latents"),
            E("loader", "vae", "l2i", "vae"),
        ]}, "z-image")

        # The phone's Klein Edit graph: the photo as a Kontext reference, generation from noise.
        edited, edit, _ = run({"id": "e2e-klein", "nodes": {
            "loader": {"id": "loader", "type": "flux2_klein_model_loader", "model": ident(by[KLEIN]),
                       "qwen3_encoder_model": ident(by[KLEIN_ENC]), "vae_model": ident(by[KLEIN_VAE])},
            "txt": {"id": "txt", "type": "flux2_klein_text_encoder", "prompt": "Make the apple bright green. Keep everything else the same."},
            "ref": {"id": "ref", "type": "flux_kontext", "image": {"image_name": img}},
            "den": {"id": "den", "type": "flux2_denoise", "num_steps": 4, "width": 512, "height": 512, "seed": seed,
                    "denoising_start": 0, "denoising_end": 1, "cfg_scale": 1, "scheduler": "euler"},
            "dec": {"id": "dec", "type": "flux2_vae_decode", "is_intermediate": False},
        }, "edges": [
            E("loader", "qwen3_encoder", "txt", "qwen3_encoder"), E("loader", "max_seq_len", "txt", "max_seq_len"),
            E("loader", "transformer", "den", "transformer"), E("loader", "vae", "den", "vae"),
            E("loader", "vae", "dec", "vae"), E("txt", "conditioning", "den", "positive_text_conditioning"),
            E("ref", "kontext_cond", "den", "kontext_conditioning"), E("den", "latents", "dec", "latents"),
        ]}, "klein edit")

        t0 = time.time()
        code, r = curl(f"{base}/api/v1/utilities/expand-prompt", "POST",
                       {"prompt": "What colour is the apple in the attached image? Answer with one word.",
                        "system_prompt": "You answer questions about images in one word.", "model_key": by[TEXT_LLM]["key"],
                        "max_tokens": 20, "seed": seed, "image_name": edited}, tok, timeout=300)
        llm = time.time() - t0
        answer = (r.get("expanded_prompt") if isinstance(r, dict) else "") or ""
        if code != 200 or "green" not in answer.lower():
            fail(f"edited apple not green per the prompt helper: {code} {(answer or str(r))[:120]!r}")
        print(f"INVOKEAI_E2E_OK gen={gen:.0f}s edit={edit:.0f}s llm={llm:.0f}s bytes={size}")
    finally:
        if woke:  # only this lane — a bot may have loaded strata meanwhile
            curl(f"{SWAP}/api/models/unload/invokeai", "POST", timeout=240)


if __name__ == "__main__":
    main()
