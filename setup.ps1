<#
.SYNOPSIS
    One-click automatic setup for team-brain-mcp (Windows PowerShell).
.DESCRIPTION
    Checks Python >= 3.10, creates .venv, installs dependencies, initializes
    knowledge_base/ & skills/, builds .cache/team_brain.db, runs pytest, and
    prints ready-to-paste MCP client JSON config with exact local paths.
#>
param(
    [switch]$Force,
    [switch]$SkipTests,
    [string]$DataDir = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path $PSScriptRoot).Path
Set-Location $RepoRoot

Write-Host "=== [1/5] Checking Python >= 3.10 ===" -ForegroundColor Cyan
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    throw "Python not found in PATH. Please install Python 3.10+ first."
}
$verOut = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}'); sys.exit(0 if sys.version_info >= (3,10) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "Python >= 3.10 is required. Detected: $verOut"
}
Write-Host "Python $verOut OK" -ForegroundColor Green

Write-Host "=== [2/5] Preparing Virtual Environment & Packages ===" -ForegroundColor Cyan
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$VenvExe = Join-Path $RepoRoot ".venv\Scripts\team-brain-mcp.exe"
$PytestExe = Join-Path $RepoRoot ".venv\Scripts\pytest.exe"

if (-not (Test-Path $VenvPython)) {
    & python -m venv (Join-Path $RepoRoot ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Failed to create .venv." }
}

$needInstall = $Force -or (-not (Test-Path $VenvExe))
if (-not $needInstall) {
    & $VenvPython -c "import team_brain_mcp, docx, openpyxl, pptx, mcp, yaml" 2>$null
    if ($LASTEXITCODE -ne 0) { $needInstall = $true }
}

if ($needInstall) {
    & $VenvPython -m pip install -e ".[dev]"
    if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
} else {
    Write-Host "Dependencies already installed (use -Force to reinstall)." -ForegroundColor Green
}

Write-Host "=== [3/5] Ensuring Data Directories & SQLite Cache ===" -ForegroundColor Cyan
$ActiveDataDir = if ($DataDir) { (Resolve-Path $DataDir).Path } else { $RepoRoot }
New-Item -ItemType Directory -Path (Join-Path $ActiveDataDir "knowledge_base") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $ActiveDataDir "skills") -Force | Out-Null

$env:KB_DATA_DIR = $ActiveDataDir
& $VenvPython -c "from team_brain_mcp import server; server._ensure_fresh_index(force=True); print('SQLite DB ready:', server._indexer.db_path_str)"
if ($LASTEXITCODE -ne 0) { throw "Failed to initialize SQLite index." }

if (-not $SkipTests) {
    Write-Host "=== [4/5] Running Pytest Verification ===" -ForegroundColor Cyan
    & $PytestExe -q
    if ($LASTEXITCODE -ne 0) { throw "Pytest failed." }
}

Write-Host "=== [5/5] Ready! Copy this JSON into your MCP Client config ===" -ForegroundColor Cyan
$escapedExe = $VenvExe.Replace("\", "\\")
$escapedData = $ActiveDataDir.Replace("\", "\\")
@"
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "$escapedExe",
      "args": ["--transport", "stdio"],
      "env": {
        "KB_DATA_DIR": "$escapedData",
        "KB_SYNC_INTERVAL": "15"
      }
    }
  }
}
"@ | Write-Host -ForegroundColor Yellow
