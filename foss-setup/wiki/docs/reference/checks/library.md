# Checks — library

`foss-setup/verification/checks.d/library.yaml` — 3 check(s). Run hourly/daily by the verification harness; page via ntfy. See [Verification runbook](../../runbooks/verification.md).

## `library-chapo-e2e`

library MCP: Chapo search -> player page -> mp3 range -> clip, + save/search/delete round trip (lai-32)

- **host:** `mini` · **severity:** `warn` · **guards task:** `lai-32` · **enabled:** True
- **expects:** `^LIBRARY_OK chapo `

```bash
python3 /opt/verification/bin/library-e2e.py chapo
```

## `library-sources-e2e`

library MCP reaches Kiwix (Wikipedia read), homelab wiki, photon geocoder, SearXNG (lai-32)

- **host:** `mini` · **severity:** `warn` · **guards task:** `lai-32` · **enabled:** True
- **expects:** `^LIBRARY_OK sources `

```bash
python3 /opt/verification/bin/library-e2e.py sources
```

## `library-zim-served`

Tabaska Library ZIM: current build served by Kiwix, covers every episode, searchable (lai-32)

- **host:** `mini` · **severity:** `warn` · **guards task:** `lai-32` · **enabled:** True
- **expects:** `^LIBRARY_OK zim `

```bash
python3 /opt/verification/bin/library-e2e.py zim
```

[← All checks](index.md) · [Verification runbook](../../runbooks/verification.md)
