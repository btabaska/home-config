# rig-win-01: first-boot bootstrap for the rig's Windows 11 mode (dual-boot with CachyOS).
# Run ONCE at the rig's console in an elevated PowerShell ("Terminal (Admin)"):
#
#   irm http://<mac-ip>:8765/bootstrap-ssh.ps1 | iex        # served from the Mac, or paste it
#
# What it does (idempotent, safe to re-run):
#   1. installs + enables the Windows OpenSSH server (auto-start);
#   2. authorizes the Mac's fleet key (homelab-maint) for this account, in both places
#      Windows reads (administrators_authorized_keys for admin accounts, ~/.ssh otherwise);
#   3. key-only auth, PowerShell as the login shell;
#   4. firewall: sshd + ping answer the LAN (192.168.10.0/24) and the tailnet only;
#   5. 24/7 power: never sleep/hibernate on AC, hibernation + Fast Startup off (Fast Startup
#      leaves NTFS half-mounted and the RTC/NIC in odd states across a dual-boot);
#   6. prints the facts the Mac needs (user, ssh line, GPU, disks, WSL).
# It holds no secrets: the key below is a PUBLIC key.
$ErrorActionPreference = 'Stop'

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this from an elevated PowerShell (Terminal (Admin)).'
}

$PubKey = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEVdm8NGyhLPzPLN8HI0xphHrJrbzJpX2UjuOYfzddPh homelab-maint'
$Allowed = @('192.168.10.0/24', '100.64.0.0/10')   # LAN + tailnet (CGNAT range)

# 1. OpenSSH server. The first start generates host keys and sshd_config.
$cap = Get-WindowsCapability -Online -Name 'OpenSSH.Server*' | Select-Object -First 1
if ($cap.State -ne 'Installed') {
    Write-Host "installing $($cap.Name) (can take a few minutes)"
    Add-WindowsCapability -Online -Name $cap.Name | Out-Null
}
Set-Service -Name sshd -StartupType Automatic
Start-Service sshd

# 2. The key. Members of Administrators only ever read administrators_authorized_keys, and
#    sshd ignores that file unless only Administrators + SYSTEM can touch it.
function Add-KeyLine([string]$Path) {
    $dir = Split-Path $Path
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $lines = @(if (Test-Path $Path) { Get-Content $Path })
    if ($lines -notcontains $PubKey) { Add-Content -Path $Path -Value $PubKey -Encoding ascii }
}
$adminKeys = Join-Path $env:ProgramData 'ssh\administrators_authorized_keys'
Add-KeyLine $adminKeys
icacls $adminKeys /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null
Add-KeyLine (Join-Path $env:USERPROFILE '.ssh\authorized_keys')

# 3. Key-only, PowerShell login shell. Edits go above the trailing "Match Group
#    administrators" block (a directive after a Match applies only inside it).
$cfg = Join-Path $env:ProgramData 'ssh\sshd_config'
$text = Get-Content $cfg -Raw
$text = $text -replace '(?m)^#?\s*PasswordAuthentication\s+\S+', 'PasswordAuthentication no'
$text = $text -replace '(?m)^#?\s*PubkeyAuthentication\s+\S+', 'PubkeyAuthentication yes'
Set-Content -Path $cfg -Value $text -Encoding ascii -NoNewline
New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -PropertyType String -Force `
    -Value "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" | Out-Null
Restart-Service sshd

# 4. Firewall. The wired LAN as Private (it defaults to Public on a fresh install), sshd scoped
#    to LAN + tailnet, and ping from the same ranges (the fleet's reachability probes use it).
Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -ne 'Disconnected' } |
    Set-NetConnectionProfile -NetworkCategory Private
$ssh = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
if (-not $ssh) {
    $ssh = New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' `
        -Direction Inbound -Protocol TCP -LocalPort 22 -Action Allow
}
$ssh | Set-NetFirewallRule -Enabled True -Profile Any -RemoteAddress $Allowed
if (-not (Get-NetFirewallRule -Name 'rig-icmp4-echo' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'rig-icmp4-echo' -DisplayName 'rig: ping from LAN/tailnet' `
        -Direction Inbound -Protocol ICMPv4 -IcmpType 8 -Action Allow -Profile Any `
        -RemoteAddress $Allowed | Out-Null
}

# 5. 24/7 like the CachyOS side (suspend is masked there).
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /hibernate off
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' `
    -Name HiberbootEnabled -Value 0 -Type DWord

# 6. Report.
$ip = (Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -like '192.168.10.*' } | Select-Object -First 1).IPAddress
Write-Host "`n==== rig Windows bootstrap done ===="
Write-Host "account : $env:USERDOMAIN\$env:USERNAME"
Write-Host "ssh line: ssh $env:USERNAME@$ip"
Write-Host "build   : $((Get-CimInstance Win32_OperatingSystem).Caption) $((Get-CimInstance Win32_OperatingSystem).BuildNumber)"
try { nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader } catch { Write-Host 'nvidia-smi: not found' }
Get-Volume | Where-Object DriveLetter |
    Format-Table DriveLetter, FileSystemLabel, FileSystem,
        @{n='SizeGB';e={[math]::Round($_.Size/1GB)}}, @{n='FreeGB';e={[math]::Round($_.SizeRemaining/1GB)}} -AutoSize
try { wsl --status } catch { Write-Host 'wsl: not installed' }
