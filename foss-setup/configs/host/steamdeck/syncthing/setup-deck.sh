#!/usr/bin/env bash
# Install Syncthing on the Steam Deck as a LAN-only, receive-only peer of the NAS hub, carrying the
# "FFXI Deck" folder (id ffxi-deck) to ~/FFXI-Deck. Run ON the Deck as the deck user:
#   ssh deck 'bash -s' < setup-deck.sh
# then run pair-hub.py on the Mac so the hub accepts the Deck and shares the folder to it.
#
# Everything lives in the home directory, which SteamOS updates leave alone: the pinned binary in
# ~/.local/bin, upstream's systemd user unit in ~/.config/systemd/user, config and keys in
# ~/.local/state/syncthing. No sudo. The deck user already lingers, so it runs in Game Mode too.
# Safe to re-run. To move to a new Syncthing version, change VERSION and SHA256 (take it from the
# release's signed sha256sum.txt.asc) and re-run.
set -euo pipefail

VERSION=v2.1.2
SHA256=0cea24660ac7d8df19f01da979827b5c9463a8a60042e296829293cf80213ee4
HUB_ID=RF3KA6P-OUHSWKD-OR52CRW-PBD6SZB-U2XVR3D-N4XBIOG-JNNLIP3-QGD3KA5
HUB_ADDR=tcp://192.168.10.4:22000
FOLDER_ID=ffxi-deck
FOLDER_LABEL="FFXI Deck"
FOLDER_PATH="$HOME/FFXI-Deck"
# Same as ../ffxi/stignore plus KDE's .directory files. Ignore patterns never sync, so each peer
# sets its own; on a receive-only copy they keep junk from showing up as "locally changed".
IGNORES='["(?d).DS_Store", "(?d)._*", "(?d)__pycache__", "(?d).directory"]'
# LAN-only like the rest of the mesh: no relays, discovery servers, UPnP, crash or usage reports,
# and no self-upgrade (the version is pinned above).
OPTIONS='{"relaysEnabled": false, "globalAnnounceEnabled": false, "localAnnounceEnabled": true,
          "natEnabled": false, "crashReportingEnabled": false, "urAccepted": -1, "autoUpgradeIntervalH": 0}'

bin="$HOME/.local/bin/syncthing"
unit="$HOME/.config/systemd/user/syncthing.service"
cfg="${XDG_STATE_HOME:-$HOME/.local/state}/syncthing/config.xml"

