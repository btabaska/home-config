#!/usr/bin/env python3
"""rig-win-12 checks for ai-toolkit (lora.tabaska.us) and training mode. Runs on the mini, through
Caddy like a browser (the mini's rig key is forced-command, so state is judged over HTTP).

  vhost       the UI answers and its API refuses an unauthenticated call       -> AITK_VHOST_OK
  api         signed in (AITK_UI_PASSWORD), the jobs API answers                -> AITK_API_OK active=<n>
  consistent  if llama-swap is down, an ai-toolkit job must be running (training mode by design);
              llama-swap down with no active job = training mode stuck = AI outage
              -> TRAINING_MODE_OK <why> | TRAINING_MODE_STUCK <why>
Gaming mode also stops llama-swap; the runner's skip_while_streaming covers that.
"""
import json
import os
import subprocess
import sys

HOST = "lora.tabaska.us"


def curl(url, token=None, timeout=15):
    cmd = ["curl", "-sk", "-m", str(timeout), "-w", "\n%{http_code}", "--resolve", f"{HOST}:443:127.0.0.1"]
    if token:
        cmd += ["-H", f"Authorization: Bearer {token}"]
    out = subprocess.run(cmd + [url], capture_output=True, timeout=timeout + 5).stdout
    body, _, code = out.rpartition(b"\n")
    return int(code or 0), body


def active_jobs():
    code, body = curl(f"https://{HOST}/api/jobs?only_active=true", os.environ["AITK_UI_PASSWORD"])
    if code != 200:
        return None, code
    return json.loads(body)["jobs"], code


mode = sys.argv[1] if len(sys.argv) > 1 else "vhost"
if mode == "vhost":
    ui, _ = curl(f"https://{HOST}/")
    api, _ = curl(f"https://{HOST}/api/jobs")
    ok = ui == 200 and api == 401
    print(("AITK_VHOST_OK" if ok else "AITK_VHOST_FAIL") + f" ui={ui} unauth_api={api}")
elif mode == "api":
    jobs, code = active_jobs()
    print(f"AITK_API_OK active={len(jobs)}" if jobs is not None else f"AITK_API_FAIL http={code}")
elif mode == "consistent":
    r = subprocess.run(["curl", "-s", "-m", "8", "-o", "/dev/null", "-w", "%{http_code}",
                        "http://192.168.10.12:9292/running"], capture_output=True, text=True)
    if r.stdout == "200":
        print("TRAINING_MODE_OK llama-swap up")
        sys.exit(0)
    jobs, code = active_jobs()
    if jobs is None:
        print(f"TRAINING_MODE_STUCK llama-swap down and ai-toolkit API unreachable (http={code})")
    elif any(j.get("status") in ("running", "stopping") for j in jobs):
        names = ",".join(j.get("name", "?") for j in jobs if j.get("status") in ("running", "stopping"))
        print(f"TRAINING_MODE_OK training in progress ({names}) — llama-swap paused by design")
    else:
        print("TRAINING_MODE_STUCK llama-swap down but no ai-toolkit job is running")
