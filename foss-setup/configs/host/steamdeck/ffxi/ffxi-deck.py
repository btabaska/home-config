#!/usr/bin/env python3
"""FFXI retail on the Steam Deck: Lumoria + Windower 4, set up from this bundle.

Runs from the bundle folder (the Syncthing folder "FFXI Deck"). Standard library only.

  fetch      (Mac or Deck) download the pinned files in assets.lock.json into assets/
  bootstrap  (Deck)        install Lumoria from Flathub (user install, no sudo)
  status     (Deck)        what is in place and what is left to do
  configure  (Deck)        addons, map overlays, Windower settings, init script, Lumoria prefix settings
  restore    (Deck)        undo every configure run, back to the state before the first

configure never touches game files. Every file it overwrites is backed up first under
~/.local/state/ffxi-deck/backups/<time>/, and restore puts them back.
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent
LOCK = BUNDLE / "assets.lock.json"
SETTINGS = BUNDLE / "settings.json"
APP_ID = "net.windower.Lumoria"
HOME = Path.home()
# Lumoria keeps prefixes.json in $XDG_CONFIG_HOME/lumoria (src/utils/paths.vala); Flatpak remaps that.
LUMORIA_REGISTRIES = [
    HOME / ".var/app" / APP_ID / "config/lumoria/prefixes.json",
    HOME / ".config/lumoria/prefixes.json",
]
STATE = HOME / ".local/state/ffxi-deck"
MANAGED_SCRIPT = "ffxi-deck.txt"
EXEC_LINE = f"exec {MANAGED_SCRIPT}"
ROM_DIR = re.compile(r"^rom\d*$", re.IGNORECASE)


def die(msg):
    sys.exit(f"error: {msg}")


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return default


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2) + "\n")


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- fetch

def download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "ffxi-deck-bundle"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def safe_extract(zpath, dest):
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            p = Path(name)
            if p.is_absolute() or ".." in p.parts:
                die(f"{zpath.name}: unsafe path in archive: {name}")
        z.extractall(dest)


def sparse_checkout(repo, commit, paths, dest):
    run(["git", "init", "-q", str(dest)])
    g = ["git", "-C", str(dest)]
    run(g + ["remote", "add", "origin", repo])
    run(g + ["sparse-checkout", "set", "--no-cone", *[f"/{p}/" for p in paths]])
    run(g + ["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit])
    run(g + ["checkout", "-q", "FETCH_HEAD"])
    shutil.rmtree(dest / ".git")


def find_addon_dir(root, name):
    """The shallowest folder holding <name>.lua (any case): an addon's own folder."""
    hits = sorted((p.parent for p in root.rglob("*.lua")
                   if p.stem.lower() == name.lower() and "__MACOSX" not in p.parts),
                  key=lambda d: len(d.parts))
    if not hits:
        die(f"no {name}.lua in the download")
    return hits[0]


def find_rom_dirs(base):
    """ROM, ROM2 ... folders (not nested in one another), as XIPivot overlays expect."""
    found = {}
    for d in sorted(base.rglob("*"), key=lambda p: len(p.parts)):
        parents = d.relative_to(base).parts[:-1]
        if "__MACOSX" in parents or not d.is_dir() or not ROM_DIR.match(d.name):
            continue
        if not any(ROM_DIR.match(x) for x in parents):
            if d.name.upper() in found:
                die(f"two {d.name} folders in {base}: {found[d.name.upper()]} and {d}")
            found[d.name.upper()] = d
    if not found:
        die(f"no ROM folders under {base}")
    return list(found.values())


def replace_dir(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst)


def install_asset(asset, root, dest):
    inst = asset["install"]
    if "addon" in inst:
        replace_dir(find_addon_dir(root, inst["addon"]), dest / "addons" / inst["addon"])
    if "overlay" in inst:
        target = dest / "overlays" / inst["overlay"]
        if target.exists():
            shutil.rmtree(target)
        for rom in find_rom_dirs(root / inst.get("from", "")):
            shutil.copytree(rom, target / rom.name.upper())
        tiny = [p for p in target.rglob("*") if p.is_file() and p.stat().st_size < 1024]
        if tiny:
            print(f"  warning: {len(tiny)} files under 1 KB in {target.name} (Git LFS pointers?)")
    if "libs" in inst:
        replace_dir(root / inst["libs"], dest / "libs")
    for name in inst.get("addons", []):
        replace_dir(root / inst["addons_from"] / name, dest / "addons" / name)


