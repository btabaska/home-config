#!/usr/bin/env bash
# rig-win-05: which OS the dual-boot rig (192.168.10.12) is running right now.
# Prints exactly one word: linux | windows | down.
#   linux   — sshd banner is OpenSSH without "for_Windows" (CachyOS);
#   windows — banner is "OpenSSH_for_Windows" (Windows 11 mode, configs/host/rig-windows/);
#   down    — no banner from :22 (powered off, hung, or booting).
# Unauthenticated: reads only the server's identification line, so it needs no key and works
# the same from the mini (the verification runner) or any LAN host.
# checks_runner.py uses it to skip the other mode's checks instead of paging them; a `down`
# rig still runs (and fails) every rig check, so a real outage keeps paging.
set -u
host="${RIG_MODE_HOST:-192.168.10.12}"
# The server sends its one identification line, then waits for ours: read just that line.
banner=$(timeout 8 bash -c "exec 3<>/dev/tcp/$host/22 && IFS= read -r -t 6 line <&3 && printf '%s' \"\$line\"" 2>/dev/null | tr -d '\r')
case "$banner" in
  SSH-2.0-OpenSSH_for_Windows*) echo windows ;;
  SSH-2.0-*) echo linux ;;
  *) echo down ;;
esac
