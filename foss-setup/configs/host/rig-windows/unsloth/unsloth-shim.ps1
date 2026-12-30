# rig-win-18: llama-swap's handle on Unsloth Studio (task \rig\rig-unsloth, no trigger).
# Same contract as invoke-shim.ps1: `load` = start Unsloth, then stay alive as the "process"
# llama-swap tracks (llama-swap itself health-checks /api/health); `unload <pid>` = let a job that is
# mid-generation finish (<= 180 s, read off the card's load), then end Unsloth entirely so the card
# AND its CUDA context come back. Traffic is NOT proxied through llama-swap: the web UI and the Mac
# Desktop's Remote Unsloth connection go straight to :8210 via the mini Caddy (unsloth.tabaska.us).
param(
    [Parameter(Mandatory)][ValidateSet('load', 'unload')][string]$Action,
    [int]$ShimPid
)
$ErrorActionPreference = 'Stop'

function UnslothProcs {
    Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like 'C:\llm\unsloth\*' }
}

if ($Action -eq 'load') {
    $up = $false
    try { Invoke-RestMethod 'http://127.0.0.1:8210/api/health' -TimeoutSec 3 | Out-Null; $up = $true } catch {}
    if (-not $up) { Start-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-unsloth' }
    while ($true) { Start-Sleep -Seconds 3600 }
}

# unload: Studio has no queue API we can read without a user session, so wait while an Unsloth
# process is on the card and the card is busy (an image/clip/voice mid-generation).
try {
    foreach ($i in 1..60) {
        $mine = @(UnslothProcs | ForEach-Object { $_.ProcessId })
        $onCard = @(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>$null |
            ForEach-Object { [int]$_.Trim() } | Where-Object { $mine -contains $_ })
        $busy = [int](nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>$null | Select-Object -First 1)
        if ($onCard.Count -lt 1 -or $busy -lt 30) { break }
        Start-Sleep -Seconds 3
    }
} catch {
    Write-Warning "unsloth unload: busy check skipped: $_"
}
Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-unsloth' -ErrorAction SilentlyContinue
# Windows does not end children with their parent: Studio spawns llama-server / sd / audio workers.
UnslothProcs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if ($ShimPid) { Stop-Process -Id $ShimPid -Force -ErrorAction SilentlyContinue }