def cmd_fetch(args):
    dest = Path(args.dest).expanduser() if args.dest else BUNDLE / "assets"
    dest.mkdir(parents=True, exist_ok=True)
    lock = load_json(LOCK, None) or die(f"missing {LOCK}")
    done_path = dest / ".fetched.json"
    done = load_json(done_path, {})
    lock_changed = False
    for a in lock["assets"]:
        key = a.get("commit") or a["url"]
        if done.get(a["id"]) == key and not args.force:
            print(f"ok     {a['id']}  {a['version']}")
            continue
        print(f"fetch  {a['id']}  {a['version']}")
        with tempfile.TemporaryDirectory(prefix="ffxi-deck-") as tmp:
            tmp = Path(tmp)
            root = tmp / "x"
            if a["kind"] == "zip":
                zpath = tmp / "download.zip"
                download(a["url"], zpath)
                digest = sha256(zpath)
                if a.get("sha256") is None:
                    a["sha256"] = digest
                    lock_changed = True
                elif a["sha256"] != digest:
                    die(f"{a['id']}: sha256 {digest} does not match the lock ({a['sha256']})")
                safe_extract(zpath, root)
            elif a["kind"] == "git-sparse":
                sparse_checkout(a["repo"], a["commit"], a["paths"], root)
            else:
                die(f"{a['id']}: unknown kind {a['kind']}")
            install_asset(a, root, dest)
        done[a["id"]] = key
        save_json(done_path, done)
    if lock_changed:
        save_json(LOCK, lock)
        print(f"recorded first-fetch sha256 values in {LOCK}; commit it")


# ---------------------------------------------------------------- Deck side

def flatpak(*args):
    if not shutil.which("flatpak"):
        return None
    return subprocess.run(["flatpak", *args], capture_output=True, text=True)


def lumoria_installed():
    r = flatpak("info", APP_ID)
    return r is not None and r.returncode == 0


def game_running():
    """Running Lumoria instances. PlayOnline and Windower run inside Lumoria's sandbox, and
    they rewrite the files configure edits."""
    r = flatpak("ps", "--columns=instance,application")
    return [line for line in r.stdout.splitlines() if APP_ID in line] if r else []


def find_registry():
    return next((p for p in LUMORIA_REGISTRIES if p.exists()), None)


def pick_prefix(prefix_id):
    reg = find_registry()
    if not reg:
        return None, None
    entries = load_json(reg, {}).get("prefixes", [])
    if prefix_id:
        entries = [e for e in entries if e.get("id") == prefix_id]
    else:
        # launcher_id is only written when set; Windower 4 is Lumoria's default launcher.
        entries = [e for e in entries if e.get("launcher_id", "windower4") == "windower4"]
    if len(entries) > 1:
        die("more than one Windower prefix in Lumoria; pass --prefix with one of: "
            + ", ".join(e["id"] for e in entries))
    return reg, (entries[0] if entries else None)


class Paths:
    def __init__(self, entry):
        self.root = Path(entry["path"]).expanduser()
        self.drive_c = self.root / "pfx" / "drive_c"
        se = self.drive_c / "Program Files (x86)" / "PlayOnline" / "SquareEnix"
        self.pol = se / "PlayOnlineViewer" / "pol.exe"
        self.ffxi = se / "FINAL FANTASY XI" / "FFXiMain.dll"
        self.windower = self.drive_c / "Windower4"
        self.settings = self.windower / "settings.xml"
        self.scripts = self.windower / "scripts"
        self.addons = self.windower / "addons"


class Changes:
    """Backs up each file before it changes, and notes what it creates, for restore."""

    def __init__(self):
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.dir = STATE / "backups" / stamp
        self.manifest = {"time": stamp, "backed_up": [], "created": []}
        self._seen = set()

    def before_write(self, path):
        path = Path(path)
        if str(path) in self._seen:
            return
        self._seen.add(str(path))
        if path.exists():
            copy = self.dir / "files" / path.relative_to("/")
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy)
            self.manifest["backed_up"].append(str(path))
        else:
            self.manifest["created"].append(str(path))

    def created_dir(self, path):
        self._seen.add(str(path))
        self.manifest["created"].append(str(path))

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        save_json(self.dir / "manifest.json", self.manifest)


def sync_tree(src, dst, changes, keep=()):
    """Copy src into dst file by file. Skips identical files and, when present, `keep` paths."""
    if not dst.exists():
        shutil.copytree(src, dst)
        changes.created_dir(dst)
        return
    for f in src.rglob("*"):
        rel = f.relative_to(src)
        out = dst / rel
        if f.is_dir():
            out.mkdir(exist_ok=True)
            continue
        if rel.as_posix() in keep and out.exists():
            continue
        if out.exists() and out.stat().st_size == f.stat().st_size and sha256(out) == sha256(f):
            continue
        changes.before_write(out)
        shutil.copy2(f, out)


def parse_xml(path):
    # Windower's Lua config library writes <?xml version="1.1" ?>, which expat refuses.
    text = path.read_text(encoding="utf-8-sig")
    return ET.ElementTree(ET.fromstring(re.sub(r"^<\?xml[^>]*\?>", "", text.lstrip())))


