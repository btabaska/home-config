#!/usr/bin/env python3
"""tailnet-key-expiry (net-17) — no fleet node's Tailscale key expires within 7 days.

2026-12-23: macmini, TabaskaNAS, the MacBook and seedbox all had node keys expiring the same day.
The mini went first (13:37): ssh mini/nas aliases on the tailnet name died, and every container
that inherited MagicDNS (100.100.100.100) as its upstream lost external DNS (SearXNG returned
nothing, ntfy could not reach its push upstream). Nothing warned beforehand. Disabling key expiry
per machine in the Tailscale admin console (or tagging the node) makes KeyExpiry null = pass.

Reads `tailscale status --json` on the mini (no root needed). Prints KEYS_OK / KEYS_BAD <list>.
"""
import datetime as dt
import json
import subprocess
import sys

FLEET = ("macmini", "nas", "rig-win", "brandons-macbook-air", "seedbox")  # DNSName first labels
WARN_DAYS = 7

try:
    st = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True,
                                   timeout=20).stdout)
except Exception as e:  # noqa: BLE001
    print(f"KEYS_BAD tailscale status unreadable: {e}")
    sys.exit(0)
now = dt.datetime.now(dt.timezone.utc)
nodes = [st["Self"]] + list((st.get("Peer") or {}).values())
bad, seen = [], set()
for n in nodes:
    label = (n.get("DNSName") or "").split(".")[0]
    if label not in FLEET:
        continue
    seen.add(label)
    if n.get("Expired"):
        bad.append(f"{label}=EXPIRED")
        continue
    exp = n.get("KeyExpiry")
    if exp:
        left = (dt.datetime.fromisoformat(exp.replace("Z", "+00:00")) - now).total_seconds() / 86400
        if left <= 0:
            bad.append(f"{label}=EXPIRED")  # a node does not flag its own key Expired
        elif left < WARN_DAYS:
            bad.append(f"{label}={left:.1f}d")
missing = sorted(set(FLEET) - seen)
if missing:
    bad.append("not-on-tailnet:" + ",".join(missing))
print(("KEYS_BAD " + " ".join(bad)) if bad else f"KEYS_OK {len(seen)} fleet nodes, none expiring within {WARN_DAYS}d")
