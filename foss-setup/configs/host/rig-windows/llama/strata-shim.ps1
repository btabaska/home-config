# rig-win-07: llama-swap's handle on native Strata (C:\llm\strata, task \rig\rig-strata, lazy).
# Same contract as the CachyOS shim: `load` = POST /load, then stay alive as the "process"
# llama-swap tracks; `unload <pid>` = POST /unload?wait=300, then end that process.
# Strata always requires its key; it is read from the ACL'd key file, never from the config.
param(
    [Parameter(Mandatory)][ValidateSet('load', 'unload')][string]$Action,
    [int]$ShimPid
)
$ErrorActionPreference = 'Stop'
$key = (Get-Content -Raw 'C:\llm\strata\secrets\strata.key').Trim()
$auth = @{ Authorization = "Bearer $key" }

if ($Action -eq 'load') {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8090/load' -Headers $auth `
        -ContentType 'application/json' -Body '{}' -TimeoutSec 900 | Out-Null
    while ($true) { Start-Sleep -Seconds 3600 }
}

try {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8090/unload?wait=300' -Headers $auth `
        -ContentType 'application/json' -Body '{}' -TimeoutSec 330 | Out-Null
} catch {
    Write-Warning "strata unload: $_"
}
if ($ShimPid) { Stop-Process -Id $ShimPid -Force -ErrorAction SilentlyContinue }
