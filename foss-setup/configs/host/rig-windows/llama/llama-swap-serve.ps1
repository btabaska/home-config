# rig-win-07: native llama-swap on :9292 (all interfaces; firewall rule rig-llama-swap-in limits it
# to LAN + tailnet). Started by task \rig\rig-llama-swap. Watches its config, so editing
# C:\llm\llama\llama-swap.yaml reloads without a restart.
# Windows does not end children with their parent: a llama-swap killed by a task restart leaves its
# llama-server.exe holding the card (and a Strata shim holding Strata loaded). Clear those first.
Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" |
    Where-Object { $_.ExecutablePath -like 'C:\llm\llama\*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" |
    Where-Object { $_.CommandLine -like '*strata-shim.ps1 load*' -or $_.CommandLine -like '*invoke-shim.ps1 load*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# ...and InvokeAI (rig-win-11), which runs from its own task \rig\rig-invokeai.
Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-invokeai' -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'invokeai-web.exe'" |
    Where-Object { $_.ExecutablePath -like 'C:\llm\invokeai\*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# ...and the whisperx lane's WSL container, which outlives its wsl.exe parent.
wsl.exe -d Ubuntu -u root -- /opt/whisperx/lane.sh stop

$log = 'C:\llm\llama\logs\llama-swap.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
if ((Test-Path $log) -and (Get-Item $log).Length -gt 50MB) { Move-Item -Force $log "$log.1" }
& 'C:\llm\llama\llama-swap\280\llama-swap.exe' -config 'C:\llm\llama\llama-swap.yaml' `
    -watch-config -listen ':9292' *>> $log
