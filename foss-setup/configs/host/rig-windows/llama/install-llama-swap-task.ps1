# rig-win-07: one-time setup for native llama-swap (elevated, idempotent). Copy this dir's
# files to C:\llm\llama\ first (llama-swap.yaml, llama-swap-serve.ps1, strata-shim.ps1).
#   1. Windows firewall: :9292 from LAN + tailnet only (the WSL Hyper-V rule now covers 4000 only);
#   2. scheduled task "rig-llama-swap": at boot (+45 s), as this user (S4U), highest privileges,
#      Normal priority (4) — llama-server.exe and the Strata shim inherit it; restart on failure.
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name   # USERDOMAIN is unset under sshd

Get-NetFirewallRule -Name 'rig-llama-swap-in' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -Name 'rig-llama-swap-in' -DisplayName 'rig: llama-swap 9292' -Direction Inbound `
    -Protocol TCP -LocalPort 9292 -RemoteAddress '192.168.10.0/24', '100.64.0.0/10' `
    -Profile Any -Action Allow | Out-Null

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\llm\llama\llama-swap-serve.ps1'
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT45S'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'rig-llama-swap' -TaskPath '\rig\' -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "task \rig\rig-llama-swap + firewall rule rig-llama-swap-in registered for $user"
