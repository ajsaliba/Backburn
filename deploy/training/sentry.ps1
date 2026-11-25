# Train under SENTRY (D228): the same run as train.cmd, but the admin PCs see it and can pause / resume / stop it.
#
#   sentry.cmd -Hub 192.168.1.20 -Seed 0                   admin PC by its IP (WATCHTOWER prints the IPs to use)
#   sentry.cmd -Hub 192.168.1.20,192.168.1.21 -Seed 1      several admin PCs, comma-separated
#   sentry.cmd -Hub 192.168.1.20 -Watch                    only report the newest run (started without SENTRY)
#
# SENTRY starts train.ps1 (keep-awake, log, results zip) as its child and prints everything it prints, plus a line
# for each admin command. Needs the fleet token: the .fleet-token file from the admin PC in this folder, or the
# WILDFIRE_FLEET_TOKEN environment variable. Ctrl+C here stops the training, as in train.cmd.
param(
    [Parameter(Mandatory = $true)][string]$Hub,
    [int]$Seed = 0,
    [string]$Name = "commander",
    [string]$PcName = $env:COMPUTERNAME,
    [switch]$Watch
)
$ErrorActionPreference = "Stop"
$Root = if (Test-Path (Join-Path $PSScriptRoot "pyproject.toml")) { $PSScriptRoot } else { (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path }
Set-Location $Root
$env:Path = "$(Join-Path $env:USERPROFILE '.local\bin');$env:Path"
$env:PYTHONUTF8 = "1"
if (-not (Get-Command uv -ErrorAction SilentlyContinue) -or -not (Test-Path ".venv")) {
    Write-Host "Not installed yet: run install.cmd first." -ForegroundColor Red; exit 1
}
if (-not $env:WILDFIRE_FLEET_TOKEN -and -not (Test-Path ".fleet-token")) {
    Write-Host "No fleet token: copy .fleet-token from the admin PC into $Root" -ForegroundColor Red; exit 2
}

$sentryArgs = @("-m", "src.fleet.sentry", "--name", $PcName)
foreach ($h in ($Hub -split ",")) { if ($h.Trim()) { $sentryArgs += @("--hub", $h.Trim()) } }
if ($Watch) {
    $sentryArgs += "--watch"
} else {
    $train = Join-Path $PSScriptRoot "train.ps1"
    $sentryArgs += @("--", "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $train, "-Seed", "$Seed", "-Name", $Name)
}
Write-Host "SENTRY: this PC is '$PcName'; admin PCs: $Hub" -ForegroundColor Cyan
& uv run --no-sync python @sentryArgs
exit $LASTEXITCODE
