# Checks — network

`foss-setup/verification/checks.d/network.yaml` — 2 check(s). Run hourly/daily by the verification harness; page via ntfy. See [Verification runbook](../../runbooks/verification.md).

## `net-trusted-to-iot-reachable`

Trusted->IoT control path open (Hue bridge 192.168.20.100:80 reachable)

- **host:** `mini` · **severity:** `warn` · **guards task:** `net-05` · **enabled:** True
- **expects:** `^reach=ok$`

```bash
timeout 4 bash -c 'echo > /dev/tcp/192.168.20.100/80' 2>/dev/null && echo reach=ok || echo reach=BAD
```

## `tailnet-key-expiry`

No fleet Tailscale node key expired or expiring within 7 days (macmini, nas, rig-win, MacBook, seedbox)

- **host:** `mini` · **severity:** `crit` · **guards task:** `net-17` · **enabled:** True
- **expects:** `^KEYS_OK `

```bash
python3 /opt/verification/bin/tailnet-key-expiry.py
```

[← All checks](index.md) · [Verification runbook](../../runbooks/verification.md)