def set_child(parent, tag, value):
    el = parent.find(tag)
    if el is None:
        el = ET.SubElement(parent, tag)
    el.text = str(value)


def configure_windower_settings(p, cfg, changes):
    tree = parse_xml(p.settings)
    profiles = tree.getroot().findall("profile")
    if not profiles:
        die(f"no <profile> in {p.settings}; start Windower once from Lumoria, then close it")
    want = cfg["windower_profile"]
    prof = next((x for x in profiles if x.get("name", "") == want), None)
    if prof is None:
        die(f"no Windower profile named {want!r} in {p.settings} (have: "
            + ", ".join(repr(x.get("name", "")) for x in profiles) + "); set windower_profile in settings.json")
    for tag, value in cfg["display"].items():
        set_child(prof, tag, value)
    autoload = prof.find("autoload")
    if autoload is None:
        autoload = ET.SubElement(prof, "autoload")
    have = {(e.tag, (e.text or "").lower()) for e in autoload}
    for plugin in cfg["autoload_plugins"]:
        if ("plugin", plugin.lower()) not in have:
            ET.SubElement(autoload, "plugin").text = plugin
    ET.indent(tree, "  ")
    new = '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(tree.getroot(), encoding="unicode") + "\n"
    if new != p.settings.read_text(encoding="utf-8-sig"):
        changes.before_write(p.settings)
        p.settings.write_text(new, encoding="utf-8")


def configure_init(p, cfg, changes):
    p.scripts.mkdir(parents=True, exist_ok=True)
    managed = p.scripts / MANAGED_SCRIPT
    body = "\n".join(cfg["init_script"]) + "\n"
    if not managed.exists() or managed.read_text() != body:
        changes.before_write(managed)
        managed.write_text(body)
    init = p.scripts / "init.txt"
    lines = init.read_text().splitlines() if init.exists() else []
    rest = [line for line in lines if line.strip().lower() != EXEC_LINE]
    new = [EXEC_LINE] + rest
    if new != lines:
        changes.before_write(init)
        init.write_text("\n".join(new) + "\n")
    dupes = [line for line in rest if line.strip() in cfg["init_script"]]
    if dupes:
        print(f"  note: init.txt also has {len(dupes)} line(s) the managed script runs: {dupes}")


def configure_xipivot(p, cfg, changes):
    settings = p.addons / "XIPivot" / "data" / "settings.xml"
    overlays = ",".join(cfg["xipivot_overlays"])
    if settings.exists():
        text = settings.read_text()
        if re.search(r"<overlays>.*?</overlays>", text, re.S):
            new = re.sub(r"<overlays>.*?</overlays>", f"<overlays>{overlays}</overlays>", text, flags=re.S)
        elif "<global>" in text:
            new = text.replace("<global>", f"<global>\n        <overlays>{overlays}</overlays>", 1)
        else:
            die(f"{settings} has no <global> section; delete it and re-run configure")
    else:
        settings.parent.mkdir(parents=True, exist_ok=True)
        text = None
        new = f'<?xml version="1.1" ?>\n<settings>\n    <global>\n        <overlays>{overlays}</overlays>\n    </global>\n</settings>\n'
    if new != text:
        changes.before_write(settings)
        settings.write_text(new)


def configure_lumoria(reg, entry, cfg, changes):
    data = load_json(reg, {})
    target = next(e for e in data["prefixes"] if e.get("id") == entry["id"])
    before = json.dumps(target, sort_keys=True)
    for key, value in cfg["lumoria_prefix"].items():
        if isinstance(value, dict):
            if value:
                target.setdefault(key, {}).update(value)
        else:
            target[key] = value
    if json.dumps(target, sort_keys=True) != before:
        changes.before_write(reg)
        save_json(reg, data)


