# rig-win-02: one-time setup for the Strata lane in the rig's Windows mode (elevated).
# Copy strata-serve.ps1 to C:\llm\strata\ first. Idempotent.
#   1. "Lock pages in memory" (SeLockMemoryPrivilege) for this account — Strata's large
#      pages; takes effect at the next logon/boot;
#   2. Defender exclusion for C:\llm (84 GB of model shards + a 29 GB memory-mapped table:
#      real-time scanning on open stalls the expert load; nothing executable lives there);
#   3. scheduled task "rig-strata": at boot (+60 s for the NIC/driver), as this user without
#      a stored password (S4U), highest privileges (keeps SeLockMemoryPrivilege), Normal
#      priority (4; the default 7 = Below normal throttles the expert load ~25x), no time limit.
$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name   # USERDOMAIN is unset under sshd
$sid = ([Security.Principal.WindowsIdentity]::GetCurrent()).User.Value

# 1. User right, via secedit (no ntrights on Windows 11).
$tmp = Join-Path $env:TEMP 'rig-ur'
New-Item -ItemType Directory -Force $tmp | Out-Null
secedit /export /cfg "$tmp\ur.inf" /areas USER_RIGHTS | Out-Null
$inf = Get-Content "$tmp\ur.inf"
$line = $inf | Where-Object { $_ -match '^SeLockMemoryPrivilege\s*=' }
# secedit exports a local account by NAME, not *SID — accept either.
$held = ($line -split '=', 2)[-1] -split ',' | ForEach-Object { $_.Trim() }
if ($line -and ($held -contains "*$sid" -or $held -contains $env:USERNAME -or $held -contains $user)) {
    Write-Host 'SeLockMemoryPrivilege: already granted'
} else {
    $new = if ($line) { "$line,*$sid" } else { "SeLockMemoryPrivilege = *$sid" }
    @('[Unicode]', 'Unicode=yes', '[Version]', 'signature="$CHICAGO$"', 'Revision=1',
      '[Privilege Rights]', $new) | Set-Content "$tmp\lock.inf" -Encoding Unicode
    secedit /configure /db "$tmp\lock.sdb" /cfg "$tmp\lock.inf" /areas USER_RIGHTS | Out-Null
    Write-Host 'SeLockMemoryPrivilege: granted (effective next logon/boot)'
}

# 2. Defender.
if ((Get-MpPreference).ExclusionPath -notcontains 'C:\llm') { Add-MpPreference -ExclusionPath 'C:\llm' }

# 3. Task.
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\llm\strata\strata-serve.ps1'
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT60S'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'rig-strata' -TaskPath '\rig\' -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "task \rig\rig-strata registered for $user"
