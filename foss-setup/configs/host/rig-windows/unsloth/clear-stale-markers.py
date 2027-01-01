# rig-win-18: clears Studio's "download cancelled" markers for models whose files are all on disk.
# A Studio download cut off by a lane eviction leaves a marker under studio\cache\hub-state\cancelled; once
# fetch.ps1 (hf.exe) finishes the files, the marker still makes every picker treat the model as partial and
# hide it. Runs with Studio's own venv (reads its manifests), CPU only; markers are copied to backup first.
# Dry run by default; --apply clears. Live copy: C:\llm\unsloth\clear-stale-markers.py.
import os
import shutil
import sys
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["UNSLOTH_STUDIO_HOME"] = r"C:\llm\unsloth\studio"
os.chdir(r"C:\llm\unsloth")
sys.path.insert(0, r"C:\llm\unsloth\studio\unsloth_studio\Lib\site-packages\studio\backend")
from hub.utils import download_manifest as dm  # noqa: E402
from hub.utils import inventory_scan as inv  # noqa: E402

HUB = Path(os.path.expanduser(r"~\.cache\huggingface\hub"))
BACKUP = Path(r"C:\llm\unsloth\backup\hub-state-cancelled")
apply = "--apply" in sys.argv

for repo_dir in sorted(HUB.glob("models--*")):
    repo = repo_dir.name[len("models--"):].replace("--", "/", 1)
    hub_cache = inv._hub_cache_for_repo_dir(repo_dir)
    snap = inv.resolve_snapshot_dir_for_scan("model", repo, repo_dir)
    for variant, marker in [(None, None), *dm.iter_variant_markers("model", repo, hub_cache = hub_cache)]:
        if not dm.has_cancel_marker("model", repo, variant, hub_cache = hub_cache):
            continue
        manifest = dm.read_manifest("model", repo, variant, hub_cache = hub_cache)
        if manifest is None or snap is None:
            print("KEEP no manifest", repo, variant)
            continue
        short = [f.path for f in manifest.expected_files
                 if f.size is not None and not ((Path(snap) / f.path).is_file()
                                                and (Path(snap) / f.path).stat().st_size == f.size)]
        if short:
            print("KEEP incomplete", repo, variant, short[:3])
            continue
        gib = sum(f.size or 0 for f in manifest.expected_files) / 2**30
        print(f"STALE {repo} {variant} {len(manifest.expected_files)} files {gib:.1f} GiB all on disk")
        if apply:
            if marker is not None and Path(marker).exists():
                BACKUP.mkdir(parents = True, exist_ok = True)
                shutil.copy2(marker, BACKUP / Path(marker).name)
            dm.clear_cancel_marker("model", repo, variant, hub_cache = hub_cache)
            print("  cleared" if not dm.has_cancel_marker("model", repo, variant, hub_cache = hub_cache) else "  STILL MARKED")
