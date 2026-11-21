# Pack one training run for copying back (D211). train.cmd calls it at the end; run it yourself through collect.cmd.
#
#   collect.cmd                               the newest run (not smoke / install_check / calibrate)
#   collect.cmd -Run 20261121-0900_commander  a given run folder in experiments\
#   collect.cmd -WithCheckpoints              also the checkpoints (45.6 MB each, ~1.8 GB for a 72 h run)
#
# -> results\<run>.zip with model.zip, config.yaml, seed.txt, commit.txt, sim.txt, bc.json, stages.json,
#    training_check.json, train.log and the TensorBoard logs (tb\). Copy it back into experiments\ on the main PC.
param(
    [string]$Run = "",
    [switch]$WithCheckpoints
)
$ErrorActionPreference = "Stop"
# Zip a folder with forward-slash entry names (Windows PowerShell 5.1's ZipFile.CreateFromDirectory writes backslashes,
# which Linux unzip turns into file names containing "\"). The folder itself becomes the top entry.
function New-PortableZip([string]$Folder, [string]$ZipPath) {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $base = (Resolve-Path (Split-Path $Folder)).Path.TrimEnd('\') + '\'
    $archive = [IO.Compression.ZipFile]::Open($ZipPath, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($file in Get-ChildItem -LiteralPath $Folder -Recurse -File -Force) {
            $entry = $file.FullName.Substring($base.Length).Replace('\', '/')
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $file.FullName, $entry, [IO.Compression.CompressionLevel]::Optimal)
        }
    } finally { $archive.Dispose() }
}
$Root = if (Test-Path (Join-Path $PSScriptRoot "pyproject.toml")) { $PSScriptRoot } else { (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path }
Set-Location $Root
if (-not $Run) {
    $pick = Get-ChildItem experiments -Directory | Where-Object { $_.Name -notmatch "_(smoke|install_check_smoke|calibrate)$" } |
        Sort-Object CreationTime | Select-Object -Last 1
    if (-not $pick) { Write-Host "No training run in experiments\" -ForegroundColor Red; exit 1 }
    $Run = $pick.Name
}
$src = Join-Path $Root "experiments\$Run"
if (-not (Test-Path $src)) { Write-Host "No run folder $src" -ForegroundColor Red; exit 1 }

New-Item -ItemType Directory -Force "results" | Out-Null
$stage = Join-Path $env:TEMP "wildfire_collect_$Run"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force $stage | Out-Null
Copy-Item -Recurse -LiteralPath $src -Destination (Join-Path $stage $Run)
if (-not $WithCheckpoints) { Remove-Item -Recurse -Force (Join-Path $stage "$Run\checkpoints") -ErrorAction SilentlyContinue }
Copy-Item "BUILD_INFO.json" (Join-Path $stage "$Run\package_build_info.json") -ErrorAction SilentlyContinue
Get-ChildItem logs -Filter "install_report.txt" -ErrorAction SilentlyContinue | Copy-Item -Destination (Join-Path $stage "$Run\install_report.txt")
$pc = [ordered]@{ computer = $env:COMPUTERNAME; cpus = [Environment]::ProcessorCount;
    ram_gb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1);
    gpu = (cmd /c "nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>nul" | Select-Object -First 1) }
# benchmarks need date + machine; written without a byte-order mark so Python's json.load reads it
[IO.File]::WriteAllText((Join-Path $stage "$Run\machine.json"), ($pc | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))

$zip = Join-Path $Root "results\$Run.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
New-PortableZip (Join-Path $stage $Run) $zip
Remove-Item -Recurse -Force $stage
Write-Host "Results: $zip ($([math]::Round((Get-Item $zip).Length / 1MB, 1)) MB). Copy it back and unzip into experiments\ on the main PC."
