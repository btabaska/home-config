# rig-win-07: native runtimes for the Windows-mode model lanes, digest-checked.
#   C:\llm\llama\llama.cpp\<build>   llama.cpp CUDA 13.5 build + its cudart DLLs (Qwen4 needs >= the
#                                    ggml-org/llama.cpp#33626 merge, 2026-12-03)
#   C:\llm\llama\llama-swap\<ver>    llama-swap for Windows (runs native so it can start llama-server.exe)
# Bump: change the versions + digests (gh release view <tag> --json assets), re-run, then point
# llama-swap.yaml and the rig-llama-swap task at the new dirs.
$ErrorActionPreference = "Stop"
$root = "C:\llm\llama"
$dl = "$root\downloads"
New-Item -ItemType Directory -Force $dl | Out-Null

$llama = "b13083"
$swap = "280"
$pkgs = @(
    @{ url = "https://github.com/ggml-org/llama.cpp/releases/download/$llama/llama-$llama-bin-win-cuda-13.5-x64.zip"
       sha = "4e3e1c82c8f9ff1ee37ed28a08c266b671462c4343e9c994b8b27363797474dc"; to = "$root\llama.cpp\$llama" },
    @{ url = "https://github.com/ggml-org/llama.cpp/releases/download/$llama/cudart-llama-bin-win-cuda-13.5-x64.zip"
       sha = "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba"; to = "$root\llama.cpp\$llama" },
    @{ url = "https://github.com/mostlygeek/llama-swap/releases/download/v$swap/llama-swap_$($swap)_windows_amd64.zip"
       sha = "1ae52ba9677996de6397e32adafaaf4eaad7e114730f461bf06997ab2cef8b2c"; to = "$root\llama-swap\$swap" }
)

foreach ($p in $pkgs) {
    $zip = Join-Path $dl ($p.url -split "/")[-1]
    if (-not (Test-Path $zip) -or (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne $p.sha) {
        "fetch $zip"
        & curl.exe -sS -L --fail --retry 5 -o $zip $p.url
        if ($LASTEXITCODE -ne 0) { throw "curl failed ($LASTEXITCODE): $zip" }
        $got = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
        if ($got -ne $p.sha) { Remove-Item $zip; throw "sha256 mismatch: $zip got $got" }
    }
    New-Item -ItemType Directory -Force $p.to | Out-Null
    Expand-Archive -Force $zip $p.to
    "ok    $zip -> $($p.to)"
}
cmd /c "$root\llama.cpp\$llama\llama-server.exe --version 2>&1"
cmd /c "$root\llama-swap\$swap\llama-swap.exe --version 2>&1"
