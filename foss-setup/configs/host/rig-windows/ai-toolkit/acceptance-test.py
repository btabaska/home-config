#!/usr/bin/env python3
"""rig-win-12 acceptance: train a LoRA at lora.tabaska.us and use it in InvokeAI, end to end, through the
same HTTP paths a browser uses. Runs from the Mac (vault at foss-setup/.handoff-secrets.yaml).

  1. InvokeAI (Z-Image) makes a 10-image dataset of an invented subject "tbskowl"
  2. dataset + captions uploaded through ai-toolkit's API; Z-Image Turbo LoRA job created/queued/started
     exactly like the UI buttons (POST /api/jobs, GET /api/jobs/<id>/start, GET /api/queue/0/start)
  3. asserts training mode: llama-swap down while the job runs, back up after it ends
  4. wakes InvokeAI, asserts the LoRA auto-registered ("<job> (my LoRA)", base z-image)
  5. same prompt+seed with and without the LoRA -> PNGs saved for a visual check

AI lanes are off for the training run (~15 min). Usage: acceptance-test.py <out-dir> [--steps 300]
"""
import json
import pathlib
import subprocess
import sys
import time

import yaml

OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
STEPS = int(sys.argv[sys.argv.index("--steps") + 1]) if "--steps" in sys.argv else 300
LONG = STEPS >= 1000  # a real run: UI-default rank 32, checkpoint + in-trainer sample every 1000 steps
RANK, EVERY = (32, 1000) if LONG else (16, STEPS)
V = yaml.safe_load(open(pathlib.Path(__file__).resolve().parents[4] / ".handoff-secrets.yaml"))
INV, AITK, SWAP = "invoke.tabaska.us", "lora.tabaska.us", "http://192.168.10.12:9292"
JOB = "tbskowl_acceptance_v1" if "--steps" not in sys.argv else f"tbskowl_{int(sys.argv[sys.argv.index('--steps') + 1])}"
DATASET = "tbskowl_acceptance"
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:6.0f}s] {m}", flush=True)


