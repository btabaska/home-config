# /etc/hosts additions on the mini (net-17)

Appended by hand 2026-12-23 (the mini's host files are not ansible-managed):

```
# net-17 (2026-12-23): bare fleet names for checks (http://nas:..., http://rig:...) used to resolve
# via the tailnet search domain; that died with the node-key expiry. LAN IPs, always.
192.168.10.4 nas
192.168.10.12 rig
```

Why: 16 checks.d probes call `http://nas:<port>` and one `http://rig:<port>`. Those bare names only
resolved through Tailscale's `search tailb31641.ts.net`; when the mini's node key expired, resolved
dropped the search domain and `nas-immich` / `nas-plex` went red with the services fine.
Docker containers do not read this file (they use their own `dns:`; see the net-16/net-17 pins).
