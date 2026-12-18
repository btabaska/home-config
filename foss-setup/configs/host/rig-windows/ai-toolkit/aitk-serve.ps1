# rig-win-12: the ai-toolkit web UI + job worker (`npm run start` = worker + file server on :8675, all
# interfaces; firewall rule rig-ai-toolkit-in limits it to the mini's Caddy). Action of task
# \rig\rig-ai-toolkit (at boot). The UI uses no GPU; training jobs it launches go through the
# training-mode gate (sitecustomize) and inherit this environment (HF_HOME, auth).
# Live copy: C:\llm\ai-toolkit-rig\aitk-serve.ps1. Repo: configs/host/rig-windows/ai-toolkit/.
$rig = 'C:\llm\ai-toolkit-rig'
$env:AI_TOOLKIT_AUTH = (Get-Content -Raw "$rig\secrets\auth.txt").Trim()
$env:HF_HOME = "$rig\hf-cache"
$env:PATH = "$rig\tools\node-v26.14.0-win-x64;$env:PATH"
$log = "$rig\logs\ai-toolkit-ui.log"
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
if ((Test-Path $log) -and (Get-Item $log).Length -gt 50MB) { Move-Item -Force $log "$log.1" }
Set-Location 'C:\llm\ai-toolkit\ui'
& npm run start *>> $log
