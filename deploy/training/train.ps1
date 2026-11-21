# Run one full training (D211) on a PC set up by install.cmd. Run it through train.cmd.
#
#   train.cmd -Seed 0                 the real run: configs/training.yaml, planned for budget.hours (72 h)
#   train.cmd -Seed 1 -Name chouf     another seed (one per PC), another run-folder name
#
# What it does: keeps Windows awake while training runs (no sleep, display may turn off), writes everything the
# trainer prints to logs\train_seed<N>_<time>.log, and when training ends packs the results (collect.ps1) into
# results\<run>.zip, ready to copy back. The run itself writes experiments\<time>_<name>\ (model.zip, checkpoints,
# TensorBoard, bc.json, stages.json, training_check.json, config + seed + commit).
param(
    [int]$Seed = 0,
    [string]$Name = "commander",
    [switch]$NoKeepAwake
)
$ErrorActionPreference = "Stop"
$Root = if (Test-Path (Join-Path $PSScriptRoot "pyproject.toml")) { $PSScriptRoot } else { (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path }
Set-Location $Root
$env:Path = "$(Join-Path $env:USERPROFILE '.local\bin');$env:Path"
$env:PYTHONUTF8 = "1"
$env:MPLBACKEND = "Agg"
if (-not (Get-Command uv -ErrorAction SilentlyContinue) -or -not (Test-Path ".venv")) {
    Write-Host "Not installed yet: run install.cmd first." -ForegroundColor Red; exit 1
}

$cfg = [IO.File]::ReadAllText((Join-Path $Root "configs\training.yaml"))
$hours = [regex]::Match($cfg, "(?m)^\s*hours:\s*(\S+)").Groups[1].Value
$speed = [regex]::Match($cfg, "(?m)^\s*decisions_per_s:\s*(\S+)").Groups[1].Value
$plan = [math]::Round([double]$hours * 3600 * [double]$speed / 1e6, 2)
New-Item -ItemType Directory -Force "logs" | Out-Null
$log = Join-Path $Root ("logs\train_seed{0}_{1}.log" -f $Seed, (Get-Date -Format "yyyyMMdd-HHmm"))
$started = Get-Date
Write-Host "Training seed $Seed, planned $hours h at $speed decisions/s = $plan M decisions; ends by $($started.AddHours([double]$hours).ToString('ddd dd MMM HH:mm'))"
Write-Host "Log: $log"
Write-Host "Watch it: open a second terminal in this folder and run  tensorboard.cmd  (then http://localhost:6006)"
Write-Host "Do not close this window. Ctrl+C stops the run (no resume: a stopped run starts again from zero)."

if (-not $NoKeepAwake) {
    # ES_CONTINUOUS | ES_SYSTEM_REQUIRED: no sleep while this window's thread lives (no admin needed).
    Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
    [void][Win32.Power]::SetThreadExecutionState([uint32]2147483649)
}
try {
    cmd /c "uv run --no-sync python scripts\train_commander.py --seed $Seed --name $Name 2>&1" |
        ForEach-Object { Write-Host $_; Add-Content -LiteralPath $log -Value $_ -Encoding utf8 }
    $code = $LASTEXITCODE
} finally {
    if (-not $NoKeepAwake) { [void][Win32.Power]::SetThreadExecutionState([uint32]2147483648) }
}
if ($code -ne 0) { Write-Host "Training failed (exit $code); see $log" -ForegroundColor Red; exit $code }

$run = Get-ChildItem experiments -Directory -Filter "*_$Name" | Where-Object { $_.CreationTime -ge $started.AddMinutes(-1) } |
    Sort-Object CreationTime | Select-Object -Last 1
Write-Host ""
Write-Host "Finished after $([math]::Round(((Get-Date) - $started).TotalHours, 1)) h: $($run.FullName)" -ForegroundColor Green
Copy-Item -LiteralPath $log -Destination (Join-Path $run.FullName "train.log")
& (Join-Path $PSScriptRoot "collect.ps1") -Run $run.Name
