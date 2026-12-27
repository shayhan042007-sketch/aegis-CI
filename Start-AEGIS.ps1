<#
.SYNOPSIS
    One-command startup script for AEGIS-CI on Windows.
.DESCRIPTION
    - Checks PostgreSQL status and starts the dedicated local instance on port 5433 if needed.
    - Waits for database readiness (pg_isready).
    - Checks ports 8000 (FastAPI) and 5173 (Vite) and starts services only if not already running.
    - Performs a live /api/v1/health check and prints application URLs.
    - Fails fast with clear errors instead of silently continuing.
#>
param(
    [string]$PgBin = "",
    [int]$PgPort = 5433
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

# Resolve PostgreSQL binaries
if (-not $PgBin) {
    $BinMarker = Join-Path $Root "storage\pg_bin_path.txt"
    if (Test-Path $BinMarker) {
        $PgBin = (Get-Content $BinMarker -Raw).Trim()
    }
}
if (-not $PgBin -or -not (Test-Path (Join-Path $PgBin "pg_ctl.exe"))) {
    foreach ($candidate in @(
        "C:\Program Files\PostgreSQL\16\bin",
        "$env:LOCALAPPDATA\Temp\access-review-pg\pgsql\bin"
    )) {
        if (Test-Path (Join-Path $candidate "pg_ctl.exe")) {
            $PgBin = $candidate
            break
        }
    }
}
if (-not $PgBin) {
    $onPath = Get-Command pg_ctl.exe -ErrorAction SilentlyContinue
    if ($onPath) { $PgBin = Split-Path -Parent $onPath.Source }
}
if (-not $PgBin -or -not (Test-Path (Join-Path $PgBin "pg_ctl.exe"))) {
    throw "PostgreSQL binaries not found. Run .\setup_aegis.ps1 first or pass -PgBin <path>."
}

$PgData = Join-Path $Root "storage\pg_data"
$PgLogs = Join-Path $Root "storage\pg_logs"
$PgLogFile = Join-Path $PgLogs "postgres.log"
New-Item -ItemType Directory -Force -Path $PgLogs | Out-Null

if (-not (Test-Path (Join-Path $PgData "PG_VERSION"))) {
    throw "PostgreSQL data directory not initialized at '$PgData'. Run .\setup_aegis.ps1 first."
}

# 1. Start PostgreSQL if not listening
Write-Host "[1/4] Checking PostgreSQL on 127.0.0.1:$PgPort..." -ForegroundColor Cyan
$pgListening = Get-NetTCPConnection -LocalPort $PgPort -State Listen -ErrorAction SilentlyContinue
if (-not $pgListening) {
    Remove-Item (Join-Path $PgData "postmaster.pid") -ErrorAction SilentlyContinue
    & (Join-Path $PgBin "pg_ctl.exe") -D $PgData -l $PgLogFile -o "-p $PgPort" start
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to start PostgreSQL. See $PgLogFile"
    }
} else {
    Write-Host "  PostgreSQL is already running on port $PgPort." -ForegroundColor Green
}

# Wait for pg_isready
$PgIsReady = Join-Path $PgBin "pg_isready.exe"
$ready = $false
for ($i = 0; $i -lt 15; $i++) {
    & $PgIsReady -h 127.0.0.1 -p $PgPort | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    throw "PostgreSQL did not become ready on 127.0.0.1:$PgPort within 15 seconds."
}
Write-Host "  PostgreSQL is ready." -ForegroundColor Green

# 2. Check & Start FastAPI Backend (port 8000)
Write-Host "[2/4] Checking FastAPI backend on 127.0.0.1:8000..." -ForegroundColor Cyan
$UvicornExe = Join-Path $Root "backend\.venv\Scripts\uvicorn.exe"
if (-not (Test-Path $UvicornExe)) {
    throw "Backend virtual environment not found at '$UvicornExe'. Run .\setup_aegis.ps1 first."
}
$backendListening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $backendListening) {
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\backend'; & '$UvicornExe' app.main:app --host 127.0.0.1 --port 8000 --reload"
    Write-Host "  Started FastAPI backend window." -ForegroundColor Green
} else {
    Write-Host "  Port 8000 is already occupied (assuming backend is running)." -ForegroundColor Yellow
}

# 3. Check & Start Vite Frontend (port 5173)
Write-Host "[3/4] Checking Vite frontend on 127.0.0.1:5173..." -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $Root "frontend\node_modules"))) {
    throw "Frontend node_modules not found. Run .\setup_aegis.ps1 first."
}
$frontendListening = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if (-not $frontendListening) {
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm run dev -- --host 127.0.0.1 --port 5173"
    Write-Host "  Started Vite frontend window." -ForegroundColor Green
} else {
    Write-Host "  Port 5173 is already occupied (assuming frontend is running)." -ForegroundColor Yellow
}

# 4. Backend Health Check
Write-Host "[4/4] Verifying backend health endpoint..." -ForegroundColor Cyan
$healthOk = $false
for ($i = 0; $i -lt 15; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -TimeoutSec 2
        if ($resp.api_status -eq "ok" -and $resp.database_status -eq "connected") {
            $healthOk = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 1
    }
}
if (-not $healthOk) {
    throw "Backend health check failed at http://127.0.0.1:8000/api/v1/health. Check the backend terminal window for errors."
}

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  AEGIS-CI is running!" -ForegroundColor Green
Write-Host "  Frontend UI:  http://127.0.0.1:5173" -ForegroundColor White
Write-Host "  Backend API:  http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "  Health Check: http://127.0.0.1:8000/api/v1/health" -ForegroundColor White
Write-Host "==========================================================" -ForegroundColor Green
