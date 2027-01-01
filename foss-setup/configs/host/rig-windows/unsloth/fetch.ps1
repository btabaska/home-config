# rig-win-18: fetch the Creative Studio model set into the HF cache Studio reads, outside Studio, so a
# llama-swap eviction of the unsloth lane cannot cut a download. One-shot task \rig\rig-unsloth-fetch.
$ErrorActionPreference = 'Continue'
$log = 'C:\llm\unsloth\logs\fetch.log'
$hf = 'C:\llm\unsloth\studio\unsloth_studio\Scripts\hf.exe'
$env:HF_HUB_ENABLE_HF_TRANSFER = '0'
$jobs = Get-Content -Raw 'C:\llm\unsloth\fetch-jobs.json' | ConvertFrom-Json
foreach ($j in $jobs) {
    foreach ($try in 1..3) {
        "$(Get-Date -Format s) START $($j.repo) ($($j.files.Count) files) try $try" | Add-Content $log
        & $hf download $j.repo @($j.files) *>> $log
        if ($LASTEXITCODE -eq 0) { "$(Get-Date -Format s) DONE $($j.repo)" | Add-Content $log; break }
        "$(Get-Date -Format s) FAIL $($j.repo) exit $LASTEXITCODE" | Add-Content $log
        Start-Sleep -Seconds 30
    }
}
# A Studio download that was cut off left a "cancelled" marker that hides the model from every picker.
& 'C:\llm\unsloth\studio\unsloth_studio\Scripts\python.exe' 'C:\llm\unsloth\clear-stale-markers.py' --apply *>> $log
"$(Get-Date -Format s) ALL FINISHED" | Add-Content $log
