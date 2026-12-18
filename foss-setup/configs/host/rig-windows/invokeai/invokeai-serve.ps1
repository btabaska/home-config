# rig-win-11: the InvokeAI web server (:9090, all interfaces; firewall rule rig-invokeai-in limits it
# to the mini's Caddy). Action of task \rig\rig-invokeai, which has NO trigger: the llama-swap lane
# "invokeai" (C:\llm\llama\invoke-shim.ps1) starts it on demand and stops it when an LLM lane needs
# the card. Live copy: C:\llm\invokeai\invokeai-serve.ps1. Repo: configs/host/rig-windows/invokeai/.
$env:INVOKEAI_ROOT = 'C:\llm\invokeai\root'
$log = 'C:\llm\invokeai\logs\invokeai.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
if ((Test-Path $log) -and (Get-Item $log).Length -gt 50MB) { Move-Item -Force $log "$log.1" }
# rig-win-12: once the API answers, register any LoRA trained in ai-toolkit since the last start
# (C:\llm\ai-toolkit\output) so it is in InvokeAI's LoRA list without a manual import.
Start-Process -WindowStyle Hidden -FilePath 'C:\llm\invokeai\.venv\Scripts\python.exe' `
    -ArgumentList '-I', 'C:\llm\invokeai\register-models.py', '--wait-for-api', '600' `
    -RedirectStandardOutput 'C:\llm\invokeai\logs\register-models.log' -RedirectStandardError 'C:\llm\invokeai\logs\register-models.err'
& 'C:\llm\invokeai\.venv\Scripts\invokeai-web.exe' --root $env:INVOKEAI_ROOT *>> $log
