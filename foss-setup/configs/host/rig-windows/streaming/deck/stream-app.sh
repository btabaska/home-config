#!/bin/bash
# Steam Deck: stream one Vibepollo app from the rig (Windows mode) straight from a library shortcut,
# for games that are not in the rig's Steam library (MoonDeck only launches Steam games here: its
# GameStream-app sync needs Moonlight 6.2, and flathub ships 6.1).
#
#   stream-app.sh "GTA VI"
#
# Same profiles as MoonDeck's: docked (any external display on DP-1, the dock's HDMI included) =
# 3840x2160 @ 60, 80 Mbps; handheld = 1280x800 @ 60, 80 Mbps. HEVC, fullscreen. Docked is not
# MoonDeck's 150 Mbps (2026-12-27): the dock's Wi-Fi (-74 dBm) lost 7.8% of frames at 150 (0.06% at 50,
# a UDP probe clean at 80) and its Ethernet links at 100 Mbps, so 80 leaves headroom on either.
# --no-multi-controller: every pad on the Deck (its own controls, a Steam Controller when docked)
# drives player 1, so a single-player game answers whichever one you pick up.
# --quit-after: quitting from Moonlight's menu closes the game on the host. Steam's Exit game kills
# Moonlight instead; the host app's terminate-on-pause closes the game then.
# Moonlight does not exit when a stream ends (it stays on its own window or a "connection closed"
# dialog), so Steam would keep the shortcut "running" and the next Play hangs on Launching
# (2026-12-27). The script closes Moonlight once its log shows the stream torn down.
# Wi-Fi: NetworkManager gives wpa_supplicant bgscan simple:30:-65:300, a full 2.4/5/6 GHz scan every
# 5 min (every 30 s under -65 dBm) that takes ~6 s off-channel: 70-185 ms ping spikes and a 4 s
# stall in the stream each time (2027-01-01). NetworkManager turns bgscan off for a profile locked
# to one BSSID, so a stream over wlan0 locks the profile to the access point it is on (--temporary:
# in memory only, a reboot drops it) and reconnects (~5 s before the stream starts), then unlocks and
# reconnects when it ends, so roaming works again off-stream. The lock needs the game session's
# polkit rights (Steam starts this script there; over ssh nmcli asks for a password).
# Live copy: /home/deck/.local/bin/stream-app.sh. Repo: configs/host/rig-windows/streaming/deck/.
set -u
app=${1:?usage: stream-app.sh "<Vibepollo app name>"}
host=DESKTOP-9TRFOI4
log=$HOME/.local/state/stream-app.log
mkdir -p "${log%/*}"

if grep -qx connected /sys/class/drm/card*-DP-*/status 2>/dev/null; then
    profile=docked mode=(--resolution 3840x2160 --fps 60 --bitrate 80000)
else
    profile=handheld mode=(--resolution 1280x800 --fps 60 --bitrate 80000)
fi
echo "$(date -Is) $app on $host, $profile" >"$log" # one run's log only

pinned=
if [ "$(ip route get 192.168.10.12 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p')" = wlan0 ]; then
    con=$(nmcli -g GENERAL.CONNECTION device show wlan0 2>/dev/null)
    bssid=$(iw dev wlan0 link | awk '/^Connected to/ {print toupper($3)}')
    if [ -n "$con" ] && [ -n "$bssid" ] &&
        nmcli connection modify --temporary "$con" 802-11-wireless.bssid "$bssid" >>"$log" 2>&1 &&
        nmcli --wait 30 connection up "$con" >>"$log" 2>&1; then
        pinned=$con
        echo "$(date -Is) wifi: $con locked to $bssid, no background scans during the stream" >>"$log"
    else
        echo "$(date -Is) wifi: lock failed, streaming with background scans" >>"$log"
        [ -n "$con" ] && nmcli connection modify --temporary "$con" 802-11-wireless.bssid "" >/dev/null 2>&1
    fi
fi
unpin() {
    [ -n "$pinned" ] || return 0
    nmcli connection modify --temporary "$pinned" 802-11-wireless.bssid "" >/dev/null 2>&1
    setsid -f nmcli --wait 30 connection up "$pinned" >/dev/null 2>&1 # outlives Steam's kill
    echo "$(date -Is) wifi: unlocked" >>"$log"
}

flatpak run com.moonlight_stream.Moonlight stream "$host" "$app" "${mode[@]}" \
    --video-codec HEVC --display-mode fullscreen --no-multi-controller --quit-after >>"$log" 2>&1 &
moonlight=$!
trap 'flatpak kill com.moonlight_stream.Moonlight 2>/dev/null; unpin' EXIT
trap 'exit 143' TERM INT HUP # Steam's Exit game: still close Moonlight

while kill -0 "$moonlight" 2>/dev/null; do
    if grep -q 'Cleaning up platform' "$log"; then
        echo "$(date -Is) stream ended: closing Moonlight" >>"$log"
        sleep 2
        break
    fi
    sleep 1
done
