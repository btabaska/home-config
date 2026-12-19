# rig-win-11: model files for InvokeAI, fetched OUTSIDE InvokeAI (an LLM request evicts the InvokeAI
# lane, which would kill a download running inside it), then registered in place from disk by
# register-models.py. Resumable (curl -C -), sha256-checked against each file's Hugging Face LFS oid.
# Sources = InvokeAI 7.0.0's own starter-model URLs (starter_models/*.py), except the FLUX VAE (the
# black-forest-labs repo is gated; Comfy-Org's ae.safetensors is the same VAE) and the two NSFW
# community models chosen 2026-12-18 (docs/invokeai-plan.md). ~58.7 GB.
# rig-win-15 (2026-12-19) adds ~66 GB: the Qwen3 8B encoder + FLUX.2 VAE for the Klein 9B models (those come
# from Civitai via fetch-civitai-loras.sh), Krea-2 Turbo, the Expand Prompt text LLM, the
# Image to Prompt LLaVA model, and the phone app's upscalers.
# Entry keys: repo + file (HF, main), or url (anything else); keep = keep the repo-relative path, for the
# multi-file folder models register-models.py registers as one folder (FOLDERS there).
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
    # rig-win-15: FLUX.2 Klein 9B (ungated sources; BFL's own 9B repos are gated). Klein 9B int8 = InvokeAI's starter
    # "FLUX.2 Klein 9B (int8)", the official distilled weights (base for the Civitai Klein LoRAs); encoder =
    # starter "FLUX.2 Klein Qwen3 8B Encoder (int8)"; the FLUX.2 VAE folder = starter "FLUX.2 VAE".
    @{ repo = "supermind/int8_convrot_models"; file = "text_encoders/qwen_3_8b_int8_convrot.safetensors"; sha = "d7c84f7e1b456f889f4cab9e11867b6697954d0d26ae550df04f89962a06b4cc" }
    @{ repo = "Winnougan/Klein9b-Distilled-Base-INT8-Convrot"; file = "flux-2-klein-9b-int8-convrot.safetensors"; sha = "8daaac4f1e869cea35a051fcc619c515b7ba003d319667c1db6ae798fa1e6db2" }
    @{ repo = "black-forest-labs/FLUX.2-klein-4B"; file = "vae/config.json"; sha = "0d6dfb69ae95a5e2ac9836284bbb63d8b38ce67b25ba2dff380752b2a10ab948"; keep = $true }
    @{ repo = "black-forest-labs/FLUX.2-klein-4B"; file = "vae/diffusion_pytorch_model.safetensors"; sha = "ca70d2202afe6415bdbcb8793ba8cd99fd159cfe6192381504d6c4d3036e0f04"; keep = $true }
    # rig-win-15: Expand Prompt / phone "Improve" text LLM. Qwen3.5 4B abliterated (Apache-2.0), vision-capable,
    # a transformers folder (InvokeAI's TextLLM loader; the mmproj GGUF in the repo is for llama.cpp, skipped).
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "chat_template.jinja"; sha = "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "config.json"; sha = "84fc0b3b4e3e4a02da2d093eb060b0bf7cb392a3b1a0ca06680ae3bb81a05072"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "generation_config.json"; sha = "265579a8b4ae793b451baf40b93fbb5e8c19a197899ad36c787f838ca8303254"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "model.safetensors.index.json"; sha = "df59e0e8f68ce1841a11ec0ba05e468a1413a7c5df5d1fa1e8b29a911a1b29d1"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "model-00001-of-00002.safetensors"; sha = "9d95b71dae3f683f8c7a3fc78c8ff458057dce97d5f99d37d49c0265e594560d"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "model-00002-of-00002.safetensors"; sha = "c6e0edcf7c7f454181d7378d8ed7188d24d068022bf42be30d3cbbfc2ae1dd90"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "processor_config.json"; sha = "14932921ca485d458a04dafd8069fbb0a4505622a48208d19ed247115801385b"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "tokenizer.json"; sha = "87a7830d63fcf43bf241c3c5242e96e62dd3fdc29224ca26fed8ea333db72de4"; keep = $true }
    @{ repo = "huihui-ai/Huihui-Qwen3.5-4B-abliterated"; file = "tokenizer_config.json"; sha = "e98f1901ac6f0adff67b1d540bfa0c36ac1a0cf59eb72ed78146ef89aafa1182"; keep = $true }
    # rig-win-15: Krea-2 Turbo (12B, 8 steps, no CFG) for the Krea 2 NSFW Unlocked LoRA: InvokeAI's starter
    # "Krea-2 Turbo (int8)" + "Qwen3-VL 4B Encoder (fp8)" (Comfy-Org/Krea-2, ungated); VAE = the Qwen Image VAE above
    @{ repo = "Comfy-Org/Krea-2"; file = "diffusion_models/krea2_turbo_int8_convrot.safetensors"; sha = "8e4eeda70dd5037ab1ba2bef6b417f9f901e26093117cf397f741fc1fdaaf3f1" }
    @{ repo = "Comfy-Org/Krea-2"; file = "text_encoders/qwen3vl_4b_fp8_scaled.safetensors"; sha = "54bd5144df0bbc25dd6ccadfcb826b521445a1b06ae5a42570bdd2974ca87094" }
    # rig-win-15: desktop "Image to Prompt" needs a LLaVA OneVision model: InvokeAI's starter "LLaVA Onevision Qwen2 7B"
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "added_tokens.json"; sha = "33e0fb93dadacb864bd2f2e8441e147daa2baceb67f94d3ef5283b495572cea0"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "chat_template.json"; sha = "2466d1704df30f0067f28d8e30e0190a1bf74e5b430942697af974d162a056bd"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "config.json"; sha = "69277c2c9ba8a4f61d2e72f79fbe02e043b8c3af670858a606818527f971a0c2"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "generation_config.json"; sha = "89dc53229f50b59570b6852056dafeac8116c458f1a748bff491b6d4d24d3b51"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "merges.txt"; sha = "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "model.safetensors.index.json"; sha = "e389b969d3b9b7120f136fbf6592cbbc1c07326157cae6f863fb64559261dae9"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "preprocessor_config.json"; sha = "3644c108b9f0fa53e62ff422a9be6639642f0e64dab4a71f961c7911d4386384"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "processor_config.json"; sha = "04e9899e93f2a412c94e153cab4081457c9a44defb3b2c0b9df673d42c42cdd0"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "special_tokens_map.json"; sha = "f4f79e08d97f4d1c87f8d89264f525c8789da3b73b3bb55d1e12f692f41a7b1b"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "tokenizer.json"; sha = "3c0ce3213b50ff38d8aa1e91136a2d2cb142a3f569246170872e439cb2a29d15"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "tokenizer_config.json"; sha = "b3151cdc153a44fa4e28abc8fc83567fc663aef7cd9dc041f5d66e617fe10b8e"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "video_preprocessor_config.json"; sha = "0ea9b672282b78353960b6069a521ed496a9f07c033e1e3362bff669234caa8d"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "vocab.json"; sha = "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "model-00001-of-00004.safetensors"; sha = "ad4cb27d2a3f6e987147619cf2508a5bbb1b6b4c2d5533501fcc4a287a90e5af"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "model-00002-of-00004.safetensors"; sha = "cfaed9e4ba187283a936fd6df5d55148a6de5a8416f1279778b364232c05f39a"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "model-00003-of-00004.safetensors"; sha = "86cb0bb7f7d57873b27f16fd66b54be71055e582a48ce26e30884bfb209dffd4"; keep = $true }
    @{ repo = "llava-hf/llava-onevision-qwen2-7b-ov-hf"; file = "model-00004-of-00004.safetensors"; sha = "a2d1e40e47e9b524efcbbcab68e97fe4e7aadfe9a51bc14b54cc2331c48ebff6"; keep = $true }
    # rig-win-15: upscalers (phone app default 4xNomos8kSC + InvokeAI's starter RealESRGAN_x4plus), GitHub releases
    @{ repo = "Phhofm/models"; url = "https://github.com/Phhofm/models/releases/download/4xNomos8kSC/4xNomos8kSC.pth"; sha = "d73b89267320411c7eb0ec7ab56ab17f1044f2408fed211588cee845bee48407" }
    @{ repo = "xinntao/Real-ESRGAN"; url = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"; sha = "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1" }
)
foreach ($f in $files) {
    $dir = Join-Path $dst ($f.repo -replace '/', '__')
    $url = if ($f.url) { $f.url } else { "https://huggingface.co/$($f.repo)/resolve/main/$($f.file)" }
    $rel = if ($f.keep) { $f.file -replace '/', '\' } else { Split-Path $url -Leaf }
    $out = Join-Path $dir $rel
    New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
    if ((Test-Path $out) -and (Test-Path "$out.ok")) { "ok    $out (verified earlier)"; continue }
    "fetch $url"
    & curl.exe -sS -L --fail --retry 10 --retry-all-errors -C - -o $out $url
    if ($LASTEXITCODE -ne 0) { throw "curl failed ($LASTEXITCODE): $url" }
    $got = (Get-FileHash $out -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $f.sha) { Remove-Item $out; throw "sha256 mismatch: $out got $got" }
    Set-Content "$out.ok" $f.sha
    "ok    $out"
}
"all $($files.Count) model files present + verified"
