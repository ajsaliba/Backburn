# Set up a fresh Windows PC for training (D211). Run it through install.cmd (double-click or from a terminal).
#
#   install.cmd                      everything: tools, packages, GPU check, verification, speed calibration
#   install.cmd -SkipCalibration     keep budget.decisions_per_s as it is (75) - the run may end early or late
#   install.cmd -AllowCpu            continue without a working NVIDIA GPU (much slower learner)
#
# Steps (each prints what it does; safe to run again, finished steps are quick):
#   1. machine check: Windows 64-bit, CPU threads, RAM, free disk
#   2. NVIDIA driver: PyTorch's cu130 build needs driver >= 580 (CUDA 13.0)
#   3. uv (Astral's Python manager, pinned 0.12.1) into %USERPROFILE%\.local\bin, no admin needed
#   4. Python 3.11 + the exact locked packages (uv.lock): PyTorch CUDA, Stable-Baselines3, sb3-contrib, Numba (~3 GB)
#   5. GPU visible to PyTorch?
#   6. verification: unit tests of the trainer and the simulator + a 2-minute end-to-end smoke training
#   7. speed calibration: a short REAL training run (default 0.5 h) measures decisions/s on THIS machine and writes it
#      into configs/training.yaml budget.decisions_per_s, so the 72-hour plan fits this PC
param(
    [switch]$SkipCalibration,
    [switch]$AllowCpu,
    [double]$CalibrationHours = 0.5
)
$ErrorActionPreference = "Stop"
$UvVersion = "0.12.1"
$MinDriver = 580

# The package root: this script sits in deploy\training (or at the top when copied there).
$Root = if (Test-Path (Join-Path $PSScriptRoot "pyproject.toml")) { $PSScriptRoot } else { (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path }
Set-Location $Root
New-Item -ItemType Directory -Force "logs" | Out-Null
$Report = Join-Path $Root "logs\install_report.txt"
"install $(Get-Date -Format s) in $Root" | Out-File $Report -Encoding utf8

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan; "==> $text" | Out-File $Report -Append -Encoding utf8 }
function Note($text) { Write-Host "    $text"; "    $text" | Out-File $Report -Append -Encoding utf8 }
function Warn($text) { Write-Host "    WARNING: $text" -ForegroundColor Yellow; "    WARNING: $text" | Out-File $Report -Append -Encoding utf8 }
function Fail($text) { Write-Host "    STOPPED: $text" -ForegroundColor Red; "    STOPPED: $text" | Out-File $Report -Append -Encoding utf8; exit 1 }
# Run a native command through cmd so its stderr does not turn into PowerShell errors; stop if it fails.
function Run($cmdline) {
    Write-Host "    > $cmdline" -ForegroundColor DarkGray
    cmd /c "$cmdline 2>&1" | ForEach-Object { Write-Host "      $_"; $_ | Out-File $Report -Append -Encoding utf8 }
    if ($LASTEXITCODE -ne 0) { Fail "'$cmdline' failed (exit $LASTEXITCODE); see $Report" }
}

$env:PYTHONUTF8 = "1"
$env:MPLBACKEND = "Agg"

Step "1. Machine"
if (-not [Environment]::Is64BitOperatingSystem) { Fail "64-bit Windows is required" }
$threads = [Environment]::ProcessorCount
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
$drive = (Get-Item $Root).PSDrive
$freeGb = [math]::Round($drive.Free / 1GB, 1)
Note "$threads logical CPUs, $ramGb GB RAM, $freeGb GB free on drive $($drive.Name)"
$envs = [math]::Min([math]::Max($threads - 2, 1), 12)
Note "training will use $envs simulator workers (configs/training.yaml env.n_envs: auto = CPUs - 2, at most 12)"
if ($ramGb -lt 16) { Warn "less than 16 GB RAM: set env.n_envs in configs/training.yaml to a smaller number (e.g. 6) before training" }
if ($freeGb -lt 25) { Fail "need >= 25 GB free disk (packages ~6 GB, uv cache, checkpoints ~2 GB, logs)" }
if ($Root.Length -gt 60) { Warn "the folder path is long ($($Root.Length) chars); C:\wildfire is safer for Windows path limits" }

