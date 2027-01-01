#!/usr/bin/env python3
"""Pair the Steam Deck with the NAS Syncthing hub and share the "FFXI Deck" folder to it.

Run on the Mac after setup-deck.sh has run on the Deck. It reads the hub's API key over `ssh nas`
and the Deck's device ID over `ssh deck`, then adds the Deck to the hub's devices and to folder
ffxi-deck. The Deck side already lists the hub and the folder (receive only), so syncing starts as
soon as this finishes. Safe to re-run.
"""
import json
import subprocess
import urllib.request

HUB_API = "http://192.168.10.4:8384"
HUB_CONFIG = "/volume1/docker/syncthing/config/config.xml"
DECK_NAME = "steamdeck"
DECK_ADDRESSES = ["tcp://192.168.10.204:22000", "dynamic"]
FOLDER_ID = "ffxi-deck"


def ssh(host, cmd):
    return subprocess.run(["ssh", "-o", "ConnectTimeout=8", host, cmd],
                          capture_output=True, text=True, check=True).stdout.strip()


KEY = ssh("nas", f"grep -o '<apikey>[^<]*</apikey>' {HUB_CONFIG} | sed 's/<[^>]*>//g'")


def call(method, path, body=None):
    req = urllib.request.Request(HUB_API + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


deck_id = ssh("deck", "~/.local/bin/syncthing device-id")

dev = next((d for d in call("GET", "/rest/config/devices") if d["deviceID"] == deck_id), None)
dev = dev or call("GET", "/rest/config/defaults/device")
dev.update({"deviceID": deck_id, "name": DECK_NAME, "addresses": DECK_ADDRESSES})
call("PUT", f"/rest/config/devices/{deck_id}", dev)

folder = call("GET", f"/rest/config/folders/{FOLDER_ID}")
if not any(d["deviceID"] == deck_id for d in folder["devices"]):
    folder["devices"].append({"deviceID": deck_id, "introducedBy": "", "encryptionPassword": ""})
    call("PUT", f"/rest/config/folders/{FOLDER_ID}", folder)

shared = [d["deviceID"][:7] for d in call("GET", f"/rest/config/folders/{FOLDER_ID}")["devices"]]
print(f"hub knows {DECK_NAME} {deck_id[:7]}; folder {FOLDER_ID} shared with {', '.join(shared)}")
