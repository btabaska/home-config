#!/usr/bin/env bash
# rig-win-14: Civitai LoRAs (and, since rig-win-15, checkpoints) for InvokeAI. Civitai downloads need an API token (vault civitai.api_key) and the
# token stays on the Mac, so this runs HERE: download, sha256-check against Civitai's published hash, copy to
# the rig's models-src\civitai__<version>, and drop the .ok marker register-models.py looks for. It registers
# them right away if InvokeAI is up, else at the next InvokeAI start (invokeai-serve.ps1).
# Usage: configs/host/rig-windows/invokeai/fetch-civitai-loras.sh   (from foss-setup/)
# shellcheck disable=SC2029  # remote PowerShell args are meant to expand here, on the Mac
set -euo pipefail

VAULT=${VAULT:-.handoff-secrets.yaml}
WORK=${TMPDIR:-/tmp}/civitai-loras
# civitai model-version id | file id | file name | sha256 (from https://civitai.com/api/v1/models/<model>)
LORAS=(
  # NSFW UNLOCKED (The_Midnight_Lab, model 2063193) — Z-Image Turbo version. No trigger words; weight 0.5-0.9.
  "2628256|2515988|Z_Image_NSFW_Unlocked_V1.safetensors|4dee42a4652a02135295e102707507f52e982635b8c3911ff6cb2e7cfa17e0da"
  # rig-win-15: uncensored FLUX.2 Klein 9B. Miraclein 4.5 (model 2453960) = a Klein 9B finetune for generating
  # AND editing (author: 12 steps, Euler, CFG 1.1), FP8 so LoRAs patch onto it.
  "3478743|3384743|Miraclein_4.5_9b_FP8.safetensors|c6952b863438dbaea250f4d6b07ef3e3969233461eb14371b0a1a23334f9a92d"
  # Same NSFW UNLOCKED model as above, Klein 9B version. Trained words: nude, naked, ...
  "3030169|2908972|FLUX2_KLEIN_UNLOCKED_V2.safetensors|9a38cb177bdd829ebfe6953916f29ed7d9db249c967b7542d8f03050c9cf7592"
  # (Big Love K-Edit1, Civitai 897413 / 3408599, is shop-only: the API download 401s. Not used.)
  # The operator's own pick (rig-win-14): NSFW UNLOCKED, Krea 2 version, for Krea-2 Turbo. No trigger words.
  "3517138|3434393|kera2_Unlocked_V4.safetensors|a797c3e1dfdcf411a63a3867d50b43c672e96492b4cae21ef2fddb8e41137e83"
)

key=$(python3 -c 'import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))["civitai"]["api_key"])' "$VAULT")
mkdir -p "$WORK"
for row in "${LORAS[@]}"; do
  IFS='|' read -r ver fid name sha <<<"$row"
  out="$WORK/$name"
  if [ ! -f "$out" ] || [ "$(shasum -a 256 "$out" | cut -d' ' -f1)" != "$sha" ]; then
    echo "fetch $name (civitai version $ver)"
    # token goes in via a curl config on stdin, never on the command line
    printf 'header = "Authorization: Bearer %s"\n' "$key" \
      | curl -sS -L --fail --retry 5 -K - -o "$out" "https://civitai.com/api/download/models/$ver?fileId=$fid"
  fi
  got=$(shasum -a 256 "$out" | cut -d' ' -f1)
  [ "$got" = "$sha" ] || { echo "SHA MISMATCH $name: $got"; exit 1; }
  dir="C:/llm/invokeai/models-src/civitai__$ver"
  ssh rig-win "New-Item -ItemType Directory -Force '$dir' | Out-Null"
  scp -q "$out" "rig-win:$dir/$name"
  ssh rig-win "if ((Get-FileHash '$dir/$name' -Algorithm SHA256).Hash -eq '$sha') { New-Item -ItemType File -Force '$dir/$name.ok' | Out-Null; 'ok    $name' } else { 'RIG SHA MISMATCH $name'; exit 1 }"
done

if ssh rig-win "(Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 http://127.0.0.1:9090/api/v1/app/version).StatusCode" 2>/dev/null | grep -q 200; then
  ssh rig-win "& 'C:\\llm\\invokeai\\.venv\\Scripts\\python.exe' -I 'C:\\llm\\invokeai\\register-models.py'" | grep -E 'install|job|error' || true
else
  echo "InvokeAI is not running; the LoRAs register at its next start."
fi
