# rig-win-16: download the 5-way bake-off models (Basalt-Ampere packs + llama.cpp GGUFs) listed in
# bakeoff-models.json and check every file's sha256 (the Hugging Face LFS oid). Revisions are
# pinned in the URLs; resumable (curl -C -); a re-run skips files with a matching .sha256-ok.
# Two workers (A = Basalt packs, B = GGUFs) run as separate one-shot scheduled tasks so the
# downloads outlive the ssh session. Log: C:\llm\basalt\logs\fetch-<worker>.log
# -Manifest picks another list in this folder (glimmer-u-models.json = the uncensored Glimmer candidates).
param([Parameter(Mandatory)][string]$Worker, [string]$Manifest = "bakeoff-models.json")
$ErrorActionPreference = "Stop"
$logDir = "C:\llm\basalt\logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir "fetch-$Worker.log"
function Log($m) { "$(Get-Date -Format s) $m" | Add-Content -LiteralPath $log }

$list = Get-Content -Raw (Join-Path $PSScriptRoot $Manifest) | ConvertFrom-Json
Log "start worker $Worker"
foreach ($f in ($list | Where-Object { $_.worker -eq $Worker })) {
    $path = $f.out -replace '/', '\'
    New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
    $ok = "$path.sha256-ok"
    if ((Test-Path -LiteralPath $ok) -and (Get-Content -LiteralPath $ok) -eq $f.sha) { Log "have  $path"; continue }
    Log "fetch $path ($([math]::Round($f.size/1GB,1)) GiB)"
    $tries = 0
    do {
        $tries++
        & curl.exe -sS -L --fail --retry 10 --retry-all-errors --speed-limit 1000000 --speed-time 120 -C - -o $path $f.url
        $rc = $LASTEXITCODE
        if ($rc -ne 0) { Log "curl rc=$rc try $tries $path"; Start-Sleep 30 }
    } while ($rc -ne 0 -and $tries -lt 20)
    if ($rc -ne 0) { Log "FAIL  $path"; continue }
    if (-not $f.sha) {
        # small non-LFS files (params.json, the index) carry no oid: check the size only
        if ((Get-Item -LiteralPath $path).Length -ne $f.size) { Log "SIZE MISMATCH $path"; continue }
        Set-Content -LiteralPath $ok -Value "size-only" -NoNewline; Log "ok    $path (size only)"; continue
    }
    $got = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $f.sha) {
        # hash twice before calling it bad: on 2026-12-22 one 81.6 GiB pack hashed wrong once and right
        # on the re-read (a transient read/compute error on this non-ECC box, not a bad download)
        $got2 = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
        Log "sha differs on first hash ($got), second hash $got2"
        $got = $got2
    }
    if ($got -ne $f.sha) { Log "SHA MISMATCH $path got $got"; Rename-Item -LiteralPath $path "$path.bad"; continue }
    Set-Content -LiteralPath $ok -Value $f.sha -NoNewline
    Log "ok    $path"
}
Log "done worker $Worker"
