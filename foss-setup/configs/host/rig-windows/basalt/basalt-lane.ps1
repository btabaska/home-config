# rig-win-16: llama-swap's launcher for a Basalt-Ampere lane.
#   basalt-lane.ps1 <min free RAM GiB> <basalt serve args...>
# Waits (up to 120 s) until Windows reports that much RAM available, then runs basalt serve in the
# foreground. Why: when a request swaps Strata out, llama-swap starts the next lane as soon as the
# Strata shim returns, but Strata gives back its ~50 GB of pinned experts a few seconds later, and
# Basalt sizes its RAM tier once at start (2026-12-22: "RAM ran out loading (980 MiB free)").
# The stop is taskkill /T on this process, which also ends basalt.exe and its Python server child.
$minGiB = [double]$args[0]
$rest = $args[1..($args.Count - 1)]
$deadline = (Get-Date).AddSeconds(120)
while ((Get-Date) -lt $deadline) {
    $free = (Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue / 1024
    if ($free -ge $minGiB) { break }
    Start-Sleep -Milliseconds 500
}
& 'C:\llm\basalt\rel\basalt-v0.10.0-ampere.1-windows-x64\bin\basalt.exe' serve @rest
exit $LASTEXITCODE
