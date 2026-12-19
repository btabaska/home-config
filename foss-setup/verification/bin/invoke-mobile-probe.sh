#!/usr/bin/env bash
# rig-win-13: InvokeAI Mobile at https://invoke.tabaska.us/mobile/ (runbooks/invokeai.md). Never wakes InvokeAI.
# Always: Caddy serves the PATCHED bundle (Qwen/Z-Image graph builders present, same-origin config) and the
# page shell is either the app or the wake page. Only while InvokeAI is already up: every node type and field
# the patch's graphs send still exists in InvokeAI's OpenAPI schema — an InvokeAI upgrade that renames one
# breaks the phone app with nothing else noticing. rig-win-15 adds the Klein (flux2_*) and Krea-2 graphs, the
# prompt helper's /api/v1/utilities/expand-prompt route.
# Output: INVOKE_MOBILE_OK asleep|live nodes=<n> | INVOKE_MOBILE_FAIL <why>
set -uo pipefail
H=invoke.tabaska.us
get() { curl -sk -m 15 --resolve "$H:443:127.0.0.1" "https://$H$1"; }

shell=$(get /mobile/)
js=$(get /mobile/app.js)
cfg=$(get /mobile/config.js)
{ grep -q 'function qwenGraph' <<<"$js" && grep -q 'function zImageGraph' <<<"$js" && grep -q 'function krea2Graph' <<<"$js" \
  && grep -q 'function localChat' <<<"$js"; } \
  || { echo "INVOKE_MOBILE_FAIL app.js is not the patched build (re-run caddy/invoke-mobile/build.sh)"; exit 0; }
grep -q 'baseUrl: location.origin' <<<"$cfg" || { echo "INVOKE_MOBILE_FAIL config.js missing or not same-origin"; exit 0; }
if grep -q 'Starting InvokeAI' <<<"$shell"; then echo "INVOKE_MOBILE_OK asleep"; exit 0; fi
grep -q 'id="t2i-shape"' <<<"$shell" || { echo "INVOKE_MOBILE_FAIL /mobile/ served neither the app nor the wake page"; exit 0; }

get /openapi.json | python3 -c '
import json, sys
need = {
    "qwen_image_model_loader": ["model", "vae_model", "qwen_vl_encoder_model"],
    "qwen_image_text_encoder": ["prompt", "reference_images", "quantization"],
    "qwen_image_denoise": ["latents", "reference_latents", "cfg_scale", "steps", "seed", "width", "height", "denoising_start"],
    "qwen_image_i2l": ["image", "width", "height"],
    "qwen_image_l2i": [],
    "qwen_image_lora_collection_loader": ["loras", "transformer"],
    "z_image_model_loader": ["model", "qwen3_encoder_model", "vae_model"],
    "z_image_text_encoder": ["prompt"],
    "z_image_denoise": ["latents", "guidance_scale", "steps", "seed", "width", "height", "denoising_start", "scheduler"],
    "z_image_i2l": ["image"],
    "z_image_l2i": [],
    "z_image_lora_collection_loader": ["loras", "transformer", "qwen3_encoder"],
    "img_resize": ["image", "width", "height"],
    "flux2_klein_model_loader": ["model", "vae_model", "qwen3_encoder_model"],
    "flux2_klein_text_encoder": ["prompt", "qwen3_encoder", "max_seq_len"],
    "flux2_denoise": ["latents", "kontext_conditioning", "num_steps", "denoising_start", "width", "height", "seed"],
    "flux_kontext": ["image"],
    "flux2_vae_encode": ["image"],
    "flux2_vae_decode": [],
    "flux2_klein_lora_collection_loader": ["loras", "transformer", "qwen3_encoder"],
    "krea2_model_loader": ["model", "vae_model", "qwen3_vl_encoder_model"],
    "krea2_text_encoder": ["prompt", "qwen3_vl_encoder"],
    "krea2_denoise": ["latents", "cfg_scale", "steps", "seed", "width", "height", "denoising_start"],
    "krea2_lora_collection_loader": ["loras", "transformer", "qwen3_vl_encoder"],
}
try:
    spec = json.load(sys.stdin); schemas = spec["components"]["schemas"]
except Exception as e:
    print(f"INVOKE_MOBILE_FAIL openapi unreadable: {e}"); sys.exit()
by_type = {}
for s in schemas.values():
    t = s.get("properties", {}).get("type", {}).get("default")
    if t: by_type[t] = s.get("properties", {})
bad = []
for t, fs in need.items():
    if t not in by_type: bad.append(t + "(missing)")
    elif any(f not in by_type[t] for f in fs): bad.append(t + str([f for f in fs if f not in by_type[t]]))
if "/api/v1/utilities/expand-prompt" not in spec.get("paths", {}): bad.append("expand-prompt route(missing)")
print(f"INVOKE_MOBILE_FAIL InvokeAI schema drift: {bad}" if bad else f"INVOKE_MOBILE_OK live nodes={len(need)}")
'
