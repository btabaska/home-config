# rig-win-11: llama-swap's handle on InvokeAI (task \rig\rig-invokeai, no trigger).
# Same contract as strata-shim.ps1: `load` = start InvokeAI, then stay alive as the "process"
# llama-swap tracks (llama-swap itself health-checks /api/v1/app/version); `unload <pid>` = let an
# image that is mid-generation finish (<= 180 s), then end InvokeAI entirely so the card AND its
# CUDA context come back. The UI is NOT proxied through llama-swap: an open websocket there pins the
# lane and blocks every other lane in group big (measured, docs/invokeai-plan.md).
param(
    [Parameter(Mandatory)][ValidateSet('load', 'unload')][string]$Action,
    [int]$ShimPid
)
$ErrorActionPreference = 'Stop'
$api = 'http://127.0.0.1:9090/api'

function InvokeProcs {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'invokeai-web.exe'" |
        Where-Object { $_.ExecutablePath -like 'C:\llm\invokeai\*' }
}

if ($Action -eq 'load') {
    $up = $false
    try { Invoke-RestMethod "$api/v1/app/version" -TimeoutSec 10 | Out-Null; $up = $true } catch {}
    if (-not $up) {
        # An InvokeAI left running but not answering still holds :9090, so a fresh start dies on bind
        # (2027-01-01 10:24 "[Errno 10048]" -> daily e2e "wake returned 0"). End it before starting.
        Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-invokeai' -ErrorAction SilentlyContinue
        InvokeProcs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Start-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-invokeai'
    }
    while ($true) { Start-Sleep -Seconds 3600 }
}

# unload: wait for an in-progress queue item (needs a signed-in user; creds file is ACL'd).
try {
    $c = Get-Content -Raw 'C:\llm\invokeai\secrets\admin.json' | ConvertFrom-Json
    $tok = (Invoke-RestMethod -Method Post "$api/v1/auth/login" -ContentType 'application/json' -TimeoutSec 10 `
        -Body (@{ email = $c.email; password = $c.password } | ConvertTo-Json)).token
    $h = @{ Authorization = "Bearer $tok" }
    foreach ($i in 1..60) {
        $q = (Invoke-RestMethod "$api/v1/queue/default/status" -Headers $h -TimeoutSec 5).queue
        if ($q.in_progress -lt 1) { break }
        Start-Sleep -Seconds 3
    }
} catch {
    Write-Warning "invoke unload: queue check skipped: $_"
}
Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-invokeai' -ErrorAction SilentlyContinue
# Windows does not end children with their parent: make sure nothing of InvokeAI holds the card.
InvokeProcs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if ($ShimPid) { Stop-Process -Id $ShimPid -Force -ErrorAction SilentlyContinue }
