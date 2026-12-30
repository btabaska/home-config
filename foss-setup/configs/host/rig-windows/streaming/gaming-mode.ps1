# rig-win-10: Vibepollo global prep command. Hands the RTX 3090 Ti to a game stream and gives it
# back to the AI lanes afterwards. Vibepollo runs `enter` before any app starts and `leave` after
# it ends (sunshine.conf global_prep_cmd, elevated, so it can stop the \rig\ tasks and reach WSL).
#
#   enter: unload every llama-swap lane, stop llama-swap so nothing reloads mid-game (LiteLLM text
#          calls fail until the stream ends), pause the retro-cable worker (it would fall back to
#          x264 and eat CPU while the game holds the card).
#   leave: unpause the worker, start llama-swap again (lanes stay lazy until someone asks).
#
# Never fails: a non-zero exit would abort the game launch. Everything is logged instead.
# Live copy: C:\rig\streaming\gaming-mode.ps1. Repo: configs/host/rig-windows/streaming/.
param([Parameter(Mandatory)][ValidateSet('enter', 'leave')][string]$Mode)

$ErrorActionPreference = 'Continue'
$root = 'C:\rig\streaming'
$log = "$root\logs\gaming-mode.log"
$state = "$root\state\gaming.json"
$worker = 'retro-cable-rig-worker-1'
New-Item -ItemType Directory -Force (Split-Path $log), (Split-Path $state) | Out-Null
if ((Test-Path $log) -and (Get-Item $log).Length -gt 5MB) { Move-Item -Force $log "$log.1" }
function Log([string]$m) { Add-Content $log ('{0:s} {1,-5} {2}' -f (Get-Date), $Mode, $m) }

function Wsl([string]$cmd) {
    $out = & wsl.exe -d Ubuntu -u root -- sh -c $cmd 2>&1
    Log "wsl '$cmd' -> exit $LASTEXITCODE $(($out | Out-String).Trim())"
}

try {
    if ($Mode -eq 'enter') {
        Log "stream starting: app='$env:SUNSHINE_APP_NAME' client='$env:SUNSHINE_CLIENT_NAME' $($env:SUNSHINE_CLIENT_WIDTH)x$($env:SUNSHINE_CLIENT_HEIGHT)@$($env:SUNSHINE_CLIENT_FPS) hdr=$env:SUNSHINE_CLIENT_HDR"
        try {
            $running = (Invoke-RestMethod http://127.0.0.1:9292/running -TimeoutSec 5).running.model -join ','
            Invoke-RestMethod http://127.0.0.1:9292/unload -TimeoutSec 60 | Out-Null
            Log "llama-swap: unloaded [$running]"
        } catch { Log "llama-swap unload: $($_.Exception.Message)" }
        Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-llama-swap' -ErrorAction SilentlyContinue
        # Windows does not end children with their parent; clear anything still holding the card.
        Get-Process llama-swap -ErrorAction SilentlyContinue | Stop-Process -Force
        Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" |
            Where-Object { $_.ExecutablePath -like 'C:\llm\llama\*' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" |
            Where-Object { $_.CommandLine -like '*strata-shim.ps1 load*' -or $_.CommandLine -like '*invoke-shim.ps1 load*' -or $_.CommandLine -like '*unsloth-shim.ps1 load*' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        # InvokeAI (rig-win-11) runs from its own task, so stopping llama-swap does not end it.
        Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-invokeai' -ErrorAction SilentlyContinue
        Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'invokeai-web.exe'" |
            Where-Object { $_.ExecutablePath -like 'C:\llm\invokeai\*' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        # Unsloth Studio (rig-win-18) also runs from its own task and spawns llama-server/sd/audio workers.
        Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-unsloth' -ErrorAction SilentlyContinue
        Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like 'C:\llm\unsloth\*' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Wsl '/opt/whisperx/lane.sh stop'
        Log 'llama-swap: stopped'
        Wsl "docker pause $worker"
        @{ since = (Get-Date).ToString('s'); app = "$env:SUNSHINE_APP_NAME"; client = "$env:SUNSHINE_CLIENT_NAME" } |
            ConvertTo-Json | Set-Content $state
    } else {
        # rig-win-12: an ai-toolkit training run owns the card — its training-mode leave restarts
        # llama-swap and unpauses the worker when it ends.
        if (Test-Path 'C:\llm\ai-toolkit-rig\state\training.json') {
            Log 'training mode active: leaving llama-swap + worker to training-mode leave'
        } else {
            Wsl "docker unpause $worker"
            Start-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-llama-swap' -ErrorAction SilentlyContinue
            $up = $false
            foreach ($i in 1..30) {
                try { Invoke-RestMethod http://127.0.0.1:9292/running -TimeoutSec 2 | Out-Null; $up = $true; break } catch { Start-Sleep 1 }
            }
            Log "llama-swap: started (answering=$up)"
        }
        Remove-Item $state -ErrorAction SilentlyContinue
        Log 'stream ended'
    }
} catch {
    Log "error: $($_.Exception.Message)"
}
exit 0
