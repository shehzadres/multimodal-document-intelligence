$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$Root = Split-Path -Parent $PSScriptRoot
$Parent = Split-Path -Parent $Root
$Zip = Join-Path $Parent "Multimodal-Document-Intelligence-Phase-1.zip"
$Stage = Join-Path $env:TEMP "mdi-phase1-package"
$StageRoot = Join-Path $Stage "Multimodal-Document-Intelligence"

if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
if (Test-Path $Zip) { Remove-Item $Zip -Force }
New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null

$ExcludedDirectory = '\\(\.venv|node_modules|dist|build|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|\.git)(\\|$)'
$Files = Get-ChildItem $Root -Recurse -File | Where-Object {
    $_.FullName -notmatch $ExcludedDirectory -and
    $_.Name -notin @(".env", "mdi_dev.db") -and
    ($_.FullName -notmatch '\\storage\\' -or $_.Name -eq ".gitkeep")
}

foreach ($File in $Files) {
    $Relative = $File.FullName.Substring($Root.Length).TrimStart('\')
    if ($Relative -match '(^|\\)\.env($|\\)' -or $Relative -match '\.db$') { continue }
    $Target = Join-Path $StageRoot $Relative
    $TargetDirectory = Split-Path -Parent $Target
    New-Item -ItemType Directory -Force -Path $TargetDirectory | Out-Null
    Copy-Item $File.FullName $Target
}

Compress-Archive -Path $StageRoot -DestinationPath $Zip -CompressionLevel Optimal
$Archive = [System.IO.Compression.ZipFile]::OpenRead($Zip)
try {
    $Names = $Archive.Entries | ForEach-Object FullName
    if (-not ($Names | Where-Object { $_ -match 'Multimodal-Document-Intelligence\\README\.md$' })) { throw "README missing from archive" }
    if ($Names | Where-Object { $_ -match 'node_modules|\.venv|backend\\\.env$|mdi_dev\.db|\\dist\\' }) { throw "Excluded runtime or secret file found in archive" }
    Write-Host "Archive verified: $Zip"
    Write-Host ("Entries: " + $Archive.Entries.Count)
    Write-Host ("Size MB: " + [math]::Round((Get-Item $Zip).Length / 1MB, 2))
} finally { $Archive.Dispose() }
