# library-zim — nightly "Tabaska Library" ZIM (lai-32)

| File | Live target on the mini | Purpose |
|------|-------------------------|---------|
| `library-zim.service` | `/etc/systemd/system/library-zim.service` | runs `/opt/stacks/library/ship-zim.sh` as btabaska |
| `library-zim.timer` | `/etc/systemd/system/library-zim.timer` | 04:40 nightly, before the NAS 05:15 kiwix refresh |

Manual install, like the other mini host units (not ansible-managed):

```bash
sudo cp library-zim.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now library-zim.timer
```

`ship-zim.sh` (versioned with the stack in `stacks/library/`) asks the container to rebuild the ZIM
only when the Chapo index or the saved references changed, then streams a new file to
`/volume1/zim` over `ssh nas 'cat >'` (SFTP is off on the NAS) and deletes the older
`tabaska_library_*.zim`. Kiwix serves it after the NAS `kiwix-library-refresh.sh` run at 05:15.
Runbook: `wiki/docs/runbooks/library.md`.
