"""rig-win-16: sha256 one downloaded model file against bakeoff-models.json and write its
.sha256-ok marker. PowerShell 5.1's Get-FileHash ran at ~20 MB/s on the 242 GiB DeepSeek pack;
hashlib (OpenSSL, SHA-NI on the 12700K) with 64 MiB reads is ~50x faster.
  python hash-verify.py <out path as in the manifest>"""
import hashlib, json, os, sys, time
man = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bakeoff-models.json")))
want = sys.argv[1].replace("\\", "/")
f = next(m for m in man if m["out"] == want)
h = hashlib.sha256(); t = time.time()
with open(want, "rb", buffering=0) as fh:
    while chunk := fh.read(64 << 20):
        h.update(chunk)
got = h.hexdigest()
log = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} hash-verify {want} {'ok' if got == f['sha'] else 'MISMATCH ' + got} ({time.time() - t:.0f} s)"
print(log)
with open(r"C:\llm\basalt\logs\hash-verify.log", "a") as lg: lg.write(log + "\n")
if got == f["sha"]:
    open(want + ".sha256-ok", "w").write(got)
