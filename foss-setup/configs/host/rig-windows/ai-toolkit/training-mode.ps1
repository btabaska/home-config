# rig-win-12: training mode - hands the RTX 3090 Ti to an ai-toolkit LoRA training job for its whole
# run, then gives it back to the AI lanes. Called by the venv's sitecustomize gate (enter before
# run.py starts, leave at its exit) and every 2 min by task \rig\rig-training-reconcile.
#
#   enter <pid>:  unload every llama-swap lane (InvokeAI's shim lets an in-progress image finish),
#                 stop llama-swap so nothing reloads mid-run (LiteLLM text calls fail until training
#                 ends - operator choice, same as gaming mode), pause the retro-cable worker, wait
#                 until VRAM is actually free. Non-zero exit = could not free the card (job aborts,
#                 lanes restored).
#   leave <pid>:  unless another training job is still running: unpause the worker, start llama-swap
#                 again - but NOT while a game stream holds gaming mode (gaming-mode leave does it).
#   reconcile:    training mode on but no ai-toolkit run.py alive (crash, kill, reboot) -> leave.
#
# Live copy: C:\llm\ai-toolkit-rig\training-mode.ps1. Repo: configs/host/rig-windows/ai-toolkit/.
param([Parameter(Mandatory)][ValidateSet('enter', 'leave', 'reconcile')][string]$Mode, [int]$JobPid)

$ErrorActionPreference = 'Continue'
$rig = 'C:\llm\ai-toolkit-rig'
$log = "$rig\logs\training-mode.log"
$state = "$rig\state\training.json"
$gaming = 'C:\rig\streaming\state\gaming.json'
$worker = 'retro-cable-rig-worker-1'
New-Item -ItemType Directory -Force (Split-Path $log), (Split-Path $state) | Out-Null
if ((Test-Path $log) -and (Get-Item $log).Length -gt 5MB) { Move-Item -Force $log "$log.1" }
function Log([string]$m) { Add-Content $log ('{0:s} {1,-9} {2}' -f (Get-Date), $Mode, $m); Write-Output $m }
function Wsl([string]$cmd) {
    $out = & wsl.exe -d Ubuntu -u root -- sh -c $cmd 2>&1
    Log "wsl '$cmd' -> exit $LASTEXITCODE $(($out | Out-String).Trim())"
}
function VramUsedMiB { [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1) }

# ai-toolkit job processes: the venv trampoline + the real interpreter both carry "ai-toolkit\run.py".
function TrainingProcs([int[]]$Exclude) {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" |
        Where-Object { $_.CommandLine -like '*ai-toolkit\run.py*' -and $Exclude -notcontains $_.ProcessId }
}

function LanesOff {
    try {
        $running = (Invoke-RestMethod http://127.0.0.1:9292/running -TimeoutSec 5).running.model -join ','
        Invoke-RestMethod http://127.0.0.1:9292/unload -TimeoutSec 300 | Out-Null
        Log "llama-swap: unloaded [$running]"
    } catch { Log "llama-swap unload: $($_.Exception.Message)" }
    Stop-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-llama-swap' -ErrorAction SilentlyContinue
    # Windows does not end children with their parent: clear anything that could still hold the card.
    Get-Process llama-swap -ErrorAction SilentlyContinue | Stop-Process -Force
    Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" |
        Where-Object { $_.ExecutablePath -like 'C:\llm\llama\*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" |
        Where-Object { $_.CommandLine -like '*strata-shim.ps1 load*' -or $_.CommandLine -like '*invoke-shim.ps1 load*' -or $_.CommandLine -like '*unsloth-shim.ps1 load*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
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
}

function Restore([string]$why) {
    Remove-Item $state -ErrorAction SilentlyContinue
    Wsl "docker unpause $worker"
    if (Test-Path $gaming) { Log "gaming mode active: leaving llama-swap to gaming-mode leave ($why)"; return }
    Start-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-llama-swap' -ErrorAction SilentlyContinue
    $up = $false
    foreach ($i in 1..30) {
        try { Invoke-RestMethod http://127.0.0.1:9292/running -TimeoutSec 2 | Out-Null; $up = $true; break } catch { Start-Sleep 1 }
    }
    Log "llama-swap: started (answering=$up) - $why"
}

if ($Mode -eq 'enter') {
    @{ since = (Get-Date).ToString('s'); pid = $JobPid } | ConvertTo-Json | Set-Content $state
    Log "training job pid $JobPid starting - taking the GPU"
    LanesOff
    Wsl "docker pause $worker"
    foreach ($i in 1..150) {
        $used = VramUsedMiB
        if ($used -lt 2500) { Log "GPU free: $used MiB used"; exit 0 }
        Start-Sleep 2
    }
    Log "GPU still holds $(VramUsedMiB) MiB after 300 s - aborting the job, restoring lanes"
    Restore 'enter failed'
    exit 1
}

if ($Mode -eq 'leave') {
    $self = @($JobPid)
    $p = Get-CimInstance Win32_Process -Filter "ProcessId = $JobPid" -ErrorAction SilentlyContinue
    if ($p) { $self += [int]$p.ParentProcessId }   # the venv trampoline that launched it
    if (TrainingProcs $self) { Log "another training job is still running - staying in training mode"; exit 0 }
    if (-not (Test-Path $state)) { exit 0 }
    Restore "job pid $JobPid finished"
    exit 0
}

# reconcile (watchdog)
if ((Test-Path $state) -and -not (TrainingProcs @())) {
    Log 'training mode on but no ai-toolkit run.py alive (crash/kill/reboot) - restoring'
    Restore 'watchdog'
}
exit 0
