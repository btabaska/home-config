# rig-win-11: InvokeAI 7 in the rig's Windows mode, native (not WSL docker). Idempotent.
#   C:\llm\invokeai\uv\<ver>     uv, digest-checked (it brings its own managed CPython 3.12)
#   C:\llm\invokeai\python       uv-managed CPython
#   C:\llm\invokeai\.venv        invokeai[cuda]==7.0.0 (torch 2.13.0+cu130 from the PyTorch index)
#   C:\llm\invokeai\root         INVOKEAI_ROOT: invokeai.yaml, models, outputs, databases
# Bump: change $invoke (+ $uv/$uvSha from `gh release view <tag> -R astral-sh/uv --json assets`),
# re-run, then restart the lane. The InvokeAI DB migration is one-way — back up root\databases first.
$ErrorActionPreference = 'Stop'
$base = 'C:\llm\invokeai'
$uv = '0.13.11'
$uvSha = 'a3d41202a941be98284f1bd00dd469e9a2450e2207885b1db85b8680ba843b8b'
$invoke = '7.0.0'

$env:UV_PYTHON_INSTALL_DIR = "$base\python"
$env:UV_CACHE_DIR = "$base\uv-cache"
New-Item -ItemType Directory -Force "$base\downloads", "$base\root" | Out-Null

$zip = "$base\downloads\uv-$uv-x86_64-pc-windows-msvc.zip"
if (-not (Test-Path $zip) -or (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne $uvSha) {
    & curl.exe -sS -L --fail --retry 5 -o $zip "https://github.com/astral-sh/uv/releases/download/$uv/uv-x86_64-pc-windows-msvc.zip"
    if ($LASTEXITCODE -ne 0) { throw "curl failed ($LASTEXITCODE)" }
    $got = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $uvSha) { Remove-Item $zip; throw "uv sha256 mismatch: $got" }
}
Expand-Archive -Force $zip "$base\uv\$uv"
$uvExe = "$base\uv\$uv\uv.exe"

if (-not (Test-Path "$base\.venv\Scripts\python.exe")) {
    & $uvExe venv --python 3.12 --python-preference only-managed "$base\.venv"
    if ($LASTEXITCODE -ne 0) { throw "uv venv failed" }
}
& $uvExe pip install --python "$base\.venv\Scripts\python.exe" "invokeai[cuda]==$invoke" `
    --index 'https://download.pytorch.org/whl/cu130' --index-strategy unsafe-best-match
if ($LASTEXITCODE -ne 0) { throw "uv pip install failed" }

& "$base\.venv\Scripts\python.exe" -c "import torch, invokeai.version as v; print('invokeai', v.__version__, 'torch', torch.__version__, 'cuda', torch.version.cuda, torch.cuda.is_available())"
