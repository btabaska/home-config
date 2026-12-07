# rig-win-02: the Strata lane in the rig's Windows mode — Qwen3.8-Flash-Next ISTA IQ3_S,
# native Windows Strata (NOT WSL/Docker: under WSL the NVIDIA driver pins only ~1 GB, so
# experts stream from unpinned RAM and prompts slow down — Strata docs/DETAILS.md).
#
# Run by the scheduled task "rig-strata" (install-strata-task.ps1) at boot, as this user,
# highest privileges, Normal priority (Windows throttles Below-normal tasks: expert load
# crawled 821 s vs 35 s in Strata's own measurement). `strata launch --no-tui` downloads /
# prepares if needed, starts the server in the background and returns.
#
# Same settings as the CachyOS lane (local-ai-tooling docker/strata/strata-iq3_s.json):
# 128K, int8 KV, MTP drafting, text only, lazy (run-defaults.json "lazy_load": true, so the
# card stays free for NVENC until llama-swap's shim POSTs /load). Loopback only on :8090
# (the Linux debug port); clients come through llama-swap :9292 / LiteLLM :4000 in WSL,
# which reach Windows loopback through WSL mirrored networking. The key is always required.
$ErrorActionPreference = 'Stop'

$root = 'C:\llm\strata'
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'strata-serve.log'

# Key file: ACL'd to this user + SYSTEM + Administrators (vault ai_stack.strata_api_key).
$env:STRATA_API_KEY = (Get-Content (Join-Path $root 'secrets\strata.key') -Raw).Trim()
$strata = Join-Path $env:LOCALAPPDATA 'Strata\terminal\current\bin\strata.cmd'

"==== $(Get-Date -Format s) strata-serve start" | Add-Content $log
# --set: the two engine flags the CachyOS run config carries by hand (resident experts: RAM
# holds only what the GPU cache does not; 1200 MiB VRAM kept free for NVENC + the desktop).
& $strata launch --model iq3_s --data-dir $root --context 128k --kv int8 --vision off `
    --drafting mtp --mtp on --tune skip --access local --port 8090 --api-key-env STRATA_API_KEY `
    --set resident-experts=on --set vram-reserve-mib=1200 --yes --no-tui *>> $log
"==== $(Get-Date -Format s) strata launch exited $LASTEXITCODE" | Add-Content $log
exit $LASTEXITCODE
