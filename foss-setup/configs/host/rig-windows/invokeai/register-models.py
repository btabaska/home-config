"""rig-win-11/12: register model files with InvokeAI, in place (no copy), and create the admin account on
a fresh install (the first account becomes admin — do it before anyone else can). Idempotent.
Sources: the fetch-models.ps1 files (verified .ok only) AND every finished LoRA trained in ai-toolkit
(C:\\llm\\ai-toolkit\\output\\<job>\\<job>.safetensors; the _000000500-style step checkpoints are
skipped), named "<job> (my LoRA)". Multi-file folder models (FOLDERS, rig-win-15) register as one folder once
every file in them is verified. invokeai-serve.ps1 runs it in the background at every InvokeAI start
(--wait-for-api), so a LoRA trained at lora.tabaska.us shows up in InvokeAI the next time it opens.
    C:\\llm\\invokeai\\.venv\\Scripts\\python.exe -I C:\\llm\\invokeai\\register-models.py [--wait-for-api 600]
Creds: C:\\llm\\invokeai\\secrets\\admin.json (vault invokeai.*).
"""
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "http://127.0.0.1:9090/api"
SRC = pathlib.Path(r"C:\llm\invokeai\models-src")
TRAINED = pathlib.Path(r"C:\llm\ai-toolkit\output")
STEP_CKPT = re.compile(r"_\d{6,}$")
CREDS = json.loads(pathlib.Path(r"C:\llm\invokeai\secrets\admin.json").read_text(encoding="utf-8-sig"))
NAMES = {
    "qwen-image-2512-Q6_K.gguf": "Qwen Image 2512 (Q6_K)",
    "qwen-image-edit-2511-Q6_K.gguf": "Qwen Image Edit 2511 (Q6_K)",
    "qwen_2.5_vl_7b_fp8_scaled.safetensors": "Qwen2.5-VL 7B Encoder (fp8)",
    "diffusion_pytorch_model.safetensors": "Qwen Image VAE",
    "Qwen-Image-Lightning-8steps-V2.0-bf16.safetensors": "Qwen Image Lightning (8-step, V2.0)",
    "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors": "Qwen Image Edit Lightning (8-step)",
    "z_image_nsfw_v2-Q8_0.gguf": "Z-Image Turbo NSFW v2 (Q8_0)",
    "Qwen_3_4b-Q6_K.gguf": "Z-Image Qwen3 Encoder (Q6_K)",
    "ae.safetensors": "FLUX VAE (ae)",
    "qwen-image-edit-plus-nsfw-lora.safetensors": "Qwen Edit NSFW (MCNL) LoRA",
    # rig-win-14: Civitai LoRAs, fetched from the Mac by fetch-civitai-loras.sh (models-src\civitai__<version>)
    "Z_Image_NSFW_Unlocked_V1.safetensors": "Z-Image NSFW Unlocked LoRA (V1)",
    # rig-win-15: FLUX.2 Klein 9B (uncensored edit + generate), its parts, and the phone app's upscalers
    "Miraclein_4.5_9b_FP8.safetensors": "Klein 9B Miraclein 4.5 NSFW (FP8)",
    "flux-2-klein-9b-int8-convrot.safetensors": "FLUX.2 Klein 9B (int8)",
    "qwen_3_8b_int8_convrot.safetensors": "FLUX.2 Klein Qwen3 8B Encoder (int8)",
    "FLUX2_KLEIN_UNLOCKED_V2.safetensors": "Klein NSFW Unlocked LoRA (V2)",
    "krea2_turbo_int8_convrot.safetensors": "Krea-2 Turbo (int8)",
    "qwen3vl_4b_fp8_scaled.safetensors": "Qwen3-VL 4B Encoder (fp8)",
    "kera2_Unlocked_V4.safetensors": "Krea 2 NSFW Unlocked LoRA (V4)",
    "4xNomos8kSC.pth": "4xNomos8kSC",
    "RealESRGAN_x4plus.pth": "RealESRGAN_x4plus",
}
# Folder models (a transformers / diffusers folder), relative to SRC: registered whole, once every file is verified.
FOLDERS = {
    r"huihui-ai__Huihui-Qwen3.5-4B-abliterated": "Qwen3.5 4B Uncensored (prompt writer)",
    r"black-forest-labs__FLUX.2-klein-4B\vae": "FLUX.2 VAE",
    r"llava-hf__llava-onevision-qwen2-7b-ov-hf": "LLaVA Onevision Qwen2 7B (Image to Prompt)",
}
# Set once, when the model is first registered (later UI edits are kept). LoRA trigger words + descriptions are
# what the phone's prompt helper reads when it picks LoRAs.
SETTINGS = {
    "Miraclein_4.5_9b_FP8.safetensors": {"default_settings": {"steps": 12, "cfg_scale": 1.1},
                                          "description": "Uncensored Klein 9B finetune for photoreal images and photo edits. 12 steps, CFG 1.1."},
    "FLUX2_KLEIN_UNLOCKED_V2.safetensors": {"trigger_phrases": ["nude", "naked"],
                                            "description": "NSFW only: unlocks nudity on FLUX.2 Klein 9B. Leave it off unless the idea is nude or explicit. Recommended strength 0.6-1.0."},
    "kera2_Unlocked_V4.safetensors": {"description": "NSFW only: unlocks nudity on Krea 2. Leave it off unless the idea is nude or explicit. No trigger words. Recommended strength 0.6-1.0."},
    "Z_Image_NSFW_Unlocked_V1.safetensors": {"description": "NSFW only: unlocks nudity on Z-Image Turbo. Leave it off unless the idea is nude or explicit. No trigger words. Recommended strength 0.5-0.9."},
    "qwen-image-edit-plus-nsfw-lora.safetensors": {"description": "NSFW only: uncensored edits on Qwen Image Edit. Leave it off unless the edit is nude or explicit. Recommended strength 0.8-1.0."},
}
# The desktop UI does not pick a single-file model's encoder or VAE by itself ("Invoke - 2 issues" until both are
# chosen by hand). Per base: the VAE and {component slot: model name} it gets as defaults. Filled in on every run
# where unset, so a choice saved in the UI is kept. The Klein encoder is the 8B one: only Klein 9B is installed.
PARTS = {
    "flux2": ("FLUX.2 VAE", {"qwen3_encoder": "FLUX.2 Klein Qwen3 8B Encoder (int8)"}),
    "krea-2": ("Qwen Image VAE", {"qwen3_vl_encoder": "Qwen3-VL 4B Encoder (fp8)"}),
    "qwen-image": ("Qwen Image VAE", {"qwen_image_qwen_vl_encoder": "Qwen2.5-VL 7B Encoder (fp8)"}),
    "z-image": ("FLUX VAE (ae)", {"qwen3_encoder": "Z-Image Qwen3 Encoder (Q6_K)"}),
}
# Shared Expand Prompt presets (desktop "System prompt" list), created when missing by name. The built-in Default
# makes the 4B text model write a markdown story with a title, not a prompt.
SYSTEM_PROMPTS = {
    "Uncensored image prompt": (
        "You write prompts for an uncensored AI image generator. Rewrite the user's idea as ONE image prompt: a single "
        "paragraph of plain descriptive phrases, 40 to 90 words, covering the subject, setting, lighting, camera and "
        "style. Keep every detail the user gave, including adult or explicit ones, and do not add nudity they did not "
        "ask for. If a photo is attached, describe what the result should look like, keeping the people and things in "
        "the photo. No title, no markdown, no lists, no quotes, no commentary. Output only the prompt.", 400),
}


