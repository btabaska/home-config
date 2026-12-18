# rig-win-12: training-mode gate for ai-toolkit jobs. Installed as
# C:\llm\ai-toolkit\.venv\Lib\site-packages\sitecustomize.py (install-ai-toolkit.ps1 copies it from
# C:\llm\ai-toolkit-rig). Python imports sitecustomize at interpreter start, before the script runs.
# The UI launches every training job as `.venv\Scripts\pythonw.exe run.py <config>`; for that, and
# only that, we enter training mode BEFORE run.py touches the GPU: llama-swap lanes unloaded
# (InvokeAI gets its in-progress grace), llama-swap stopped, transcode worker paused, VRAM free.
# Leaving: atexit here, plus the \rig\rig-training-reconcile watchdog for crashes/kills.
# Every other python in this venv (UI helpers, captioning) is untouched.
import os
import sys

_PS = r"C:\llm\ai-toolkit-rig\training-mode.ps1"
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW: jobs run under pythonw, keep powershell hidden too


def _mode(action, timeout):
    import subprocess
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", _PS, action, str(os.getpid())],
        capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW)


def _gate():
    script = os.path.basename(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    if script.lower() != "run.py" or os.environ.get("AITK_TRAINING_MODE_GATE") == "off":
        return
    if os.environ.get("AITK_TRAINING_MODE_GATE") == "dry-run":  # test hook: prove detection, touch nothing
        sys.stderr.write(f"[training-mode] DRY-RUN: would enter training mode for pid {os.getpid()}\n")
        return
    r = _mode("enter", 900)
    sys.stderr.write(f"[training-mode] enter (exit {r.returncode}): {r.stdout.strip()[-400:]}\n")
    if r.returncode != 0:
        sys.stderr.write("[training-mode] the GPU could not be freed for training — job aborted "
                         f"(the AI lanes were restored). {r.stderr.strip()[-400:]}\n")
        raise SystemExit(3)
    import atexit
    atexit.register(lambda: _mode("leave", 300))


try:
    _gate()
except SystemExit:
    raise
except Exception as e:  # never start a job on an unknown GPU state
    sys.stderr.write(f"[training-mode] gate error, job aborted: {e!r}\n")
    raise SystemExit(3)
