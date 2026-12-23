#!/bin/bash
# ship-zim.sh — lai-32: build the "Tabaska Library" ZIM in the library container and, when a new
# file came out, copy it to the NAS ZIM share so the 05:15 kiwix refresh adds it (the dated
# filename changes the ZIM set, which is what makes the refresh rebuild + restart).
# Run by library-zim.service (configs/host/mini/library-zim/) as btabaska, 04:40 nightly.
# SFTP/scp are disabled on the NAS, so the copy is `ssh nas 'cat > …'` into .incoming then mv.
set -euo pipefail
cd "$(dirname "$0")"
docker exec library python build_zim.py
file=$(python3 -c "import json;print(json.load(open('data/zim/state.json'))['file'])")
src="data/zim/$file"
[ -s "$src" ] || { echo "no ZIM at $src" >&2; exit 1; }
if ssh -o BatchMode=yes nas "test -s /volume1/zim/$file"; then
  echo "NAS already has $file"
  exit 0
fi
ssh -o BatchMode=yes nas "cat > /volume1/zim/.incoming/$file.part" < "$src"
want=$(stat -c %s "$src")
ssh -o BatchMode=yes nas "set -e; got=\$(stat -c %s /volume1/zim/.incoming/$file.part); [ \"\$got\" = $want ]
  mv /volume1/zim/.incoming/$file.part /volume1/zim/$file
  for old in /volume1/zim/tabaska_library_*.zim; do [ \"\$old\" = /volume1/zim/$file ] || rm -f \"\$old\"; done"
echo "shipped $file ($want bytes); kiwix adds it at the 05:15 refresh"
