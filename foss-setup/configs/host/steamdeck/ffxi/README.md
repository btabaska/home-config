# FFXI on the Steam Deck (retail, Lumoria + Windower 4)

Everything needed to set up FINAL FANTASY XI retail on the Steam Deck OLED: scripts, settings,
and pinned copies of the addons and map packs. Planned 2027-01-01. **Not run on the Deck yet:**
the first real run will confirm the Lumoria and Windower paths the script assumes. `configure`
and `restore` were tested on the Mac against a mock Lumoria prefix: a second `configure` changes
nothing, and `restore` returns the tree byte-for-byte.

Why this route: Lumoria is Windower's own Linux installer and launcher, with a SteamOS guide.
It runs Square Enix's own client under Proton. XI on Anything (a native rebuild of the client)
was looked at and set aside for a retail account: its PlayOnline sign-in is closed source and it
replaces the game's core, so the account risk is higher.

## Where it lives

- **Source of truth:** this repo folder, `foss-setup/configs/host/steamdeck/ffxi/`. Edit here.
- **Syncthing folder:** id `ffxi-deck`, label "FFXI Deck". Created 2027-01-01.
  - Mac: `~/FFXI-Deck` (authoring side; `publish.sh` writes here).
  - NAS hub: `/volume1/docker/syncthing/ffxi-deck` (30-day staggered versioning, like the other folders).
  - Deck: `~/FFXI-Deck`, receive only. Joined 2027-01-01 (see "Joining the Deck").
- **Big files are not in git.** The repo is public and the addons and maps are other people's
  work. `assets.lock.json` pins each one (URL or commit, plus sha256), and `publish.sh`
  downloads them into the Syncthing folder's `assets/`.

## What is in the bundle

| Path | What it is |
| --- | --- |
| `ffxi-deck.py` | The one script: `fetch`, `bootstrap`, `status`, `configure`, `restore` |
| `settings.json` | Every setting `configure` applies (screen size, UI scale, addons, maps, frame rate) |
| `assets.lock.json` | Pinned downloads |
| `assets/addons/` | XIPivot, XivParty, Balloon, and Windower's own xivbar, barfiller, findAll, enternity, distance, TParty |
| `assets/libs/` | Windower's shared addon libraries (only used to fill gaps) |
| `assets/overlays/` | Remapster 1024-pixel maps and XIVision labeled maps, loaded through XIPivot |

## Setting up the Deck, in order

Steps marked **(you)** need your hands or your password. The rest is the script.

1. **Join the Deck to the Syncthing folder.** Done 2027-01-01; see "Joining the Deck" below.
   The bundle is ready when `~/FFXI-Deck/assets/.fetched.json` exists on the Deck.
2. **Install Lumoria.** In Desktop Mode, open Konsole and run:
   `python3 ~/FFXI-Deck/ffxi-deck.py bootstrap`
