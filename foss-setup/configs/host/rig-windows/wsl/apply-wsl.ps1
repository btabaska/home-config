# rig-win-03: Windows-side setup for the rig's WSL services (elevated, idempotent).
# Copy wslconfig + this script to C:\llm\wsl\ first.
#   1. %USERPROFILE%\.wslconfig from the repo copy (takes effect after `wsl --shutdown`);
#   2. Hyper-V firewall: mirrored WSL is inbound-blocked by default — allow only the ports the
#      fleet calls on the rig's WSL side (LiteLLM 4000, otaku 9600) from LAN + tailnet. llama-swap
#      9292 runs natively on Windows since 2026-12-08 (rule rig-llama-swap-in, ../llama/);
#   3. scheduled task "rig-wsl": at boot, as this user (S4U), start Ubuntu and keep one
#      process attached so systemd (docker, the NAS mounts, the compose stacks) comes up with
#      nobody logged on. instanceIdleTimeout=-1 alone does not start the distro.
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$wslVm = '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}'   # WSL's Hyper-V VMCreatorId
$allowed = @('192.168.10.0/24', '100.64.0.0/10')

Copy-Item C:\llm\wsl\wslconfig (Join-Path $env:USERPROFILE '.wslconfig') -Force

Get-NetFirewallHyperVRule -Name 'rig-wsl-ai-in' -ErrorAction SilentlyContinue | Remove-NetFirewallHyperVRule
New-NetFirewallHyperVRule -Name 'rig-wsl-ai-in' -DisplayName 'rig: WSL LiteLLM 4000 + otaku 9600' `
    -Direction Inbound -VMCreatorId $wslVm -Protocol TCP -LocalPorts 4000, 9600 `
    -RemoteAddresses $allowed -Action Allow | Out-Null

$action = New-ScheduledTaskAction -Execute 'C:\Windows\System32\wsl.exe' `
    -Argument '-d Ubuntu -u root -- /bin/sh -c "exec sleep infinity"'
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT30S'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'rig-wsl' -TaskPath '\rig\' -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "rig-wsl task + Hyper-V rule in place; run 'wsl --shutdown' then start the task"
