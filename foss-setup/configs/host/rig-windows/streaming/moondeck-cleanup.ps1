# rig-win-10: undo prep command of the Vibepollo `MoonDeckStream` app. When a MoonDeck stream ends,
# close the Steam game it launched and leave Big Picture, so neither lands on the desk monitor
# once Vibepollo switches it back on.
#
# Why the host does this and not MoonDeck: MoonDeck 1.13's "close app on host on exit" asks Buddy
# from the runner's cancellation path, and when Steam's Exit game terminates the runner that
# request is cancelled before it is sent ("Failed to close app on host", 2026-12-12). It also never
# runs when the Deck sleeps or drops off Wi-Fi mid-game.
#
# Steam keeps the running game in HKCU\Software\Valve\Steam\RunningAppID (0 = none). Buddy closes it
# gracefully (then by known PIDs); auth = the paired MoonDeck client id from clients.json.
# Never fails (a non-zero undo is only logged by Vibepollo, but keep it quiet anyway).
# Live copy: C:\rig\streaming\moondeck-cleanup.ps1. Repo: configs/host/rig-windows/streaming/.
$ErrorActionPreference = 'Continue'
$log = 'C:\rig\streaming\logs\gaming-mode.log'
$buddy = 'https://127.0.0.1:59999'
function Log([string]$m) { Add-Content $log ('{0:s} {1,-5} {2}' -f (Get-Date), 'mdeck', $m) }

function Buddy([string]$path, [string]$body) {
    $id = @(Get-Content 'C:\rig\streaming\MoonDeckBuddy\bin\clients.json' -Raw | ConvertFrom-Json)[0]
    $auth = 'Authorization: Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($id))
    $tmp = New-TemporaryFile
    Set-Content -Path $tmp -Value $body -NoNewline -Encoding ascii
    $out = & curl.exe -sk -m 20 -H $auth -H 'Content-Type: application/json' --data "@$tmp" "$buddy$path" 2>&1
    Remove-Item $tmp
    return "$out"
}

try {
    $appId = [int64](Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).RunningAppID
    if ($appId -gt 0) {
        Log "closing Steam app $appId -> $(Buddy '/closeSteamApp' ('{"app_id":"' + $appId + '"}'))"
        foreach ($i in 1..30) {
            if ([int64](Get-ItemProperty 'HKCU:\Software\Valve\Steam').RunningAppID -eq 0) { break }
            Start-Sleep 1
        }
        Log "RunningAppID now $((Get-ItemProperty 'HKCU:\Software\Valve\Steam').RunningAppID)"
    } else {
        Log 'no Steam game running'
    }
    Log "close Big Picture -> $(Buddy '/closeSteamBigPictureMode' '{}')"
} catch {
    Log "error: $($_.Exception.Message)"
}
exit 0
