#!/usr/bin/env bash
# Publish the FFXI Deck bundle from the repo into the Syncthing folder "FFXI Deck" (id ffxi-deck).
# Run on the Mac after editing anything here. It fetches the pinned assets (assets.lock.json) into
# the folder's assets/, then mirrors the scripts and settings over. Syncthing carries it to the NAS
# hub, and from there to the Deck once the Deck joins the folder.
set -euo pipefail

src="$(cd "$(dirname "$0")" && pwd)"
dest="${FFXI_DECK_DIR:-$HOME/FFXI-Deck}"

if [ ! -d "$dest/.stfolder" ]; then
	echo "error: $dest is not a Syncthing folder (no .stfolder); see README, 'Syncthing folder'" >&2
	exit 1
fi

python3 "$src/ffxi-deck.py" fetch --dest "$dest/assets" "$@"

rsync -a --delete \
	--exclude '/assets/' --exclude '/.stfolder' --exclude '/.stignore' --exclude '/.stversions' \
	--exclude '/publish.sh' --exclude '/stignore' --exclude '__pycache__' \
	"$src/" "$dest/"
cp "$src/stignore" "$dest/.stignore"

echo "published to $dest ($(du -sh "$dest" | cut -f1))"
