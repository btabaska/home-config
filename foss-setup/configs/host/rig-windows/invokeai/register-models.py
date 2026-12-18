"""rig-win-11: register the fetch-models.ps1 files with InvokeAI, in place (no copy), and create the
admin account on a fresh install (the first account becomes admin — do it before anyone else can).
Idempotent. Run on the rig while InvokeAI is up:
    C:\\llm\\invokeai\\.venv\\Scripts\\python.exe -I C:\\llm\\invokeai\\register-models.py
Creds: C:\\llm\\invokeai\\secrets\\admin.json (vault invokeai.*).
"""
import json
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

API = "http://127.0.0.1:9090/api"
SRC = pathlib.Path(r"C:\llm\invokeai\models-src")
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


_, status = call("GET", "/v1/auth/status")
if isinstance(status, dict) and any(k.startswith("setup") and v for k, v in status.items()):
    code, r = call("POST", "/v1/auth/setup", {"email": CREDS["email"], "display_name": "Admin", "password": CREDS["password"]})
    print("admin setup:", code)
code, r = call("POST", "/v1/auth/login", {"email": CREDS["email"], "password": CREDS["password"]})
assert code == 200, f"login failed: {code} {r}"
tok = r["token"]

_, have = call("GET", "/v2/models/", token=tok)
paths = {pathlib.Path(m["path"]).name for m in have["models"]}
jobs = []
for f in sorted(SRC.rglob("*")):
    if not f.is_file() or f.suffix == ".ok" or not f.with_name(f.name + ".ok").exists():
        continue
    if f.name in paths:
        print(f"skip  {f.name} (registered)")
        continue
    code, job = call("POST", "/v2/models/install", {"name": NAMES.get(f.name, f.stem)}, tok,
                     {"source": str(f), "inplace": "true"})
    print(f"install {f.name}: {code}" + ("" if code == 201 else f" {job}"))
    if code == 201:
        jobs.append(job["id"])

for jid in jobs:
    for _ in range(600):
        _, j = call("GET", f"/v2/models/install/{jid}", token=tok)
        if j["status"] in ("completed", "error", "cancelled"):
            print(f"job {jid}: {j['status']} {j.get('error') or ''}")
            break
        time.sleep(2)

_, have = call("GET", "/v2/models/", token=tok)
for m in sorted(have["models"], key=lambda m: (m["type"], m["name"])):
    print(f"  {m['type']:<14} {m['base']:<12} {m['format']:<18} {m['name']}  key={m['key']}")
