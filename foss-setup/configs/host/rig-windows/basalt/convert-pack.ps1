# rig-win-16: run one Basalt convert.py job detached (a scheduled task, so it outlives ssh).
#   convert-pack.ps1 -Name glimmer-q4k -ArgLine "--gguf ... --out ..."
# Converter = the v0.10.0-ampere.1 source checkout C:\llm\basalt\src (the release zip has no
# tools\convert), run with the release's own .venv. Log: C:\llm\basalt\logs\convert-<Name>.log
param([Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][string]$ArgLine)
$py = "C:\llm\basalt\rel\basalt-v0.10.0-ampere.1-windows-x64\.venv\Scripts\python.exe"
$log = "C:\llm\basalt\logs\convert-$Name.log"
Set-Location C:\llm\basalt\src
"$(Get-Date -Format s) start $ArgLine" | Add-Content $log
$argv = @("tools\convert\convert.py") + ($ArgLine -split ' ' | Where-Object { $_ })
& $py @argv *>> $log
"$(Get-Date -Format s) exit $LASTEXITCODE" | Add-Content $log
