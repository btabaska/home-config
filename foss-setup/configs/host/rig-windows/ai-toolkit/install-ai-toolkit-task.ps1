# rig-win-12: one-time setup for ai-toolkit (elevated, idempotent). Run install-ai-toolkit.ps1 first.
#   1. Windows firewall: :8675 from the mini (Caddy) only.
#   2. task "rig-ai-toolkit": at boot (+90 s), as this user (S4U), highest privileges (training-mode
#      stops \rig\ tasks), Normal priority, no time limit, restart on failure — UI + job worker.
#   3. task "rig-training-reconcile": every 2 min — leaves training mode if no training job is alive
#      (crash/kill/reboot), so the AI lanes can never stay off.
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name   # USERDOMAIN is unset under sshd

Get-NetFirewallRule -Name 'rig-ai-toolkit-in' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -Name 'rig-ai-toolkit-in' -DisplayName 'rig: ai-toolkit 8675 (mini Caddy)' -Direction Inbound `
    -Protocol TCP -LocalPort 8675 -RemoteAddress '192.168.10.2' -Profile Any -Action Allow | Out-Null

$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest

$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT90S'
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'rig-ai-toolkit' -TaskPath '\rig\' -Principal $principal -Settings $settings `
    -Action (New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\llm\ai-toolkit-rig\aitk-serve.ps1') `
    -Trigger $trigger -Force | Out-Null

$every = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 2)
$quick = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'rig-training-reconcile' -TaskPath '\rig\' -Principal $principal -Settings $quick `
    -Action (New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\llm\ai-toolkit-rig\training-mode.ps1 reconcile') `
    -Trigger $every -Force | Out-Null
Write-Host "tasks \rig\rig-ai-toolkit + \rig\rig-training-reconcile + firewall rule rig-ai-toolkit-in registered for $user"
