# Command of the Vibepollo `GTA VI` app: starts GTA VI through LarpCity (D:\games\LarpCity\Larp) on the
# stream's virtual display and waits for it to end, so the stream ends when the game does.
#
#   gta6.ps1                   the app's command (runs as the console user)
#   gta6.ps1 -CloseLeftover    the app's prep command (elevated): closes a larp.exe left over from a
#                              desk session, which would fight the new one over the shader cache and
#                              saves. Unelevated, Stop-Process could not end it (2026-12-27).
#
# Why not series-x.cmd: it ends in `pause`, which would hold the stream open on a console window after
# the game exits. This calls the same bin\launch.ps1 (Series X profile, options.ini, user.env/user.ps1)
# directly. The Deck starts it with deck/stream-app.sh from a library shortcut; Steam's Exit game kills
# Moonlight, and the app's terminate-on-pause closes the game here (see the runbook).
# Live copy: C:\rig\streaming\gta6.ps1. Repo: configs/host/rig-windows/streaming/.
param([switch]$CloseLeftover)
$ErrorActionPreference = 'Continue'
$log = 'C:\rig\streaming\logs\gaming-mode.log'
$larp = 'D:\games\LarpCity\Larp'
function Log([string]$m) { Add-Content $log ('{0:s} {1,-5} {2}' -f (Get-Date), 'gta6', $m) }

if ($CloseLeftover) {
    $old = @(Get-Process larp -ErrorAction SilentlyContinue)
    if ($old) {
        Log "closing leftover larp.exe $($old.Id -join ',')"
        $old | ForEach-Object { $null = $_.CloseMainWindow() }
        $old | Wait-Process -Timeout 20 -ErrorAction SilentlyContinue
        $old | Where-Object { -not $_.HasExited } | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep 2
        $left = @(Get-Process -Id $old.Id -ErrorAction SilentlyContinue)
        Log $(if ($left) { "leftover larp.exe still running: $($left.Id -join ',')" } else { 'leftover larp.exe gone' })
    }
    exit 0 # never abort the launch
}

Log 'starting GTA VI (Series X)'
& "$larp\bin\launch.ps1"
$code = $LASTEXITCODE
Log "GTA VI ended, exit $code"
exit $code
