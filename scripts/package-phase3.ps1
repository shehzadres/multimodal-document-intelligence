$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$Root = Split-Path -Parent $PSScriptRoot
$Parent = Split-Path -Parent $Root
$Zip = Join-Path $Parent "Multimodal-Document-Intelligence-Phase-3.zip"
$Stage = Join-Path $env:TEMP "mdi-phase3-package"
$StageRoot = Join-Path $Stage "Multimodal-Document-Intelligence"

if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
if (Test-Path $Zip) { Remove-Item $Zip -Force }
New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null

$ExcludedDirectory = '\\(\.venv[^\\]*|venv|node_modules|dist|build|__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|\.git)(\\|$)'
$Files = Get-ChildItem $Root -Recurse -File -Force | Where-Object {
    $_.FullName -notmatch $ExcludedDirectory -and
    $_.Name -notin @(".env", "mdi_dev.db", "tsconfig.tsbuildinfo") -and
    ($_.FullName -notmatch "\\storage\\" -or $_.Name -eq ".gitkeep")
}

foreach ($File in $Files) {
    $Relative = $File.FullName.Substring($Root.Length).TrimStart("\")
    if ($Relative -match "(^|\\)\.env($|\\)" -or $Relative -match "\\.db$") { continue }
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
        "Multimodal-Document-Intelligence/backend/app/services/retrieval.py",
        "Multimodal-Document-Intelligence/backend/app/api/retrieval.py",
        "Multimodal-Document-Intelligence/backend/app/models/document_chunk.py",
        "Multimodal-Document-Intelligence/backend/migrations/versions/0003_document_chunks.py",
        "Multimodal-Document-Intelligence/backend/migrations/versions/0004_pgvector_index.py",
        "Multimodal-Document-Intelligence/backend/tests/test_retrieval.py",
        "Multimodal-Document-Intelligence/frontend/src/App.tsx",
        "Multimodal-Document-Intelligence/docs/roadmap/ROADMAP.md",
        "Multimodal-Document-Intelligence/docs/roadmap/PHASE-3-COMPLETION.md",
        "Multimodal-Document-Intelligence/docs/roadmap/CONTINUATION.md",
        "Multimodal-Document-Intelligence/TODAY-TASK-DONE.md"
    )
    foreach ($Item in $Required) {
        if ($Names -notcontains $Item) { throw "Required archive entry missing: $Item" }
    }
    if ($Names | Where-Object { $_ -match "node_modules|\.venv|backend/\.env$|mdi_dev\.db|/dist/|/storage/uploads/" }) {
        throw "Archive contains an excluded runtime, database, secret, or user upload"
    }
    Write-Host "Archive verified: $Zip"
    Write-Host ("Entries: " + $Archive.Entries.Count)
    Write-Host ("Size MB: " + [math]::Round((Get-Item $Zip).Length / 1MB, 2))
} finally { $Archive.Dispose() }
