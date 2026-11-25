# Build the training package (D211): one zip with everything a training PC needs, nothing else.
#
#   powershell -ExecutionPolicy Bypass -File deploy\training\package.ps1
#   -> dist\wildfire-training-<sim version>-<commit>[-dirty].zip
#
# What goes in (from git's file list, so ignored files such as experiments/**/checkpoints never do):
#   the simulator and the trainer (src/, scripts/, configs/), the maps (data/maps, data/roads, data/geo),
#   the tests, pyproject.toml + uv.lock + .python-version (the exact package versions), the install / train /
#   collect scripts and the run documents docs/training-run/*.md + .pdf (copied to the top of the package as well).
# What stays out: the web viewer, the website, docker, docs (except the training explainer), experiments, .git.
#
# BUILD_INFO.json records the commit, whether the working tree had uncommitted changes ("dirty") and a SHA-256 of
# the file manifest; a run on the training PC writes that into its commit.txt (src/experiments.py), so every
# result stays traceable without git (hard rule 3). Commit first, then package, for a clean commit hash.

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
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

$include = @(
    "src/", "scripts/", "configs/", "tests/", "data/maps/", "data/roads/", "data/geo/", "deploy/training/",
    "pyproject.toml", "uv.lock", ".python-version", "README.md", "docs/how-training-works.md", "docs/training-run/"
)

# Tracked + untracked-but-not-ignored files (the uncommitted work is part of the package, flagged as dirty).
$all = git ls-files --cached --others --exclude-standard
if ($LASTEXITCODE -ne 0) { throw "git ls-files failed: run this inside the repository" }
$files = $all | Where-Object {
    $f = $_
    ($include | Where-Object { $f -eq $_ -or $f.StartsWith($_) }).Count -gt 0
} | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Sort-Object -Unique

$commit = (git rev-parse HEAD).Trim()
# Dirty only if a file that goes into the package differs from the commit (other folders don't matter).
$dirty = [bool](git status --porcelain -- $include)
$sim = (Get-Content "docs/releases/LATEST" -ErrorAction SilentlyContinue | Select-Object -First 1)
if (-not $sim) { $sim = "python-sim" }
$name = "wildfire-training-$sim-$($commit.Substring(0, 8))" + $(if ($dirty) { "-dirty" } else { "" })

$dist = Join-Path $Root "dist"
$stage = Join-Path $dist $name
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force $stage | Out-Null

# Copy the files and build the manifest "<sha256>  <path>" (sorted, forward slashes).
$manifest = New-Object System.Collections.Generic.List[string]
foreach ($f in $files) {
    $dest = Join-Path $stage $f
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    Copy-Item -LiteralPath $f -Destination $dest
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower()
    $manifest.Add("$hash  $f")
}
$utf8 = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllLines((Join-Path $stage "MANIFEST.sha256"), $manifest, $utf8)
$sha = [Security.Cryptography.SHA256]::Create()
$manifestHash = -join ($sha.ComputeHash($utf8.GetBytes(($manifest -join "`n"))) | ForEach-Object { $_.ToString("x2") })

$info = [ordered]@{
    commit       = $commit
    dirty        = $dirty
    branch       = (git rev-parse --abbrev-ref HEAD).Trim()
    sim_release  = $sim
    packaged_at  = (Get-Date).ToString("yyyy-MM-ddTHH:mm:sszzz")
    files        = $files.Count
    files_sha256 = $manifestHash
}
[IO.File]::WriteAllText((Join-Path $stage "BUILD_INFO.json"), ($info | ConvertTo-Json), $utf8)

# The launchers and the guide also at the top of the package, where a person looks first.
foreach ($f in @("install.cmd", "train.cmd", "collect.cmd", "tensorboard.cmd", "sentry.cmd", "install.sh", "train.sh", "collect.sh", "sentry.sh")) {
    Copy-Item (Join-Path $Root "deploy/training/$f") (Join-Path $stage $f)
}
foreach ($f in @("SETUP_TRAINING_PC.md", "SETUP_TRAINING_PC.pdf", "TRAINING_RUN_PLAN.md", "TRAINING_RUN_PLAN.pdf")) {
    Copy-Item (Join-Path $Root "docs/training-run/$f") (Join-Path $stage $f)
}

$zip = Join-Path $dist "$name.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
New-PortableZip $stage $zip
$sizeMb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
$zipHash = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
[IO.File]::WriteAllText("$zip.sha256", "$zipHash  $name.zip`n", $utf8)

Write-Host ""
Write-Host "package : $zip ($sizeMb MB, $($files.Count) files)"
Write-Host "sha256  : $zipHash"
Write-Host "commit  : $commit$(if ($dirty) { ' + uncommitted changes (commit, then package again for a clean hash)' })"
