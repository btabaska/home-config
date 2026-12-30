# rig-win-18: the Unsloth Studio server (:8210, all interfaces; firewall rule rig-unsloth-in limits it
# to the mini's Caddy, which serves unsloth.tabaska.us). Action of task \rig\rig-unsloth, which has NO
# trigger: the llama-swap lane "unsloth" (C:\llm\llama\unsloth-shim.ps1) starts it on demand and stops
# it when an LLM lane needs the card. Live copy: C:\llm\unsloth\unsloth-serve.ps1.
# Repo: configs/host/rig-windows/unsloth/.
# --disable-tools: a Remote Unsloth connection or a browser session must never run code on the rig.
# The admin password comes from the ACL'd secrets\env.ps1 (vault unsloth_windows.password), and only
# on a fresh install: once auth.db holds a password, UNSLOTH_STUDIO_PASSWORD makes Studio refuse to start.
$env:UNSLOTH_STUDIO_HOME = 'C:\llm\unsloth\studio'
# A task starts in C:\WINDOWS\system32, which unsloth.exe refuses to run from.
Set-Location 'C:\llm\unsloth'
$env:UNSLOTH_STUDIO_PROXY_HOSTS = 'unsloth.tabaska.us'
if (-not (Test-Path 'C:\llm\unsloth\studio\auth\auth.db')) { . 'C:\llm\unsloth\secrets\env.ps1' }
$log = 'C:\llm\unsloth\logs\studio.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
if ((Test-Path $log) -and (Get-Item $log).Length -gt 50MB) { Move-Item -Force $log "$log.1" }
& 'C:\llm\unsloth\studio\bin\unsloth.exe' studio -H 0.0.0.0 -p 8210 --disable-tools *>> $log
