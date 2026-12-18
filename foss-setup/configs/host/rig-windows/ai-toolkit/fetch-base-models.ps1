# rig-win-12: pre-fetch training base models into ai-toolkit's Hugging Face cache (HF_HOME =
# C:\llm\ai-toolkit-rig\hf-cache, the same one aitk-serve.ps1 gives jobs) — so a training run does not
# spend its training-mode window (AI lanes off) downloading 33 GB. Resumable; hf verifies each file.
#   Tongyi-MAI/Z-Image-Turbo                 ~32.9 GB  base for Z-Image LoRAs (diffusers layout)
#   ostris/zimage_turbo_training_adapter     ~0.5 GB   de-distill adapter the zimage arch trains against
# Add Qwen-Image here only if/when Qwen LoRAs are wanted (~40 GB; tight on 24 GB, see the runbook).
$ErrorActionPreference = 'Stop'
$env:HF_HOME = 'C:\llm\ai-toolkit-rig\hf-cache'
$env:HF_HUB_ENABLE_HF_TRANSFER = '0'
$hf = 'C:\llm\ai-toolkit\.venv\Scripts\hf.exe'
foreach ($repo in 'Tongyi-MAI/Z-Image-Turbo', 'ostris/zimage_turbo_training_adapter') {
    "fetch $repo"
    & $hf download $repo --quiet | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "hf download failed: $repo" }
    "ok    $repo"
}
"cache: {0:N1} GB" -f ((Get-ChildItem $env:HF_HOME -Recurse -File | Measure-Object Length -Sum).Sum / 1GB)
