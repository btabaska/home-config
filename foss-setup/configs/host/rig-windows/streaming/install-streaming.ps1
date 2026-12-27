# rig-win-10: game streaming on the rig's Windows side, from scratch. Run elevated, as the
# console user (ssh rig-win gives an elevated token), from a folder holding this directory's files.
# Idempotent: re-running reinstalls the pinned versions and re-applies the config.
#   - Vibepollo 2.18.9 (Apollo/Sunshine fork, service ApolloService, web UI :47990)
#   - MoonDeck Buddy 1.11.0 (host half of the Deck's MoonDeck plugin, :59999, tray app)
#   - config: sunshine.conf + apps.json (Vibepollo), gaming-mode.ps1 + moondeck-cleanup.ps1 + gta6.ps1
#   - task \rig\rig-moondeck-buddy (at logon, interactive: Buddy must see the user's Steam)
#   - firewall rule 'MoonDeck Buddy (LAN)' (59999 from the LAN only)
# NOT done here (secrets / one-time): the Vibepollo web login (`sunshine.exe --creds admin <pw>`,
# vault apollo_windows.*), Moonlight pairing, and Buddy's clients.json (the Deck's MoonDeck
# clientId). Runbook: wiki/docs/runbooks/rig-windows-streaming.md.
$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$root = 'C:\rig\streaming'
$cfg = 'C:\Program Files\Apollo\config'
$buddyDir = "$root\MoonDeckBuddy"
$pkgs = @(
    @{ url = 'https://github.com/Nonary/Vibepollo/releases/download/2.18.9/VibepolloSetup-v2.18.9.exe'
       sha = 'cc840f867ed4b4462f10d12a5572e8a17748e75aefd495b5af54951a81278bed' },
    @{ url = 'https://github.com/MoonDeckTeam/moondeck-buddy/releases/download/v1.11.0/MoonDeckBuddy-1.11.0-win64.exe'
       sha = 'fe72769c71f7c8f31ad829cb7cfc24bc6ba899c287d6a625e4855fb2751903ce' }
)
New-Item -ItemType Directory -Force "$root\installers", "$root\backup", "$root\logs", "$root\state" | Out-Null
$ProgressPreference = 'SilentlyContinue'
foreach ($p in $pkgs) {
    $f = "$root\installers\" + (Split-Path $p.url -Leaf)
    if (-not (Test-Path $f) -or (Get-FileHash $f).Hash.ToLower() -ne $p.sha) { Invoke-WebRequest $p.url -OutFile $f }
    if ((Get-FileHash $f).Hash.ToLower() -ne $p.sha) { throw "sha256 mismatch: $f" }
}

if (Test-Path $cfg) { Copy-Item $cfg "$root\backup\apollo-config-$(Get-Date -Format yyyyMMdd-HHmmss)" -Recurse }
$i = "$root\installers"
$r = Start-Process "$i\VibepolloSetup-v2.18.9.exe" -ArgumentList '/quiet', '/norestart', '/log', "$i\vibepollo-install.log" -Wait -PassThru
if ($r.ExitCode -ne 0) { throw "Vibepollo installer exit $($r.ExitCode)" }

# Buddy's installer launches Buddy when it finishes; that copy would live in this (non-interactive)
# session and hold it open, so it is killed straight away. The logon task below starts the real one.
Get-Process MoonDeckBuddy -ErrorAction SilentlyContinue | Stop-Process -Force
$job = Start-Process "$i\MoonDeckBuddy-1.11.0-win64.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES',
    '/NORESTART', '/SP-', '/CURRENTUSER', "/DIR=$buddyDir", "/LOG=$i\moondeckbuddy-install.log"
$job.WaitForExit()
foreach ($n in 1..30) {
    $stray = Get-Process MoonDeckBuddy -ErrorAction SilentlyContinue | Where-Object SessionId -eq 0
    if ($stray) { $stray | Stop-Process -Force; break }
    Start-Sleep 1
}
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\MoonDeckBuddy.lnk" -ErrorAction SilentlyContinue

Copy-Item "$src\gaming-mode.ps1", "$src\moondeck-cleanup.ps1", "$src\gta6.ps1", "$src\larp-user.ps1", "$src\sunshine.conf", "$src\apps.json" $root -Force
Copy-Item "$src\moondeck-buddy-settings.json" "$buddyDir\bin\settings.json" -Force
Stop-Service ApolloService
Copy-Item "$root\sunshine.conf", "$root\apps.json" $cfg -Force
Start-Service ApolloService

Get-NetFirewallRule -DisplayName 'MoonDeck Buddy (LAN)' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'MoonDeck Buddy (LAN)' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 59999 `
    -RemoteAddress 192.168.10.0/24 -Program "$buddyDir\bin\MoonDeckBuddy.exe" -Profile Any | Out-Null

$u = "$env:COMPUTERNAME\$env:USERNAME"   # $env:USERDOMAIN is WORKGROUP here, which does not resolve
Register-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-moondeck-buddy' -Force `
    -Action (New-ScheduledTaskAction -Execute "$buddyDir\bin\MoonDeckBuddy.exe" -WorkingDirectory "$buddyDir\bin") `
    -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $u) `
    -Principal (New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Limited) `
    -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 1)) | Out-Null
Get-Process MoonDeckBuddy -ErrorAction SilentlyContinue | Stop-Process -Force
Start-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-moondeck-buddy'
'streaming installed: Vibepollo ' + (Get-Item "$env:ProgramFiles\Apollo\sunshine.exe").VersionInfo.ProductVersion +
    ', Buddy task ' + (Get-ScheduledTask -TaskPath '\rig\' -TaskName 'rig-moondeck-buddy').State