def curl(url, method="GET", body=None, token=None, timeout=60, raw=False, form=None):
    cmd = ["curl", "-sk", "-m", str(timeout), "-X", method, "-w", "\n%{http_code}"]
    for h in (INV, AITK):
        cmd += ["--resolve", f"{h}:443:192.168.10.2"]
    if token:
        cmd += ["-H", f"Authorization: Bearer {token}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "--data-binary", json.dumps(body)]
    for k, v in (form or []):
        cmd += ["-F", f"{k}={v}"]
    out = subprocess.run(cmd + [url], capture_output=True, timeout=timeout + 15).stdout
    data, _, code = out.rpartition(b"\n")
    if raw:
        return int(code or 0), data
    try:
        return int(code or 0), json.loads(data or b"null")
    except ValueError:
        return int(code or 0), data[:300].decode(errors="replace")


def die(m):
    log(f"ACCEPT_FAIL {m}")
    sys.exit(1)


def lanes():
    c, r = curl(f"{SWAP}/running", timeout=8)
    return [m["model"] for m in r["running"]] if c == 200 else None


def invoke_session():
    c, _ = curl(f"https://{INV}/__wake", timeout=420)
    if c != 200:
        die(f"invoke wake {c}")
    c, r = curl(f"https://{INV}/api/v1/auth/login", "POST",
                {"email": V["invokeai"]["admin_email"], "password": V["invokeai"]["admin_password"]})
    if c != 200:
        die(f"invoke login {c}")
    tok = r["token"]
    models = {m["name"]: m for m in curl(f"https://{INV}/api/v2/models/", token=tok)[1]["models"]}
    return tok, models


def zimage(tok, models, prompt, seed, size, lora=None, w=1.0):
    ident = lambda n: {k: models[n][k] for k in ("key", "hash", "name", "base", "type")}
    e = lambda a, af, b, bf: {"source": {"node_id": a, "field": af}, "destination": {"node_id": b, "field": bf}}
    nodes = {"loader": {"id": "loader", "type": "z_image_model_loader", "model": ident("Z-Image Turbo NSFW v2 (Q8_0)"),
                        "qwen3_encoder_model": ident("Z-Image Qwen3 Encoder (Q6_K)"), "vae_model": ident("FLUX VAE (ae)")},
             "pos": {"id": "pos", "type": "z_image_text_encoder", "prompt": prompt},
             "den": {"id": "den", "type": "z_image_denoise", "width": size, "height": size, "steps": 8, "seed": seed,
                     "guidance_scale": 1.0},
             "l2i": {"id": "l2i", "type": "z_image_l2i", "is_intermediate": False}}
    edges = [e("loader", "qwen3_encoder", "pos", "qwen3_encoder"), e("pos", "conditioning", "den", "positive_conditioning"),
             e("den", "latents", "l2i", "latents"), e("loader", "vae", "l2i", "vae")]
    if lora:
        nodes["lora"] = {"id": "lora", "type": "z_image_lora_loader", "lora": ident(lora), "weight": w}
        edges += [e("loader", "transformer", "lora", "transformer"), e("lora", "transformer", "den", "transformer")]
    else:
        edges.append(e("loader", "transformer", "den", "transformer"))
    c, r = curl(f"https://{INV}/api/v1/queue/default/enqueue_batch", "POST",
                {"batch": {"graph": {"id": f"acc{seed}", "nodes": nodes, "edges": edges}, "runs": 1}, "prepend": False}, tok)
    if c not in (200, 201):
        die(f"enqueue {c} {str(r)[:200]}")
    item = r["item_ids"][0]
    while True:
        time.sleep(2)
        q = curl(f"https://{INV}/api/v1/queue/default/i/{item}", token=tok)[1]
        if q["status"] in ("completed", "failed", "canceled"):
            break
    if q["status"] != "completed":
        die(f"generation {q['status']} {str(q.get('error_message'))[:200]}")
    name = next(v["image"]["image_name"] for v in q["session"]["results"].values() if "image" in v)
    c, png = curl(f"https://{INV}/api/v1/images/i/{name}/full", token=tok, raw=True, timeout=60)
    return png


# ---- 1. dataset from InvokeAI -------------------------------------------------------------------
SUBJECT = "a small teal ceramic owl figurine with gold spots and big amber eyes"
SCENES = ["on a wooden desk by a window", "on a bookshelf between old books", "in the grass in a garden",
          "on a kitchen counter next to a coffee mug", "on a stone wall at sunset", "on a white studio backdrop",
          "on a snowy windowsill", "held in an open palm", "on a beach towel in bright sun", "on a mossy log in a forest"]
log("waking InvokeAI to make the dataset")
tok, models = invoke_session()
ds = OUT / "dataset"; ds.mkdir(exist_ok=True)
for i, scene in enumerate(SCENES):
    (ds / f"owl_{i:02d}.png").write_bytes(zimage(tok, models, f"photo of {SUBJECT}, {scene}", 9100 + i, 768))
    # Trigger + scene ONLY. Describing the look in the caption ("a teal ceramic owl") lets the
    # descriptive words take credit and the trigger learns ~nothing (3000-step run, step 1000).
    (ds / f"owl_{i:02d}.txt").write_text(f"photo of tbskowl, {scene}")
log(f"dataset: {len(SCENES)} images")
# baseline BEFORE training: the trigger word alone means nothing to the base model
(OUT / "before_lora.png").write_bytes(zimage(tok, models, "photo of tbskowl on a red velvet cushion", 4242, 768))
curl(f"{SWAP}/api/models/unload/invokeai", "POST", timeout=240)

# ---- 2. upload + job, exactly like the UI -------------------------------------------------------
pw = V["ai_toolkit"]["ui_password"]
c, r = curl(f"https://{AITK}/api/datasets/create", "POST", {"name": DATASET}, pw)
if c != 200:
    die(f"dataset create {c} {r}")
files = [("datasetName", DATASET)] + [("files", f"@{p}") for p in sorted(ds.iterdir())]
c, r = curl(f"https://{AITK}/api/datasets/upload", "POST", token=pw, form=files, timeout=300)
if c != 200:
    die(f"dataset upload {c} {r}")
# Mirrors the UI's "Z-Image Turbo (w/ Training Adapter)" preset + defaultJobConfig. Do NOT turn on
# cache_text_embeddings: it runs the Qwen3 encoder next to the quantized transformer and OOMs 24 GB (run 3).
cfg = {"job": "extension", "config": {"name": JOB, "process": [{
    "type": "diffusion_trainer", "training_folder": r"C:\llm\ai-toolkit\output", "device": "cuda",
    "trigger_word": "tbskowl", "performance_log_every": 10,
    "network": {"type": "lora", "linear": RANK, "linear_alpha": RANK},
    "save": {"dtype": "bf16", "save_every": EVERY, "max_step_saves_to_keep": 3, "save_format": "diffusers", "push_to_hub": False},
    "datasets": [{"folder_path": rf"C:\llm\ai-toolkit\datasets\{DATASET}", "caption_ext": "txt", "caption_dropout_rate": 0.05,
                  "resolution": [512], "cache_latents_to_disk": False, "num_repeats": 1}],
    "train": {"batch_size": 1, "steps": STEPS, "gradient_accumulation": 1, "train_unet": True, "train_text_encoder": False,
              "gradient_checkpointing": True, "noise_scheduler": "flowmatch", "optimizer": "adamw8bit", "lr": 0.0001,
              "timestep_type": "weighted", "dtype": "bf16", "disable_sampling": not LONG, "skip_first_sample": True,
              "cache_text_embeddings": False, "unload_text_encoder": False},
    "logging": {"log_every": 1, "use_ui_logger": True},
    "model": {"name_or_path": "Tongyi-MAI/Z-Image-Turbo", "arch": "zimage:turbo", "quantize": True, "qtype": "qfloat8",
              "quantize_te": True, "qtype_te": "qfloat8", "low_vram": True,
              "assistant_lora_path": "ostris/zimage_turbo_training_adapter/zimage_turbo_training_adapter_v2.safetensors"},
    "sample": {"sampler": "flowmatch", "sample_every": EVERY, "width": 512, "height": 512, "samples": [{"prompt": "photo of tbskowl on a red velvet cushion", "seed": 4242}],
               "guidance_scale": 1, "sample_steps": 9}}]}, "meta": {"name": JOB, "version": "1.0"}}
c, job = curl(f"https://{AITK}/api/jobs", "POST", {"name": JOB, "gpu_ids": "0", "job_config": cfg}, pw)
if c != 200:
    die(f"job create {c} {job}")
jid = job["id"]
curl(f"https://{AITK}/api/jobs/{jid}/start", token=pw)
curl(f"https://{AITK}/api/queue/0/start", token=pw)
log(f"job {jid} queued + queue started")

# ---- 3. training mode -----------------------------------------------------------------------------
saw_down = False
while True:
    time.sleep(15)
    j = curl(f"https://{AITK}/api/jobs?id={jid}", token=pw)[1]
    l = lanes()
    saw_down |= (l is None and j.get("status") == "running")
    if j.get("status") in ("completed", "error", "stopped"):
        break
    log(f"job {j.get('status')} step={j.get('step')} info={str(j.get('info'))[:60]!r} llama-swap={'DOWN' if l is None else l}")
log(f"job ended: {j.get('status')} {str(j.get('info'))[:200]}")
if j.get("status") != "completed":
    die("training did not complete")
if not saw_down:
    die("llama-swap was never down while training ran (training mode did not engage)")
for _ in range(24):
    if lanes() is not None:
        break
    time.sleep(5)
if lanes() is None:
    die("llama-swap did not come back after training (training mode stuck)")
log("training mode engaged during the run and released after it")

# ---- 4/5. InvokeAI picks the LoRA up -------------------------------------------------------------
tok, models = invoke_session()
want = f"{JOB} (my LoRA)"
for _ in range(36):
    if want in models:
        break
    time.sleep(5)
    c, r = curl(f"https://{INV}/api/v2/models/", token=tok)
    if c != 200:  # evicted by an LLM/WhisperX request meanwhile (designed hand-off): wake + sign in again
        log(f"InvokeAI evicted while waiting (http {c}); waking again")
        tok, models = invoke_session()
        continue
    models = {m["name"]: m for m in r["models"]}
if want not in models:
    die(f"LoRA not auto-registered in InvokeAI (have: {sorted(n for n in models if 'LoRA' in n)})")
log(f"InvokeAI registered {want!r}: base={models[want]['base']} format={models[want]['format']}")
(OUT / "after_lora.png").write_bytes(zimage(tok, models, "photo of tbskowl on a red velvet cushion", 4242, 768, want, 1.0))
curl(f"{SWAP}/api/models/unload/invokeai", "POST", timeout=240)
log(f"ACCEPT_OK compare {OUT}/before_lora.png vs {OUT}/after_lora.png")
