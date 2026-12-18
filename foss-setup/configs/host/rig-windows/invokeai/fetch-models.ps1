# rig-win-11: model files for InvokeAI, fetched OUTSIDE InvokeAI (an LLM request evicts the InvokeAI
# lane, which would kill a download running inside it), then registered in place from disk by
# register-models.py. Resumable (curl -C -), sha256-checked against each file's Hugging Face LFS oid.
# Sources = InvokeAI 7.0.0's own starter-model URLs (starter_models/*.py), except the FLUX VAE (the
# black-forest-labs repo is gated; Comfy-Org's ae.safetensors is the same VAE) and the two NSFW
# community models chosen 2026-12-18 (docs/invokeai-plan.md). ~58.7 GB.
$ErrorActionPreference = 'Stop'
$dst = 'C:\llm\invokeai\models-src'
$files = @(
    # Qwen-Image 2512 (generate) + Edit 2511 (edit), Q6_K: ~18 GB each, fit 24 GB whole
    @{ repo = "unsloth/Qwen-Image-2512-GGUF"; file = "qwen-image-2512-Q6_K.gguf"; sha = "05f541bf5c61590fe59cc0e9d9dfa7f75fa8042ab1ff47f22323f782e056d3d9" }
    @{ repo = "unsloth/Qwen-Image-Edit-2511-GGUF"; file = "qwen-image-edit-2511-Q6_K.gguf"; sha = "5107c54a85d8e3ac76615612dee244268b53270d2091b525e325fc05cc84d8fd" }
    # Qwen2.5-VL-7B fp8 text encoder: has the vision tower edits need (a GGUF encoder does not)
    @{ repo = "Comfy-Org/Qwen-Image_ComfyUI"; file = "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"; sha = "cb5636d852a0ea6a9075ab1bef496c0db7aef13c02350571e388aea959c5c0b4" }
    @{ repo = "Qwen/Qwen-Image-Edit-2511"; file = "vae/diffusion_pytorch_model.safetensors"; sha = "0c8bc8b758c649abef9ea407b95408389a3b2f610d0d10fcb054fe171d0a8344" }
    # Lightning 8-step LoRAs (CFG 1): ~10-20 s per image instead of minutes
    @{ repo = "lightx2v/Qwen-Image-Lightning"; file = "Qwen-Image-Lightning-8steps-V2.0-bf16.safetensors"; sha = "5bdbf69912280a9944be9b3aacd8db0cfbb429fcbd66c994d7b38b5a37e357ee" }
    @{ repo = "lightx2v/Qwen-Image-Edit-2511-Lightning"; file = "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors"; sha = "a9e81a58a78f260f67b337a6f615e8fa4cd3bc79847c77b7d61a581b789b1ba8" }
    # Uncensored: Z-Image Turbo NSFW v2 (Apache-2.0) + its Qwen3-4B encoder + FLUX VAE; MCNL edit LoRA
    @{ repo = "lesliemore/z-image-turbo-nsfw-v2-GGUF"; file = "z_image_nsfw_v2-Q8_0.gguf"; sha = "e5924b423618390e72ba478997307fa1a7e8d85aaa755c6e2dd57bbeb6430034" }
    @{ repo = "worstplayer/Z-Image_Qwen_3_4b_text_encoder_GGUF"; file = "Qwen_3_4b-Q6_K.gguf"; sha = "f53c054dcefa2d5b78a4a2a7f79460c6ea56bb25128ad87421e2c8c40add6abd" }
    @{ repo = "Comfy-Org/z_image_turbo"; file = "split_files/vae/ae.safetensors"; sha = "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38" }
    @{ repo = "ScottzillaSystems/qwen-image-edit-plus-nsfw-lora"; file = "qwen-image-edit-plus-nsfw-lora.safetensors"; sha = "16c4841028615bb82c38e79756c0abad42494d85bca0daebc2939384a74d86bb" }
)
foreach ($f in $files) {
    $dir = Join-Path $dst ($f.repo -replace '/', '__')
    $out = Join-Path $dir (Split-Path $f.file -Leaf)
    New-Item -ItemType Directory -Force $dir | Out-Null
    if ((Test-Path $out) -and (Test-Path "$out.ok")) { "ok    $out (verified earlier)"; continue }
    "fetch $($f.repo)/$($f.file)"
    & curl.exe -sS -L --fail --retry 10 --retry-all-errors -C - -o $out "https://huggingface.co/$($f.repo)/resolve/main/$($f.file)"
    if ($LASTEXITCODE -ne 0) { throw "curl failed ($LASTEXITCODE): $($f.file)" }
    $got = (Get-FileHash $out -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $f.sha) { Remove-Item $out; throw "sha256 mismatch: $out got $got" }
    Set-Content "$out.ok" $f.sha
    "ok    $out"
}
"all $($files.Count) model files present + verified"
