# Command of the Vibepollo `GTA VI` app: starts GTA VI through LarpCity (D:\games\LarpCity\Larp) on the
# stream's virtual display and waits for it to end, so the stream ends when the game does.
#
#   gta6.ps1                   the app's command (runs as the console user)
#   gta6.ps1 -CloseLeftover    the app's prep command (elevated): closes a larp.exe left over from a
#                              desk session, which would fight the new one over the shader cache and
#                              saves (unelevated, Stop-Process could not end it), then deletes a stale
#                              cache\safe-mode.marker. A forced close (Exit game on the Deck ends the
#                              game through terminate-on-pause) leaves that marker behind, and the next
#                              start waits on a "LARP crash recovery" dialog no controller can answer
#                              (2026-12-27). Deleting it is that dialog's own default, "start normally".
#
# Why not series-x.cmd: it ends in `pause`, which would hold the stream open on a console window after
# the game exits. This calls the same bin\launch.ps1 (Series X profile, options.ini, user.env/user.ps1)
# directly. The Deck starts it with deck/stream-app.sh from a library shortcut; Steam's Exit game kills
# Moonlight, and the app's terminate-on-pause closes the game here (see the runbook).
#
# The game renders at the size in its own settings.ini (the first run saved the Deck's 1280x800), so
# each stream passes the client's size in RIG_STREAM_RESOLUTION. launch.ps1 clears every LARP_
# variable it inherits, so larp-user.ps1 (installed as the Larp folder's user.ps1) turns it into
# LARP_RESOLUTION and borderless fullscreen; a desk start has no RIG_STREAM_RESOLUTION and is untouched.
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
    $marker = "$larp\cache\safe-mode.marker"
    if ((Test-Path $marker) -and -not (Get-Process larp -ErrorAction SilentlyContinue)) {
        Remove-Item $marker -Force -ErrorAction SilentlyContinue
        Log 'stale safe-mode marker deleted (last session was closed forcefully)'
    }
    exit 0 # never abort the launch
}

$w = $env:SUNSHINE_CLIENT_WIDTH; $h = $env:SUNSHINE_CLIENT_HEIGHT
if (-not ($w -and $h)) {
    Add-Type -AssemblyName System.Windows.Forms
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $w = $b.Width; $h = $b.Height
}
$env:RIG_STREAM_RESOLUTION = "${w}x${h}"
Log "starting GTA VI (Series X) at $env:RIG_STREAM_RESOLUTION"
& "$larp\bin\launch.ps1"
$code = $LASTEXITCODE
Log "GTA VI ended, exit $code"
exit $code
