#requires -Version 5.1
<#
.SYNOPSIS
  Prepare local ProjectScout environment files and dependencies.

.DESCRIPTION
  Copies example environment files when missing, installs locked backend
  dependencies into backend/.venv, and installs locked frontend dependencies.
  It does not start Docker containers or application servers.

  Run from any directory:
    powershell -ExecutionPolicy Bypass -File .\scripts\dev_bootstrap.ps1
#>
[CmdletBinding()]
param(
  [switch]$SkipBackend,
  [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot "backend"
$frontendDir = Join-Path $repoRoot "frontend"

function Write-Step {
  param([Parameter(Mandatory = $true)][string]$Message)
  Write-Host ""
  Write-Host "==> $Message" -ForegroundColor Cyan
}

function Copy-ExampleIfMissing {
  param(
    [Parameter(Mandatory = $true)][string]$Source,
    [Parameter(Mandatory = $true)][string]$Destination
  )

  if (Test-Path -LiteralPath $Destination) {
    Write-Host "Keeping existing $Destination"
  } else {
    Copy-Item -LiteralPath $Source -Destination $Destination
    Write-Host "Created $Destination"
  }
}

function Invoke-Native {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(Mandatory = $true)][string[]]$Arguments,
    [Parameter(Mandatory = $true)][string]$WorkingDirectory
  )

  Push-Location -LiteralPath $WorkingDirectory
  try {
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
      throw "'$FilePath $($Arguments -join ' ')' failed with exit code $LASTEXITCODE"
    }
  } finally {
    Pop-Location
  }
}

Write-Step "Preparing environment files"
Copy-ExampleIfMissing (Join-Path $repoRoot ".env.example") (Join-Path $repoRoot ".env")
Copy-ExampleIfMissing (Join-Path $backendDir ".env.example") (Join-Path $backendDir ".env")
Copy-ExampleIfMissing (Join-Path $frontendDir ".env.example") (Join-Path $frontendDir ".env.local")

if (-not $SkipBackend) {
  Write-Step "Checking Python and uv"
  if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.12+ is required, and 'python' must be on PATH."
  }
  & python -m uv --version
  if ($LASTEXITCODE -ne 0) {
    throw "uv is not available via 'python -m uv'. Install it with: python -m pip install --user `"uv==0.14.0`""
  }

  Write-Step "Installing backend dependencies (Python 3.12)"
  Invoke-Native -FilePath "python" -Arguments @("-m", "uv", "sync", "--locked", "--extra", "dev") -WorkingDirectory $backendDir
}

if (-not $SkipFrontend) {
  Write-Step "Checking Node.js and npm"
  if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "Node.js 20.9+ (with npm) is required, and 'npm' must be on PATH."
  }
  & npm --version
  if ($LASTEXITCODE -ne 0) {
    throw "npm --version failed with exit code $LASTEXITCODE"
  }

  Write-Step "Installing frontend dependencies"
  Invoke-Native -FilePath "npm" -Arguments @("ci", "--no-audit", "--no-fund") -WorkingDirectory $frontendDir
}

Write-Host ""
Write-Host "Bootstrap complete." -ForegroundColor Green
Write-Host "Next steps:"
Write-Host "  1. Start the database, migrations, API, and worker with Docker: docker compose up --build"
Write-Host "     (or see README.md for the optional Docker-less local PostgreSQL fallback,"
Write-Host "      which requires running alembic upgrade head and app.cli seed-taxonomy)"
Write-Host "  2. Start the frontend:                                         cd frontend; npm run dev"
Write-Host "  3. Open http://localhost:3000 for the live status page and http://localhost:8000/docs for API docs."
