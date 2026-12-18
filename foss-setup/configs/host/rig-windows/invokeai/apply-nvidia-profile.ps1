# rig-win-11: import invokeai-nvidia-profile.xml into the NVIDIA driver profile store (headless, via
# NVIDIA Profile Inspector -silentImport), then read the store back with -exportCustomized to prove
# it stuck. Idempotent. Undo: open Profile Inspector, delete profile "InvokeAI (rig-win-11)".
# Tool: Orbmu2k/nvidiaProfileInspector v3.0.2.1 (2026-07-05), zip sha256 88dcf351…bb40.
$ErrorActionPreference = 'Stop'
$npi = 'C:\llm\tools\nvidiaProfileInspector\3.0.2.1'
$zip = "$npi\nvidiaProfileInspector.zip"
if (-not (Test-Path "$npi\nvidiaProfileInspector.exe")) {
    New-Item -ItemType Directory -Force $npi | Out-Null
    & curl.exe -sS -L --fail -o $zip 'https://github.com/Orbmu2k/nvidiaProfileInspector/releases/download/v3.0.2.1/nvidiaProfileInspector.zip'
    if ((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower() -ne '88dcf3514111e8de630688467c03c36d8c2a8ad9ebc8073f27c069f82b75bb40') { throw 'sha mismatch' }
    Expand-Archive -Force $zip $npi
}
# .nip must be UTF-16, as Profile Inspector writes it.
$nip = 'C:\llm\tools\nvidiaProfileInspector\invokeai.nip'
Get-Content -Raw 'C:\llm\invokeai\invokeai-nvidia-profile.xml' | Set-Content -Encoding Unicode $nip
Start-Process -FilePath "$npi\nvidiaProfileInspector.exe" -ArgumentList '-silentImport', "`"$nip`"" -Wait -WindowStyle Hidden

Get-ChildItem "$npi\CustomProfiles_*.nip" | Where-Object { $_.LastWriteTime -gt (Get-Date).AddMinutes(-2) } | Remove-Item
Push-Location $npi
Start-Process -FilePath "$npi\nvidiaProfileInspector.exe" -ArgumentList '-exportCustomized' -Wait -WindowStyle Hidden
Pop-Location
$exp = Get-ChildItem "$npi\CustomProfiles_*.nip" | Sort-Object LastWriteTime | Select-Object -Last 1
[xml]$x = Get-Content -Raw $exp.FullName
$p = $x.ArrayOfProfile.Profile | Where-Object { $_.ProfileName -eq 'InvokeAI (rig-win-11)' }
if (-not $p) { throw "profile not in the driver store after import (export $($exp.Name))" }
$s = $p.Settings.ProfileSetting | Where-Object { $_.SettingID -eq '283962569' }
"profile: $($p.ProfileName)"
"apps:    $($p.Executeables.string -join ' | ')"
"setting: CUDA - Sysmem Fallback Policy = $($s.SettingValue) (1 = Prefer no sysmem fallback)"