3. **(you) Create the prefix in Lumoria.** Open Lumoria. Create a new prefix. Choose region US,
   launcher Windower 4, runner GE-Proton. Keep the default location (Lumoria's SteamOS page warns
   that other folders struggle with FFXI's many small files). Let it download and install.
4. **(you) Update the game.** In Lumoria, start PlayOnline Viewer. Sign in with your PlayOnline
   ID, password and one-time code. Let it update PlayOnline and FFXI. Stop at character select.
   This is the slow part; keep the Deck plugged in.
5. **(you) Set up the controller.** Both tools are in Lumoria's prefix menu.
   - PlayOnline Config: tick Enable Gamepad, open Gamepad Configuration, swap Button 2 and Button 3.
   - FFXI Gamepad Config: tick Enable Gamepad, turn on XInput, choose the XInput preset.
6. **(you) Optional game settings.** In Final Fantasy XI Config: untick "Play opening movie on
   startup". Texture compression: uncompressed. Font: high quality.
7. **(you) Start Windower once, then close it.** This creates Windower's `settings.xml`.
   Close Lumoria too.
8. **Configure.** In Konsole: `python3 ~/FFXI-Deck/ffxi-deck.py configure`
   It copies the addons and maps in, sets 1280x800 borderless at UI scale 1, turns on the
   Config plugin (30 fps, longer draw distance), writes the startup script, and turns on 16x
   texture filtering for the prefix. It backs up everything it changes first.
9. **(you) Add it to Steam.** Fully quit Steam. In Lumoria: Manage Prefix, Shortcuts, then the
   Steam icon. Give Lumoria access to `/home/deck/.local/share/Steam` when it asks. Restart Steam.
10. **(you) In Game Mode:** open the new shortcut's Properties, then Controller, then choose
    **Disable Steam Input**. Artwork: the SteamGridDB plugin is already installed.
11. **Play from that Steam shortcut.** Not from inside Lumoria: Lumoria says that doubles inputs
    in Game Mode. You type your PlayOnline password and code each session (Steam + X opens the
    keyboard).

Check progress any time: `python3 ~/FFXI-Deck/ffxi-deck.py status`

## Changing a setting

1. Edit `settings.json` in this repo folder, on the Mac.
2. Run `./publish.sh` on the Mac. Syncthing carries it to the hub and the Deck.
3. On the Deck, with the game and Lumoria closed: `python3 ~/FFXI-Deck/ffxi-deck.py configure`

Examples: `uiscale` 1.25 if the text is too small. `FrameRateDivisor 1` for 60 fps (it sometimes
breaks cutscenes; also set `"dxvk_max_frame_rate": "60"` under `lumoria_prefix`).

## Undo

`python3 ~/FFXI-Deck/ffxi-deck.py restore` puts back the files the last `configure` changed and
removes what it added. Backups live in `~/.local/state/ffxi-deck/backups/` on the Deck (local
only, not synced).

## How `configure` touches Windower

- The startup lines live in `Windower4/scripts/ffxi-deck.txt`, which the script owns.
  `init.txt` only gets one line at the top, `exec ffxi-deck.txt`, so your own lines stay yours.
  XIPivot loads first, as it must.
- Addon folders are copied file by file. An addon's existing `data/settings.xml` is never
  overwritten, so your in-game tweaks survive.
- `settings.xml`: the profile named in `settings.json` (`""` is Windower's default profile)
  gets `windowmode`, `width`, `height`, `uiscale`, and `<plugin>Config</plugin>` in `autoload`.
- Lumoria's `prefixes.json`: sets `dxvk_sampler_anisotropy` and any `runtime_env_vars`.
  It refuses to run while Lumoria, PlayOnline or Windower is open, since they rewrite these files.

## Joining the Deck

Done 2027-01-01 with the two scripts in `../syncthing/`. To redo it (a wiped Deck, or a new
Syncthing version), run them again; both are safe to re-run.

1. `ssh deck 'bash -s' < ../syncthing/setup-deck.sh` (from the Mac). On the Deck it installs the
   pinned Syncthing binary (checked against the release's signed checksum) to `~/.local/bin`, as
   a systemd user service. No sudo, and nothing outside the home folder, so SteamOS updates leave
   it alone. The deck user already lingers, so it keeps running in Game Mode. It switches off
   relays, global discovery, UPnP, crash and usage reports, and self-upgrade before Syncthing
   first starts. Then it adds the NAS hub (`tcp://192.168.10.4:22000`) and folder `ffxi-deck` at
   `~/FFXI-Deck`, **receive only**, so a mistake on the Deck never flows back.
2. `python3 ../syncthing/pair-hub.py` (on the Mac). It adds the Deck to the hub and to folder
   `ffxi-deck`. The Deck pairs with the hub only, not the Mac, because the hub is always on.
3. Check: on the hub, the Deck's connection type must be `tcp`, never `relay`.

The old "steamdeck" device and its broken folder `dqetx-diqwm` from an earlier attempt were
removed from the Mac the same day.

## Known issues to expect

- **Nothing launches in Game Mode:** add `"LD_PRELOAD": ""` under `runtime_env_vars` in
  `settings.json`, publish, configure (Lumoria FAQ fix).
- **XIPivot does not load:** install `vcrun2022` from Lumoria's Manage Prefix, Packages.
- **Balloon shows boxes instead of symbols:** its theme font is not registered in the prefix
  (the ffxi-on-linux guide's `register-fonts.py` fixes it).
- **Do not add FFXIDB** (Windower's docs: crashes the game on the Deck) or the AshenbubsHD
  Prime 4x texture pack (fills the game's fixed texture pool under Windower, then crashes).

## Credits and sources

- Lumoria: https://github.com/Windower/Lumoria (SteamOS, FAQ and gamepad wiki pages)
- Setup details cross-checked against https://github.com/DutchProcrastinator/ffxi-on-linux
- XIPivot (HealsCodes), Remapster maps (AkadenTK, CC-BY-SA-4.0), XIVision (Mr-Sithel),
  XivParty (Tylas11), Balloon (StarlitGhost), Windower's addons (Windower/Lua)