def cmd_configure(args):
    cfg = load_json(SETTINGS, None) or die(f"missing {SETTINGS}")
    assets = BUNDLE / "assets"
    fetched = load_json(assets / ".fetched.json", {})
    missing = [a["id"] for a in load_json(LOCK, {"assets": []})["assets"] if a["id"] not in fetched]
    if missing:
        die(f"assets not fetched yet: {', '.join(missing)} (wait for Syncthing, or run: {sys.argv[0]} fetch)")
    if running := game_running():
        die("close Lumoria and the game first (they rewrite these files):\n  " + "\n  ".join(running))
    reg, entry = pick_prefix(args.prefix)
    if not entry:
        die("no Lumoria prefix yet; create one in Lumoria first (see README)")
    p = Paths(entry)
    if not (p.windower / "Windower.exe").exists():
        die(f"no Windower in {p.windower}; this prefix needs the Windower 4 launcher")
    if not p.settings.exists():
        die("Windower has not run yet; start it once from Lumoria, then close it and re-run configure")

    changes = Changes()
    print(f"prefix {entry['id']} at {p.root}")
    for name in sorted(d.name for d in (assets / "addons").iterdir() if d.is_dir()):
        print(f"  addon    {name}")
        sync_tree(assets / "addons" / name, p.addons / name, changes, keep=("data/settings.xml",))
    # Windower's launcher normally installs libs; only fill in files it has not.
    for f in (assets / "libs").rglob("*"):
        out = p.addons / "libs" / f.relative_to(assets / "libs")
        if f.is_file() and not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            changes.before_write(out)
            shutil.copy2(f, out)
    for name in cfg["xipivot_overlays"]:
        src = assets / "overlays" / name
        if not src.is_dir():
            die(f"overlay {name} is listed in settings.json but not in assets/overlays")
        print(f"  overlay  {name}")
        sync_tree(src, p.addons / "XIPivot" / "data" / "DATs" / name, changes)
    configure_xipivot(p, cfg, changes)
    configure_windower_settings(p, cfg, changes)
    configure_init(p, cfg, changes)
    configure_lumoria(reg, entry, cfg, changes)
    n_back, n_new = len(changes.manifest["backed_up"]), len(changes.manifest["created"])
    if not n_back and not n_new:
        print("done: already configured, nothing changed")
        return
    changes.save()
    print(f"done: {n_back} file(s) backed up and changed, {n_new} new path(s); backup in {changes.dir}")


def cmd_restore(args):
    """Undo every configure run, newest first, back to the state before the first one."""
    backups = sorted(d for d in (STATE / "backups").glob("*") if (d / "manifest.json").exists()
                     and not d.name.endswith("-restored"))
    if not backups:
        die("nothing to restore")
    if running := game_running():
        die("close Lumoria and the game first:\n  " + "\n  ".join(running))
    for d in reversed(backups):
        man = load_json(d / "manifest.json", {})
        for path in man["backed_up"]:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / "files" / Path(path).relative_to("/"), path)
        for path in reversed(man["created"]):
            p = Path(path)
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
        d.rename(d.with_name(d.name + "-restored"))
        print(f"undid configure of {man['time']}: restored {len(man['backed_up'])} file(s), "
              f"removed {len(man['created'])} path(s)")


def cmd_bootstrap(args):
    if lumoria_installed():
        print("Lumoria is already installed")
    else:
        run(["flatpak", "install", "--user", "-y", "flathub", APP_ID])
    print("\nNext, in Lumoria (README step 2): create a prefix (region US, launcher Windower 4,\n"
          "runner GE-Proton, default location), sign in to PlayOnline and update to character\n"
          f"select, start Windower once, close everything, then run: {sys.argv[0]} configure")


def cmd_status(args):
    def line(ok, text):
        print(f"[{'x' if ok else ' '}] {text}")

    fetched = load_json(BUNDLE / "assets" / ".fetched.json", {})
    ids = [a["id"] for a in load_json(LOCK, {"assets": []})["assets"]]
    line(all(i in fetched for i in ids), f"bundle assets fetched ({sum(i in fetched for i in ids)}/{len(ids)})")
    line(lumoria_installed(), "Lumoria installed (bootstrap)")
    reg, entry = pick_prefix(args.prefix)
    line(entry is not None, "Lumoria prefix created" + (f": {entry['id']} {entry['path']}" if entry else ""))
    if not entry:
        return
    p = Paths(entry)
    line(p.pol.exists(), "PlayOnline installed")
    line(p.ffxi.exists(), "FINAL FANTASY XI installed")
    line((p.windower / "Windower.exe").exists(), "Windower installed")
    line(p.settings.exists(), "Windower started once (settings.xml exists)")
    init = p.scripts / "init.txt"
    configured = init.exists() and init.read_text().splitlines()[:1] == [EXEC_LINE]
    line(configured, "configure has run")
    if running := game_running():
        print("running now:\n  " + "\n  ".join(running))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download the pinned assets")
    f.add_argument("--dest", help="assets folder (default: assets/ beside this script)")
    f.add_argument("--force", action="store_true", help="download again even if already fetched")
    sub.add_parser("bootstrap", help="install Lumoria (Deck)")
    for name in ("status", "configure", "restore"):
        s = sub.add_parser(name)
        if name != "restore":
            s.add_argument("--prefix", help="Lumoria prefix id, when there is more than one")
    args = ap.parse_args()
    {"fetch": cmd_fetch, "bootstrap": cmd_bootstrap, "status": cmd_status,
     "configure": cmd_configure, "restore": cmd_restore}[args.cmd](args)


if __name__ == "__main__":
    main()
