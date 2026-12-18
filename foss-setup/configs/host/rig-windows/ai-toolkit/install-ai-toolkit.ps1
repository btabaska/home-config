# rig-win-12: ai-toolkit (ostris) LoRA trainer + its web UI in the rig's Windows mode, native. Idempotent.
# Manual install, NOT the "AI Toolkit Manager" (it pipes a remote installer to iex and auto-updates
# from main on every launch). Everything is pinned:
#   C:\llm\ai-toolkit                git clone @ $commit (code; .venv + ui\ build live inside it)
#   C:\llm\ai-toolkit\.venv          uv venv, CPython 3.12, torch 2.13.0 cu130 (README pin) + requirements.txt
#   C:\llm\ai-toolkit-rig\tools      uv + Node (digest-checked), uv-managed CPython
#   C:\llm\ai-toolkit-rig\hf-cache   HF_HOME for base models (fetch-base-models.ps1)
# Rig glue (training mode, serve script, sitecustomize gate) lives in C:\llm\ai-toolkit-rig so a
# `git checkout` of the clone never touches it. Bump: change $commit (+ torch pins from the README at
# that commit), re-run, then restart task \rig\rig-ai-toolkit.
$ErrorActionPreference = 'Stop'
$base = 'C:\llm\ai-toolkit'
$rig = 'C:\llm\ai-toolkit-rig'
$commit = 'e811eda3e4ab1684542eafc63ad3648d8dc532d9'   # main @ 2026-12-01
$uv = '0.13.11'; $uvSha = 'a3d41202a941be98284f1bd00dd469e9a2450e2207885b1db85b8680ba843b8b'
$node = 'v26.14.0'; $nodeSha = '3a86e25cddbf8d669289f91130c59ba6b0d4a0f4726a5a1d85f26ea50806920c'

function Fetch($url, $out, $sha) {
    if (-not (Test-Path $out) -or (Get-FileHash $out -Algorithm SHA256).Hash.ToLower() -ne $sha) {
        & curl.exe -sS -L --fail --retry 5 -o $out $url
        if ($LASTEXITCODE -ne 0) { throw "curl failed: $url" }
        $got = (Get-FileHash $out -Algorithm SHA256).Hash.ToLower()
        if ($got -ne $sha) { Remove-Item $out; throw "sha256 mismatch: $out got $got" }
    }
}
New-Item -ItemType Directory -Force "$rig\downloads", "$rig\tools", "$rig\hf-cache", "$rig\state", "$rig\logs" | Out-Null

# code @ pin
if (-not (Test-Path "$base\.git")) { git clone --quiet https://github.com/ostris/ai-toolkit.git $base }
git -C $base fetch --quiet origin
git -C $base -c advice.detachedHead=false checkout --quiet $commit
if ($LASTEXITCODE -ne 0) { throw "checkout $commit failed" }
"ai-toolkit @ $(git -C $base rev-parse --short HEAD)"
# A fresh clone has no datasets\ or output\; the UI's create-dataset route makes only the leaf
# folder, so the first "New dataset" 500s without these (found by acceptance-test.py).
New-Item -ItemType Directory -Force "$base\datasets", "$base\output" | Out-Null

# uv + Python venv
Fetch "https://github.com/astral-sh/uv/releases/download/$uv/uv-x86_64-pc-windows-msvc.zip" "$rig\downloads\uv-$uv.zip" $uvSha
Expand-Archive -Force "$rig\downloads\uv-$uv.zip" "$rig\tools\uv\$uv"
$uvExe = "$rig\tools\uv\$uv\uv.exe"
$env:UV_PYTHON_INSTALL_DIR = "$rig\tools\python"
$env:UV_CACHE_DIR = "$rig\tools\uv-cache"
if (-not (Test-Path "$base\.venv\Scripts\python.exe")) {
    & $uvExe venv --python 3.12 --python-preference only-managed "$base\.venv"
    if ($LASTEXITCODE -ne 0) { throw 'uv venv failed' }
}
$py = "$base\.venv\Scripts\python.exe"
$idx = @('--index', 'https://download.pytorch.org/whl/cu130', '--index-strategy', 'unsafe-best-match')
& $uvExe pip install --python $py torch==2.13.0 torchvision==0.28.0 torchaudio==2.11.0 @idx
if ($LASTEXITCODE -ne 0) { throw 'torch install failed' }
& $uvExe pip install --python $py -r "$base\requirements.txt" @idx
if ($LASTEXITCODE -ne 0) { throw 'requirements install failed' }

# the training-mode gate (runs at interpreter start for every python in this venv; acts only for run.py)
Copy-Item -Force "$rig\sitecustomize.py" "$base\.venv\Lib\site-packages\sitecustomize.py"

# Node + UI build
Fetch "https://nodejs.org/dist/$node/node-$node-win-x64.zip" "$rig\downloads\node-$node.zip" $nodeSha
if (-not (Test-Path "$rig\tools\node-$node-win-x64\node.exe")) { Expand-Archive -Force "$rig\downloads\node-$node.zip" "$rig\tools" }
$env:PATH = "$rig\tools\node-$node-win-x64;$env:PATH"
Push-Location "$base\ui"
try {
    & npm ci --no-audit --no-fund --loglevel=error
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
    & npx prisma generate; if ($LASTEXITCODE -ne 0) { throw 'prisma generate failed' }
    & npx prisma db push; if ($LASTEXITCODE -ne 0) { throw 'prisma db push failed' }
    & npm run build; if ($LASTEXITCODE -ne 0) { throw 'ui build failed' }
} finally { Pop-Location }

& $py -c "import torch, diffusers; print('torch', torch.__version__, 'cuda', torch.version.cuda, torch.cuda.is_available(), 'diffusers', diffusers.__version__)"
& "$rig\tools\node-$node-win-x64\node.exe" --version
