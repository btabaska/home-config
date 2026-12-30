# rig-win-18: one-time setup for the Unsloth Studio lane (elevated, idempotent). Install Studio first
# (install.ps1 from the pinned release tag, UNSLOTH_STUDIO_HOME=C:\llm\unsloth\studio,
# UNSLOTH_SKIP_AUTOSTART=1); copy unsloth-serve.ps1 to C:\llm\unsloth\ and unsloth-shim.ps1 to
# C:\llm\llama\; write C:\llm\unsloth\secrets\env.ps1 (vault unsloth_windows.password).
#   1. Windows firewall: :8210 from the mini (Caddy) only.
#   2. ACL the secrets folder to this user + SYSTEM + Administrators.
#   3. scheduled task "rig-unsloth": NO trigger (the llama-swap lane starts/stops it), as this user
#      (S4U), highest privileges, Normal priority (4), no time limit, one instance.
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name   # USERDOMAIN is unset under sshd

Get-NetFirewallRule -Name 'rig-unsloth-in' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -Name 'rig-unsloth-in' -DisplayName 'rig: Unsloth Studio 8210 (mini Caddy)' -Direction Inbound `
    -Protocol TCP -LocalPort 8210 -RemoteAddress '192.168.10.2' -Profile Any -Action Allow | Out-Null

$sec = 'C:\llm\unsloth\secrets'
New-Item -ItemType Directory -Force $sec | Out-Null
icacls $sec /inheritance:r /grant:r "${user}:(OI)(CI)F" 'SYSTEM:(OI)(CI)F' 'Administrators:(OI)(CI)F' | Out-Null

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\llm\unsloth\unsloth-serve.ps1'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'rig-unsloth' -TaskPath '\rig\' -Action $action `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "task \rig\rig-unsloth + firewall rule rig-unsloth-in registered for $user"
