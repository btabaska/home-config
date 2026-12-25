# Checks — system

`foss-setup/verification/checks.d/system.yaml` — 11 check(s). Run hourly/daily by the verification harness; page via ntfy. See [Verification runbook](../../runbooks/verification.md).

## `sys-ansible-pull`

ansible-pull last run succeeded

- **host:** `mini` · **severity:** `crit` · **guards task:** `glue-08` · **enabled:** True
- **expects:** `^ExecMainStatus=0$`

```bash
systemctl show ansible-pull.service -p ExecMainStatus
```

## `sys-failed-units`

no failed systemd units on mini

- **host:** `mini` · **severity:** `warn` · **guards task:** `glue-08` · **enabled:** True
- **expects:** `^0$`

```bash
systemctl --failed --no-legend | wc -l
```

## `sys-disk-root`

root filesystem below 85% used

- **host:** `mini` · **severity:** `crit` · **guards task:** `glue-08` · **enabled:** True
- **expects:** `^([0-7]?[0-9]|8[0-5])$`

```bash
df --output=pcent / | tail -1 | tr -dc '0-9'
```

## `sys-docker-restart-loops`

no container with RestartCount > 3

- **host:** `mini` · **severity:** `warn` · **guards task:** `docker-12` · **enabled:** True
- **expects:** `^0$`

```bash
docker ps -q | xargs -r docker inspect --format '{{.Name}} {{.RestartCount}}' | awk '$2>3' | wc -l
```

## `sys-tailscale-peers`

tailscale up with at least 1 online peer

- **host:** `mini` · **severity:** `crit` · **guards task:** `net-05` · **enabled:** True
- **expects:** `^[1-9][0-9]*$`

```bash
tailscale status --json | python3 -c 'import json,sys;d=json.load(sys.stdin);print(sum(1 for p in d.get("Peer",{}).values() if p.get("Online")))'
```

## `sys-home-assistant`

Home Assistant answers on 192.168.10.50:8123

- **host:** `url` · **severity:** `crit` · **guards task:** `ha-01` · **enabled:** True
- **expects:** `^200$`

```bash
curl -s -o /dev/null -m 8 -w '%{http_code}' http://192.168.10.50:8123/
```

## `sys-seedbox-ssh`

seedbox reachable over SSH (disabled: SSH blocked by ACL)

- **host:** `local` · **severity:** `info` · **guards task:** `seed-01` · **enabled:** False
- **expects:** `^seedbox-ok$`

```bash
ssh -o BatchMode=yes -o ConnectTimeout=8 seedbox 'echo seedbox-ok'
```

## `sys-docker-subnet-squat`

no docker network overlaps 192.168.0.0/16 (LAN/VLAN space)

- **host:** `mini` · **severity:** `warn` · **guards task:** `ha-19` · **enabled:** True
- **expects:** `^0$`

```bash
docker network ls -q | xargs -n1 docker network inspect --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}' 2>/dev/null | grep -c '^192\.168\.' || true
```

## `sys-docker-vlan-overlap`

no docker network overlaps a routable VLAN (Trusted 192.168.10 / IoT 192.168.20)

- **host:** `mini` · **severity:** `crit` · **guards task:** `fix-66` · **enabled:** True
- **expects:** `^VLAN_OVERLAP_OK n=[0-9]+$`

```bash
docker network ls -q | xargs -n1 docker network inspect --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}' 2>/dev/null | python3 -c 'import sys,ipaddress; V=[ipaddress.ip_network(x) for x in ("192.168.10.0/24","192.168.20.0/24")]; N=[ipaddress.ip_network(t,strict=False) for t in sys.stdin.read().split() if "/" in t]; bad=["%s->%s"%(n,v) for n in N for v in V if n.overlaps(v)]; print("VLAN_OVERLAP_OK n=%d"%len(N) if not bad else "VLAN_OVERLAP_FAIL "+",".join(bad))'
```

## `sys-disk-smart-health`

Scrutiny reports all 7 fleet disks present with 0 failed SMART status

- **host:** `mini` · **severity:** `warn` · **guards task:** `glue-10` · **enabled:** True
- **expects:** `^smart_ok drives=[0-9]+$`

```bash
curl -sm 10 http://nas:8080/api/summary | python3 -c 'import sys,json;d=json.load(sys.stdin);s=d.get("data",{}).get("summary",{});bad=[k for k,v in s.items() if v.get("device",{}).get("device_status",0)];print("smart_ok drives=%d" % len(s)) if (d.get("success") and len(s)>=7 and not bad) else print("smart_FAIL drives=%d failed=%d" % (len(s),len(bad)))' || echo smart_ERR
```

## `sys-disk-smart-fresh`

Scrutiny SMART data is fresh for all disks (collector→hub publish still landing, not stale-green)

- **host:** `mini` · **severity:** `warn` · **guards task:** `glue-10` · **enabled:** True
- **expects:** `^smart_fresh drives=[0-9]+ `

```bash
RM=$(bash /opt/verification/bin/rig-mode.sh); curl -sm 10 http://nas:8080/api/summary | python3 -c 'import sys,json,datetime; d=json.load(sys.stdin); s=d.get("data",{}).get("summary",{}); rigwin=sys.argv[1:2]==["windows"]; now=datetime.datetime.now(datetime.timezone.utc); ages={k:(now-datetime.datetime.fromisoformat((((v.get("smart") or {}).get("collector_date")) or "1970-01-01T00:00:00Z").replace("Z","+00:00"))).total_seconds()/3600.0 for k,v in s.items()}; stale=[k for k,a in ages.items() if a>40 and not (rigwin and s[k]["device"].get("host_id")=="rig")]; ages={k:a for k,a in ages.items() if not (rigwin and s[k]["device"].get("host_id")=="rig")}; mx=max(ages.values(), default=1e9); print("smart_fresh drives=%d max_age=%.1fh" % (len(s), mx)) if (d.get("success") and len(s)>=7 and not stale) else print("smart_STALE drives=%d stale=%d max_age=%.1fh" % (len(s), len(stale), mx))' "$RM" || echo smart_fresh_ERR
```

[← All checks](index.md) · [Verification runbook](../../runbooks/verification.md)