log() { printf '[syncthing] %s\n' "$*"; }
die() { printf '[syncthing] error: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || die "run as the deck user, not root"

changed=0

# 1. The pinned binary, checked against the release's signed checksum.
if [ "$("$bin" --version 2>/dev/null | awk '{print $2}')" != "$VERSION" ]; then
	tmp=$(mktemp -d)
	trap 'rm -rf "$tmp"' EXIT
	name="syncthing-linux-amd64-$VERSION"
	log "downloading $name"
	curl -fsSL -o "$tmp/st.tgz" "https://github.com/syncthing/syncthing/releases/download/$VERSION/$name.tar.gz"
	echo "$SHA256  $tmp/st.tgz" | sha256sum -c --quiet - || die "checksum mismatch"
	tar -xzf "$tmp/st.tgz" -C "$tmp" "$name/syncthing"
	mkdir -p "$(dirname "$bin")"
	install -m 755 "$tmp/$name/syncthing" "$bin"
	changed=1
fi

# 2. Upstream's user unit (etc/linux-systemd/user in the tarball), pointed at the binary above.
unit_text='[Unit]
Description=Syncthing - Open Source Continuous File Synchronization
Documentation=man:syncthing(1)
StartLimitIntervalSec=60
StartLimitBurst=4

[Service]
Environment="STLOGFORMATTIMESTAMP="
Environment="STLOGFORMATLEVELSTRING=false"
Environment="STLOGFORMATLEVELSYSLOG=true"
ExecStart=%h/.local/bin/syncthing serve --no-browser --no-restart --no-upgrade
Restart=on-failure
RestartSec=1
SuccessExitStatus=3 4
RestartForceExitStatus=3 4

# Hardening
SystemCallArchitectures=native
MemoryDenyWriteExecute=true
NoNewPrivileges=true

[Install]
WantedBy=default.target'
if [ "$(cat "$unit" 2>/dev/null)" != "$unit_text" ]; then
	mkdir -p "$(dirname "$unit")"
	printf '%s\n' "$unit_text" >"$unit"
	changed=1
fi

# 3. First run only: make keys and config, and set the options before Syncthing ever starts, so it
#    never reaches a relay or discovery server even for a moment.
if [ ! -f "$cfg" ]; then
	log "generating keys and config"
	"$bin" generate --no-port-probing >/dev/null
	OPTIONS="$OPTIONS" python3 - "$cfg" <<'EOF'
import json, os, sys, xml.etree.ElementTree as ET
tree = ET.parse(sys.argv[1])
opts = tree.getroot().find("options")
for k, v in json.loads(os.environ["OPTIONS"]).items():
    opts.find(k).text = str(v).lower() if isinstance(v, bool) else str(v)
tree.write(sys.argv[1])
EOF
	changed=1
fi

systemctl --user daemon-reload
systemctl --user enable --quiet syncthing.service
if [ "$changed" = 1 ]; then
	systemctl --user restart syncthing.service
else
	systemctl --user start syncthing.service
fi

# 4. The rest goes through the REST API, which applies live.
KEY=$(grep -o '<apikey>[^<]*</apikey>' "$cfg" | sed 's/<[^>]*>//g') \
OPTIONS="$OPTIONS" IGNORES="$IGNORES" HUB_ID="$HUB_ID" HUB_ADDR="$HUB_ADDR" \
FOLDER_ID="$FOLDER_ID" FOLDER_LABEL="$FOLDER_LABEL" FOLDER_PATH="$FOLDER_PATH" \
python3 - <<'EOF'
import json, os, sys, time, urllib.error, urllib.request
env = os.environ

def call(method, path, body=None):
    req = urllib.request.Request("http://127.0.0.1:8384" + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"X-API-Key": env["KEY"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read()
        return json.loads(raw) if raw else None

def retry(fn, tries=30):
    for i in range(tries):
        try:
            return fn()
        except (urllib.error.URLError, ConnectionError):
            if i == tries - 1:
                raise
            time.sleep(1)

try:
    retry(lambda: call("GET", "/rest/system/ping"))
except urllib.error.URLError:
    sys.exit("[syncthing] error: Syncthing did not come up; see: journalctl --user -u syncthing")

call("PATCH", "/rest/config/options", json.loads(env["OPTIONS"]))
me = call("GET", "/rest/system/status")["myID"]

hub = next((d for d in call("GET", "/rest/config/devices") if d["deviceID"] == env["HUB_ID"]), None)
hub = hub or call("GET", "/rest/config/defaults/device")
hub.update({"deviceID": env["HUB_ID"], "name": "nas-hub", "addresses": [env["HUB_ADDR"]]})
call("PUT", f"/rest/config/devices/{env['HUB_ID']}", hub)

fid = env["FOLDER_ID"]
folder = next((f for f in call("GET", "/rest/config/folders") if f["id"] == fid), None)
folder = folder or call("GET", "/rest/config/defaults/folder")
folder.update({"id": fid, "label": env["FOLDER_LABEL"], "path": env["FOLDER_PATH"], "type": "receiveonly",
               "devices": [{"deviceID": d, "introducedBy": "", "encryptionPassword": ""} for d in (me, env["HUB_ID"])]})
call("PUT", f"/rest/config/folders/{fid}", folder)
# The folder directory appears a moment after the folder is added.
retry(lambda: call("POST", f"/rest/db/ignores?folder={fid}", {"ignore": json.loads(env["IGNORES"])}), tries=15)

others = [f["id"] for f in call("GET", "/rest/config/folders") if f["id"] != fid]
print(f"[syncthing] ready: folder {fid} ({folder['type']}) at {env['FOLDER_PATH']}, hub {env['HUB_ADDR']}")
if others:
    print(f"[syncthing] note: other folders configured here: {', '.join(others)}")
print(f"[syncthing] this Deck's device ID: {me}")
EOF
log "next, on the Mac: python3 configs/host/steamdeck/syncthing/pair-hub.py"
