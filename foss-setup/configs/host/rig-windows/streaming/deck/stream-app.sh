#!/bin/bash
# Steam Deck: stream one Vibepollo app from the rig (Windows mode) straight from a library shortcut,
# for games that are not in the rig's Steam library (MoonDeck only launches Steam games here: its
# GameStream-app sync needs Moonlight 6.2, and flathub ships 6.1).
#
#   stream-app.sh "GTA VI"
#
# Same profiles as MoonDeck's: docked (any external display on DP-1, the dock's HDMI included) =
# 3840x2160 @ 60, 150 Mbps; handheld = 1280x800 @ 60, 80 Mbps. HEVC, fullscreen.
# --no-multi-controller: every pad on the Deck (its own controls, a Steam Controller when docked)
# drives player 1, so a single-player game answers whichever one you pick up.
# --quit-after: quitting from Moonlight's menu closes the game on the host. Steam's Exit game kills
# Moonlight instead; the host app's terminate-on-pause closes the game then.
# Live copy: /home/deck/.local/bin/stream-app.sh. Repo: configs/host/rig-windows/streaming/deck/.
set -u
app=${1:?usage: stream-app.sh "<Vibepollo app name>"}
host=DESKTOP-9TRFOI4
log=$HOME/.local/state/stream-app.log
mkdir -p "${log%/*}"

if grep -qx connected /sys/class/drm/card*-DP-*/status 2>/dev/null; then
    profile=docked mode=(--resolution 3840x2160 --fps 60 --bitrate 150000)
else
    profile=handheld mode=(--resolution 1280x800 --fps 60 --bitrate 80000)
fi
echo "$(date -Is) $app on $host, $profile" >"$log" # one run's log only
exec flatpak run com.moonlight_stream.Moonlight stream "$host" "$app" "${mode[@]}" \
    --video-codec HEVC --display-mode fullscreen --no-multi-controller --quit-after >>"$log" 2>&1
