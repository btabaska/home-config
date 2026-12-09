# rig-win-07: download the q4u lane into C:\llm\models\q4u and check every file's sha256.
# tanarchy/Qwen4-35B-A3B-Uncensored-GSQ-RCO-GGUF IQ3_XXS (shard 1, the model) plus, from
# ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF, the BF16 n-gram table and the vision projector.
# The n-gram table is the build's second file: it is saved straight under the shard-2 name,
# so no symlink is needed. Revisions are pinned; resumable (curl -C -). Re-run is a no-op.
$ErrorActionPreference = "Stop"
$dir = "C:\llm\models\q4u"
New-Item -ItemType Directory -Force $dir | Out-Null

$tan = "https://huggingface.co/tanarchy/Qwen4-35B-A3B-Uncensored-GSQ-RCO-GGUF/resolve/26df5ebf9e55cadc171426085f9344b3d7e6939d"
$ista = "https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/resolve/5ad37d0645bfce69cab202c1077fad1243e25bed"
$files = @(
    @{ url = "$tan/Qwen4-35B-A3B-Uncensored-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf"
       out = "Qwen4-35B-A3B-Uncensored-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf"
       sha = "5f8f7c042ba06625c710f8562945a04e83de39103c0b16a5b46d7c769454dbe2" },
    @{ url = "$ista/ngram/Qwen4-35B-A3B-ngram-BF16.gguf"
       out = "Qwen4-35B-A3B-Uncensored-GSQ-RCO-IQ3_XXS-00002-of-00002.gguf"
       sha = "7acac59cc1bc60d702b85cb99bee81f9912a011b91e6051f836af5d45f70ad49" },
    @{ url = "$ista/mmproj-Qwen4-35B-A3B-BF16.gguf"
       out = "mmproj-Qwen4-35B-A3B-BF16.gguf"
       sha = "93d26db1c905ea7fe0635cd85ff7622c477b94dc5d6fbe3f9926a14ad123d69a" }
)

foreach ($f in $files) {
    $path = Join-Path $dir $f.out
    $ok = "$path.sha256-ok"
    if ((Test-Path -LiteralPath $ok) -and (Get-Content -LiteralPath $ok) -eq $f.sha) { "have  $($f.out)"; continue }
    "fetch $($f.out)"
    & curl.exe -sS -L --fail --retry 5 --retry-all-errors -C - -o $path $f.url
    if ($LASTEXITCODE -ne 0) { throw "curl failed ($LASTEXITCODE): $($f.out)" }
    $got = (Get-FileHash $path -Algorithm SHA256).Hash.ToLower()
    if ($got -ne $f.sha) { Remove-Item $path; throw "sha256 mismatch: $($f.out) got $got" }
    Set-Content -LiteralPath $ok -Value $f.sha -NoNewline
    "ok    $($f.out)"
}
"q4u files ready in $dir"