Step "2. NVIDIA driver"
$gpuOk = $false
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
    $line = (cmd /c "nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>&1" | Select-Object -First 1)
    Note "GPU: $line"
    $driver = [double](($line -split ",")[1].Trim() -split "\.")[0]
    if ($driver -lt $MinDriver) {
        Warn "driver $driver is older than $MinDriver (CUDA 13.0): PyTorch would fall back to the CPU. Update it from nvidia.com/drivers, reboot, run install.cmd again."
    } else { $gpuOk = $true }
} else {
    Warn "no NVIDIA driver found (nvidia-smi missing)"
}
if (-not $gpuOk -and -not $AllowCpu) { Fail "fix the GPU driver first, or run install.cmd -AllowCpu to train on the CPU (much slower)" }

Step "3. uv $UvVersion"
$uvDir = Join-Path $env:USERPROFILE ".local\bin"
$env:Path = "$uvDir;$env:Path"
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv -or -not ((cmd /c "uv --version") -match [regex]::Escape($UvVersion))) {
    Note "installing uv $UvVersion (official installer from astral.sh, user folder, no admin)"
    $env:UV_INSTALL_DIR = $uvDir
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/$UvVersion/install.ps1 | iex"
    if ($LASTEXITCODE -ne 0) { Fail "uv installer failed (internet? proxy?)" }
}
Run "uv --version"

Step "4. Python 3.11 + locked packages (first time: ~3 GB download, 5-20 min)"
Run "uv python install 3.11"
Run "uv sync --locked --extra rl --extra speed"

Step "5. PyTorch and the GPU"
$probe = cmd /c "uv run --no-sync python -W ignore -c `"import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')`" 2>&1"
Note "torch: $probe"
if ($probe -notmatch " True ") {
    if ($AllowCpu) { Warn "PyTorch does not see a GPU: the learner runs on the CPU" }
    else { Fail "PyTorch does not see the GPU (driver >= $MinDriver? reboot after a driver update?). Or use -AllowCpu." }
}

Step "6. Verification (tests + 2-minute smoke training)"
Run "uv run --no-sync pytest -p no:cacheprovider tests/test_agents.py tests/test_accel.py tests/test_env.py tests/test_maps.py tests/test_fire_sanity.py"
Run "uv run --no-sync python scripts/train_commander.py --smoke --name install_check"

if ($SkipCalibration) {
    Warn "calibration skipped: budget.decisions_per_s stays as in configs/training.yaml"
} else {
    Step "7. Speed calibration (a real training run for $CalibrationHours h; the PC must stay on)"
    $cfgPath = Join-Path $Root "configs\training.yaml"
    $original = [IO.File]::ReadAllText($cfgPath)
    $started = Get-Date
    try {
        $short = [regex]::Replace($original, "(?m)^(\s*hours:\s*)\S+", "`${1}$CalibrationHours")
        [IO.File]::WriteAllText($cfgPath, $short, (New-Object Text.UTF8Encoding($false)))
        Run "uv run --no-sync python scripts/train_commander.py --seed 0 --name calibrate"
    } finally {
        [IO.File]::WriteAllText($cfgPath, $original, (New-Object Text.UTF8Encoding($false)))  # always restore 72 h
    }
    $run = Get-ChildItem experiments -Directory -Filter "*_calibrate" | Where-Object { $_.CreationTime -ge $started.AddMinutes(-1) } | Sort-Object CreationTime | Select-Object -Last 1
    $check = Get-Content (Join-Path $run.FullName "training_check.json") -Raw | ConvertFrom-Json
    $speed = [math]::Floor([double]$check.decisions_per_s_incl_learning)
    Note "measured $speed decisions/s including learning ($($check.learned_decisions) decisions, device $($check.device))"
    if ([int]$check.learned_decisions -lt 10000) {
        Warn "too few decisions measured to trust; budget.decisions_per_s left unchanged. Run install.cmd -CalibrationHours 1"
    } else {
        $updated = [regex]::Replace($original, "(?m)^(\s*decisions_per_s:\s*)\S+", "`${1}$speed")
        [IO.File]::WriteAllText($cfgPath, $updated, (New-Object Text.UTF8Encoding($false)))
        $hours = [double]([regex]::Match($updated, "(?m)^\s*hours:\s*(\S+)").Groups[1].Value)
        $total = [math]::Round($hours * 3600 * $speed / 1e6, 2)
        Note "configs/training.yaml: budget.decisions_per_s = $speed -> $hours h plan = $total M decisions (~$([math]::Round($total * 1e6 / 38 / 1000))k episodes)"
        if ($speed -lt 75) { Warn "below the 75 decisions/s budget of PROJECT.md 15 (W 192): the run will see fewer decisions" }
    }
}

Step "Done"
Note "start training:  train.cmd -Seed 0     (one different seed per PC)"
Note "report:          $Report"