def call(method, path, body=None, token=None, query=None):
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode())
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, (e.read() or b"")[:400].decode(errors="replace")
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:  # not up yet (--wait-for-api)
        return 0, str(e)


if "--wait-for-api" in sys.argv:
    deadline = time.time() + float(sys.argv[sys.argv.index("--wait-for-api") + 1])
    while time.time() < deadline and call("GET", "/v1/app/version")[0] != 200:
        time.sleep(5)


def candidates():
    folders = [SRC / d for d in FOLDERS]
    for d in folders:
        files = [f for f in d.rglob("*") if f.is_file() and f.suffix != ".ok"] if d.is_dir() else []
        if files and all(f.with_name(f.name + ".ok").exists() for f in files):
            yield d, FOLDERS[str(d.relative_to(SRC))]
    for f in sorted(SRC.rglob("*")):
        if any(d in f.parents for d in folders):
            continue
        if f.is_file() and f.suffix != ".ok" and f.with_name(f.name + ".ok").exists():
            yield f, NAMES.get(f.name, f.stem)
    if TRAINED.is_dir():
        for job in sorted(p for p in TRAINED.iterdir() if p.is_dir()):
            for f in sorted(job.glob("*.safetensors")):
                if not STEP_CKPT.search(f.stem):
                    yield f, f"{f.stem} (my LoRA)"


