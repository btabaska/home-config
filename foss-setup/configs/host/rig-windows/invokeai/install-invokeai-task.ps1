# rig-win-11: one-time setup for the InvokeAI lane (elevated, idempotent). Run install-invokeai.ps1
# first; copy invokeai-serve.ps1 to C:\llm\invokeai\ and invoke-shim.ps1 to C:\llm\llama\.
#   1. Windows firewall: :9090 from the mini (Caddy) only. Create the InvokeAI admin account BEFORE
#      running this — the first visitor of a fresh install becomes the administrator.
#   2. scheduled task "rig-invokeai": NO trigger (the llama-swap lane starts/stops it), as this user
#      (S4U), highest privileges, Normal priority (4), no time limit, one instance.
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name   # USERDOMAIN is unset under sshd

Get-NetFirewallRule -Name 'rig-invokeai-in' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -Name 'rig-invokeai-in' -DisplayName 'rig: InvokeAI 9090 (mini Caddy)' -Direction Inbound `
    -Protocol TCP -LocalPort 9090 -RemoteAddress '192.168.10.2' -Profile Any -Action Allow | Out-Null

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\llm\invokeai\invokeai-serve.ps1'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'rig-invokeai' -TaskPath '\rig\' -Action $action `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "task \rig\rig-invokeai + firewall rule rig-invokeai-in registered for $user"
