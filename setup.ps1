<#
.SYNOPSIS
    One-click automatic setup for team-brain-mcp using uv (Windows PowerShell).
.DESCRIPTION
    Ensures uv is installed (auto-installs via winget if missing), runs `uv sync --extra dev`
    to manage Python >= 3.10 + .venv + dependencies, initializes knowledge_base/ & skills/,
    builds .cache/team_brain.db, runs pytest, and prints ready-to-paste MCP JSON config.
#>
param(
    [switch]$Force,
    [switch]$SkipTests,
    [string]$DataDir = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path $PSScriptRoot).Path
Set-Location $RepoRoot

function Resolve-UvPath {
    $cmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe",
        "$env:USERPROFILE\.local\bin\uv.exe",
        "$env:USERPROFILE\.cargo\bin\uv.exe"
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    $pkg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter "uv.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pkg) { return $pkg.FullName }
    return $null
}

Write-Host "=== [1/4] Checking uv (auto-installs if missing) ===" -ForegroundColor Cyan
$UvExe = Resolve-UvPath
if (-not $UvExe) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "uv not found. Installing astral-sh.uv via winget..." -ForegroundColor Yellow
        & winget install --id astral-sh.uv -e --source winget --accept-package-agreements --accept-source-agreements --silent
        $UvExe = Resolve-UvPath
    }
    if (-not $UvExe) {
        Write-Host "Installing uv via official installer script..." -ForegroundColor Yellow
        Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
        $UvExe = Resolve-UvPath
    }
}
if (-not $UvExe) {
    throw "Could not install or locate uv. Please install uv from https://docs.astral.sh/uv/ and retry."
}
$uvVer = & $UvExe --version
Write-Host "Using $uvVer ($UvExe)" -ForegroundColor Green

Write-Host "=== [2/4] Syncing Environment & Dependencies (uv sync) ===" -ForegroundColor Cyan
$syncArgs = @("sync", "--extra", "dev")
if ($Force) { $syncArgs += "--reinstall" }
& $UvExe @syncArgs
if ($LASTEXITCODE -ne 0) {
    # Retry with --native-tls for corporate SSL proxy environments.
    Write-Host "Retrying uv sync with --native-tls..." -ForegroundColor Yellow
    & $UvExe @($syncArgs + @("--native-tls"))
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed." }
}

Write-Host "=== [3/4] Ensuring Data Directories, SQLite Cache & Tests ===" -ForegroundColor Cyan
$ActiveDataDir = if ($DataDir) { (Resolve-Path $DataDir).Path } else { $RepoRoot }
New-Item -ItemType Directory -Path (Join-Path $ActiveDataDir "knowledge_base") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $ActiveDataDir "skills") -Force | Out-Null

$env:KB_DATA_DIR = $ActiveDataDir
& $UvExe run --no-sync python -c "from team_brain_mcp import server; server._ensure_fresh_index(force=True); print('SQLite DB ready:', server._indexer.db_path_str)"
if ($LASTEXITCODE -ne 0) { throw "Failed to initialize SQLite index." }

if (-not $SkipTests) {
    & $UvExe run --no-sync pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Pytest failed." }
}

Write-Host "=== [4/4] Ready! Copy this JSON into your MCP Client config ===" -ForegroundColor Cyan
$escapedUv = $UvExe.Replace("\", "\\")
$escapedRoot = $RepoRoot.Replace("\", "\\")
$escapedData = $ActiveDataDir.Replace("\", "\\")
@"
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "$escapedUv",
      "args": ["--directory", "$escapedRoot", "run", "team-brain-mcp", "--transport", "stdio"],
      "env": {
        "KB_DATA_DIR": "$escapedData",
        "KB_SYNC_INTERVAL": "15"
      }
    }
  }
}
"@ | Write-Host -ForegroundColor Yellow
