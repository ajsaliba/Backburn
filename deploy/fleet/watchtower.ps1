# WATCHTOWER on an admin PC (D228): watch the training PCs and send them commands. Run it through watchtower.cmd.
#
#   watchtower.cmd --new-token     once: create .fleet-token, then copy it to every training PC's package folder
#   watchtower.cmd                 run the hub, then open http://127.0.0.1:8791 (LOOKOUT)
#
# First run on this PC: builds LOOKOUT (fleet-ui/, needs Node.js) and asks Windows to let the training PCs in on
# TCP 8790 (one "Yes" in the administrator prompt; skipped once the rule exists).
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
$env:PYTHONUTF8 = "1"
if ($args -contains "--new-token") { & uv run --no-sync python -m src.fleet.watchtower @args; exit $LASTEXITCODE }

if (-not (Test-Path "fleet-ui\dist\index.html")) {
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        Write-Host "Building LOOKOUT (first run)..." -ForegroundColor Cyan
        Push-Location fleet-ui
        npm ci --no-fund --no-audit
        npm run build
        Pop-Location
    } else {
        Write-Host "Node.js not found: the hub runs, but LOOKOUT shows a placeholder until fleet-ui is built." -ForegroundColor Yellow
    }
}
$port = 8790  # configs/fleet.yaml link.port
if (-not (Get-NetFirewallRule -DisplayName "Wildfire WATCHTOWER" -ErrorAction SilentlyContinue)) {
    Write-Host "Letting the training PCs in on TCP $port (Windows firewall, administrator prompt)..." -ForegroundColor Cyan
    $cmd = "New-NetFirewallRule -DisplayName 'Wildfire WATCHTOWER' -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow -Profile Private,Domain"
    try {
        Start-Process powershell -Verb RunAs -Wait -ArgumentList @("-NoProfile", "-Command", $cmd)
    } catch {
        Write-Host "Firewall rule not added ($_). Training PCs may not reach this PC." -ForegroundColor Yellow
    }
}
& uv run --no-sync python -m src.fleet.watchtower @args
exit $LASTEXITCODE
