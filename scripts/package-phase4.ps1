$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem

$Root = Split-Path -Parent $PSScriptRoot
$Zip = Join-Path (Split-Path -Parent $Root) "Multimodal-Document-Intelligence-Phase-4.zip"
$Stage = Join-Path $env:TEMP "mdi-phase4-package"
$StageRoot = Join-Path $Stage "Multimodal-Document-Intelligence"
$ExcludedSegments = @("venv", "node_modules", "dist", "build", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git")

if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
if (Test-Path $Zip) { Remove-Item $Zip -Force }
New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null

$Files = Get-ChildItem $Root -Recurse -File -Force | Where-Object {
    $Relative = $_.FullName.Substring($Root.Length).TrimStart("\")
    $Segments = $Relative -split '[\\/]'
    $Excluded = $false
    foreach ($Segment in $Segments) {
        if ($Segment -in $ExcludedSegments -or $Segment -eq ".venv" -or $Segment.StartsWith(".venv-")) {
            $Excluded = $true
            break
        }
    }
    if ($_.Name -eq ".env" -or $_.Extension -eq ".db" -or $_.Name -eq "tsconfig.tsbuildinfo") { $Excluded = $true }
    if ($Relative -match '^storage[\\/]' -and $_.Name -ne ".gitkeep") { $Excluded = $true }
    -not $Excluded
}

foreach ($File in $Files) {
    $Relative = $File.FullName.Substring($Root.Length).TrimStart("\")
    $Target = Join-Path $StageRoot $Relative
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    Copy-Item $File.FullName $Target
}

Compress-Archive -Path $StageRoot -DestinationPath $Zip -CompressionLevel Optimal
$Archive = [System.IO.Compression.ZipFile]::OpenRead($Zip)
try {
    $Names = @($Archive.Entries | ForEach-Object { $_.FullName.Replace("\", "/") })
    $Required = @(
        "Multimodal-Document-Intelligence/README.md",
        "Multimodal-Document-Intelligence/backend/app/adapters/ocr.py",
        "Multimodal-Document-Intelligence/backend/app/services/multimodal.py",
        "Multimodal-Document-Intelligence/backend/app/services/extraction.py",
        "Multimodal-Document-Intelligence/backend/app/api/visuals.py",
        "Multimodal-Document-Intelligence/backend/app/schemas/extraction.py",
        "Multimodal-Document-Intelligence/backend/tests/test_extraction.py",
        "Multimodal-Document-Intelligence/frontend/src/App.tsx",
        "Multimodal-Document-Intelligence/docs/roadmap/ROADMAP.md",
        "Multimodal-Document-Intelligence/docs/roadmap/PHASE-4-COMPLETION.md",
        "Multimodal-Document-Intelligence/docs/roadmap/CONTINUATION.md",
        "Multimodal-Document-Intelligence/TODAY-TASK-DONE.md"
    )
    foreach ($Item in $Required) {
        if ($Names -notcontains $Item) { throw "Required archive entry missing: $Item" }
    }
    if ($Names | Where-Object { $_ -match 'node_modules|\.venv|backend/\.env$|\.db$|/dist/|/storage/[^.]' }) {
        throw "Archive contains an excluded runtime, database, secret, build output, or user upload"
    }
    Write-Host "Archive verified: $Zip"
    Write-Host ("Entries: " + $Archive.Entries.Count)
    Write-Host ("Size MB: " + [math]::Round((Get-Item $Zip).Length / 1MB, 2))
    Write-Host ("SHA256: " + (Get-FileHash $Zip -Algorithm SHA256).Hash)
} finally {
    $Archive.Dispose()
}