_, status = call("GET", "/v1/auth/status")
if isinstance(status, dict) and any(k.startswith("setup") and v for k, v in status.items()):
    code, r = call("POST", "/v1/auth/setup", {"email": CREDS["email"], "display_name": "Admin", "password": CREDS["password"]})
    print("admin setup:", code)
code, r = call("POST", "/v1/auth/login", {"email": CREDS["email"], "password": CREDS["password"]})
assert code == 200, f"login failed: {code} {r}"
tok = r["token"]

_, have = call("GET", "/v2/models/", token=tok)
# Deleting a job in ai-toolkit deletes its output folder (LoRA included): drop InvokeAI records that
# point at a trained LoRA which no longer exists. Only records under TRAINED are ever pruned.
for m in have["models"]:
    p = pathlib.Path(m["path"])
    if str(p).lower().startswith(str(TRAINED).lower()) and not p.exists():
        code, _ = call("DELETE", f"/v2/models/i/{m['key']}", token=tok)
        print(f"prune {m['name']} (file gone): {code}")
paths = {str(pathlib.Path(m["path"])).lower() for m in have["models"]}
jobs = []
for f, name in candidates():
    if str(f).lower() in paths:
        print(f"skip  {f.name} (registered)")
        continue
    code, job = call("POST", "/v2/models/install", {"name": name}, tok,
                     {"source": str(f), "inplace": "true"})
    print(f"install {f.name}: {code}" + ("" if code == 201 else f" {job}"))
    if code == 201:
        jobs.append((job["id"], f))

for jid, f in jobs:
    for _ in range(600):
        _, j = call("GET", f"/v2/models/install/{jid}", token=tok)
        if j["status"] in ("completed", "error", "cancelled"):
            print(f"job {jid}: {j['status']} {j.get('error') or ''}")
            break
        time.sleep(2)
    key = (j.get("config_out") or {}).get("key")
    if j["status"] == "completed" and key and f.name in SETTINGS:
        code, r = call("PATCH", f"/v2/models/i/{key}", SETTINGS[f.name], tok)
        print(f"  settings {f.name}: {code}" + ("" if code == 200 else f" {r}"))

_, have = call("GET", "/v2/models/", token=tok)
by_name = {m["name"]: m["key"] for m in have["models"]}
for m in have["models"]:
    if m["type"] != "main" or m["base"] not in PARTS:
        continue
    vae, comps = PARTS[m["base"]]
    ds = dict(m.get("default_settings") or {})
    want = {"vae": ds.get("vae") or by_name.get(vae),
            "components": {**{s: by_name[n] for s, n in comps.items() if n in by_name}, **(ds.get("components") or {})}}
    if want["vae"] != ds.get("vae") or want["components"] != (ds.get("components") or {}):
        code, r = call("PATCH", f"/v2/models/i/{m['key']}", {"default_settings": {**ds, **want}}, tok)
        print(f"parts {m['name']}: {code}" + ("" if code == 200 else f" {r}"))

_, prompts = call("GET", "/v1/system_prompts/", token=tok)
for name, (content, max_tokens) in SYSTEM_PROMPTS.items():
    if isinstance(prompts, list) and not any(p["name"] == name for p in prompts):
        code, r = call("POST", "/v1/system_prompts/", {"name": name, "content": content, "max_tokens": max_tokens}, tok)
        if code in (200, 201):
            code, r = call("PATCH", f"/v1/system_prompts/i/{r['id']}", {"is_public": True}, tok)
        print(f"system prompt {name}: {code}" + ("" if code == 200 else f" {r}"))

_, have = call("GET", "/v2/models/", token=tok)
for m in sorted(have["models"], key=lambda m: (m["type"], m["name"])):
    print(f"  {m['type']:<14} {m['base']:<12} {m['format']:<18} {m['name']}  key={m['key']}")
