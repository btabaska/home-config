# LarpCity's user.ps1 (D:\games\LarpCity\Larp\user.ps1): bin\launch.ps1 dot-sources it at every start,
# after its own settings, so what it sets wins. Installed by the rig's game streaming
# (configs/host/rig-windows/streaming/larp-user.ps1, see gta6.ps1). Your own lines go below the stream block.
#
# A Deck stream (gta6.ps1) sets RIG_STREAM_RESOLUTION to the client's size: render at that size,
# borderless fullscreen on the stream's virtual display. A desk start does not set it and keeps the
# settings.ini / F10 values. LARP_RESOLUTION takes only the sizes listed in data\*\settings.ini.
if ($env:RIG_STREAM_RESOLUTION) {
    if ($env:RIG_STREAM_RESOLUTION -in '3840x2160', '5120x1440', '3440x1440', '3840x1200', '2880x1800', '2560x1600',
        '1920x1200', '1280x800', '2560x1440', '1920x1080', '1664x936', '1280x720') {
        $env:LARP_RESOLUTION = $env:RIG_STREAM_RESOLUTION
    }
    $env:LARP_DISPLAY_MODE = 'borderless'
    Write-Host "stream: LARP_RESOLUTION=$env:LARP_RESOLUTION LARP_DISPLAY_MODE=$env:LARP_DISPLAY_MODE"
}
