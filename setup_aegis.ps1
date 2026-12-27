<#
.SYNOPSIS
    AEGIS-CI First-Time Developer Setup Script for Windows.
.DESCRIPTION
    Guides a developer through setting up AEGIS-CI on a clean Windows machine:
      1. Checks Python (3.12+) and Node.js / npm prerequisites.
      2. Checks PostgreSQL 16.x availability (PATH, Program Files, or custom bin path).
      3. Initializes a dedicated local PostgreSQL data directory (storage\pg_data) on port 5433
         without modifying any existing PostgreSQL installation or data.
      4. Creates the aegis_user role and aegis_ci database.
      5. Restores a provided database backup (transfer_package\database\aegis_ci_backup.dump)
         and runtime storage files if present, OR runs Alembic migrations + synthetic seed.
      6. Creates backend\.venv and installs Python dependencies.
      7. Installs frontend npm dependencies.
      8. Generates backend\.env with fresh local secrets (never committed to Git).
      9. Verifies database connectivity and application configuration.
#>
param(
    [string]$PgBin = "",
    [int]$PgPort = 5433,
    [string]$DbName = "aegis_ci",
    [string]$DbUser = "aegis_user",
    [string]$DbPassword = "",
    [string]$TransferPackageDir = ""
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
if (-not $TransferPackageDir) {
    $TransferPackageDir = Join-Path $Root "transfer_package"
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  AEGIS-CI Developer Environment Setup (Windows)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Check Python & Node.js
Write-Host "`n[1/9] Checking Python and Node.js prerequisites..." -ForegroundColor Yellow
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    throw "Python 3.12+ is required but was not found on PATH. Install Python 3.12 from https://www.python.org/downloads/ and re-run."
}
$pyVer = & python --version 2>&1
Write-Host "  Found $pyVer" -ForegroundColor Green

$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $nodeCmd -or -not $npmCmd) {
    throw "Node.js (LTS) and npm are required but were not found on PATH. Install from https://nodejs.org/ and re-run."
}
Write-Host "  Found Node $(& node --version), npm $(& npm --version)" -ForegroundColor Green

# 2. Locate PostgreSQL 16.x binaries
Write-Host "`n[2/9] Locating PostgreSQL 16 binaries (pg_ctl, psql, pg_restore)..." -ForegroundColor Yellow
$CandidateBins = @()
if ($PgBin) { $CandidateBins += $PgBin }
$pgCtlOnPath = Get-Command pg_ctl.exe -ErrorAction SilentlyContinue
if ($pgCtlOnPath) { $CandidateBins += (Split-Path -Parent $pgCtlOnPath.Source) }
$CandidateBins += @(
    "C:\Program Files\PostgreSQL\16\bin",
    "C:\Program Files\PostgreSQL\17\bin",
    "$env:LOCALAPPDATA\Temp\access-review-pg\pgsql\bin"
)

$ResolvedPgBin = $null
foreach ($dir in $CandidateBins) {
    if ($dir -and (Test-Path (Join-Path $dir "pg_ctl.exe")) -and (Test-Path (Join-Path $dir "psql.exe"))) {
        $ResolvedPgBin = $dir
        break
    }
}

if (-not $ResolvedPgBin) {
    $manualBin = Read-Host "PostgreSQL 16 binaries not found automatically. Enter full path to PostgreSQL bin folder (e.g. C:\Program Files\PostgreSQL\16\bin)"
    if (-not (Test-Path (Join-Path $manualBin "pg_ctl.exe"))) {
        throw "pg_ctl.exe not found in '$manualBin'. Please install PostgreSQL 16.9 and re-run."
    }
    $ResolvedPgBin = $manualBin
}
Write-Host "  Using PostgreSQL binaries: $ResolvedPgBin" -ForegroundColor Green
$pgVerOut = & (Join-Path $ResolvedPgBin "postgres.exe") --version
Write-Host "  $pgVerOut" -ForegroundColor Green

# 3. Initialize dedicated local PostgreSQL data directory (non-destructive)
Write-Host "`n[3/9] Preparing dedicated local PostgreSQL instance on port $PgPort..." -ForegroundColor Yellow
$PgData = Join-Path $Root "storage\pg_data"
$PgLogs = Join-Path $Root "storage\pg_logs"
$PgLogFile = Join-Path $PgLogs "postgres.log"
New-Item -ItemType Directory -Force -Path $PgLogs | Out-Null

$PgCtl = Join-Path $ResolvedPgBin "pg_ctl.exe"
$InitDb = Join-Path $ResolvedPgBin "initdb.exe"
$Psql = Join-Path $ResolvedPgBin "psql.exe"
$PgRestore = Join-Path $ResolvedPgBin "pg_restore.exe"

if (-not (Test-Path (Join-Path $PgData "PG_VERSION"))) {
    New-Item -ItemType Directory -Force -Path $PgData | Out-Null
    & $InitDb -D $PgData -U postgres --auth=scram-sha-256 --auth-local=trust --auth-host=trust --encoding=UTF8 --locale=C | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "initdb failed." }
    Write-Host "  Initialized fresh cluster at $PgData" -ForegroundColor Green
} else {
    Write-Host "  Existing cluster found at $PgData (preserving existing data)." -ForegroundColor Green
}

# Persist PgBin location for Start-AEGIS.ps1
Set-Content -Path (Join-Path $Root "storage\pg_bin_path.txt") -Value $ResolvedPgBin -Encoding UTF8

# Start PostgreSQL on PgPort if not already listening
$listening = Get-NetTCPConnection -LocalPort $PgPort -ErrorAction SilentlyContinue
if (-not $listening) {
    Remove-Item (Join-Path $PgData "postmaster.pid") -ErrorAction SilentlyContinue
    & $PgCtl -D $PgData -l $PgLogFile -o "-p $PgPort" start
    if ($LASTEXITCODE -ne 0) { throw "Failed to start PostgreSQL on port $PgPort. Check $PgLogFile." }
}

# 4. Generate backend/.env with local secrets
Write-Host "`n[4/9] Configuring local backend/.env..." -ForegroundColor Yellow
if (-not $DbPassword) {
    $bytes = New-Object byte[] 16
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $DbPassword = ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLower()
}
& (Join-Path $Root "scripts\configure_env.ps1") -DbPort $PgPort -DbName $DbName -DbUser $DbUser -DbPassword $DbPassword

# Read back actual DATABASE_URL from backend/.env in case it already existed
$envLines = Get-Content (Join-Path $Root "backend\.env")
$dbUrlLine = $envLines | Where-Object { $_ -match "^DATABASE_URL=" } | Select-Object -First 1
if ($dbUrlLine -match "postgresql\+psycopg://([^:]+):([^@]+)@[^:]+:(\d+)/(.+)$") {
    $DbUser = $Matches[1]
    $DbPassword = $Matches[2]
    $PgPort = [int]$Matches[3]
    $DbName = $Matches[4].Trim()
}

# 5. Create role and database if missing
Write-Host "`n[5/9] Ensuring PostgreSQL role '$DbUser' and database '$DbName' exist..." -ForegroundColor Yellow
$roleExists = & $Psql -h 127.0.0.1 -p $PgPort -U postgres -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DbUser';"
if ($roleExists -ne "1") {
    & $Psql -h 127.0.0.1 -p $PgPort -U postgres -d postgres -c "CREATE ROLE $DbUser WITH LOGIN PASSWORD '$DbPassword';"
    if ($LASTEXITCODE -ne 0) { throw "Failed to create role $DbUser" }
}
$dbExists = & $Psql -h 127.0.0.1 -p $PgPort -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DbName';"
if ($dbExists -ne "1") {
    & $Psql -h 127.0.0.1 -p $PgPort -U postgres -d postgres -c "CREATE DATABASE $DbName OWNER $DbUser;"
    if ($LASTEXITCODE -ne 0) { throw "Failed to create database $DbName" }
}
Write-Host "  Database '$DbName' ready." -ForegroundColor Green

# 6. Restore backup if transfer_package is present, else run migrations + seed later
$DumpFile = Join-Path $TransferPackageDir "database\aegis_ci_backup.dump"
$RestoredFromBackup = $false
if (Test-Path $DumpFile) {
    Write-Host "`n[6/9] Restoring database backup from $DumpFile..." -ForegroundColor Yellow
    $tableCount = & $Psql -h 127.0.0.1 -p $PgPort -U postgres -d $DbName -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';"
    if ([int]$tableCount -eq 0) {
        & $PgRestore -h 127.0.0.1 -p $PgPort -U postgres -d $DbName --no-owner --no-acl $DumpFile
        if ($LASTEXITCODE -ne 0) { throw "pg_restore failed." }
        # Reassign ownership to DbUser
        & $Psql -h 127.0.0.1 -p $PgPort -U postgres -d $DbName -c "REASSIGN OWNED BY postgres TO $DbUser;" 2>$null
        $RestoredFromBackup = $true
        Write-Host "  Database backup restored successfully." -ForegroundColor Green
    } else {
        Write-Host "  Database already contains $tableCount tables; skipping restore to preserve data." -ForegroundColor Cyan
    }

    $RuntimeSrc = Join-Path $TransferPackageDir "runtime_storage"
    if (Test-Path $RuntimeSrc) {
        Write-Host "  Copying runtime storage (evidence_vault, complaint_attachments, report_outputs)..." -ForegroundColor Yellow
        foreach ($sub in @("storage\evidence_vault", "storage\complaint_attachments", "storage\report_outputs", "backend\storage")) {
            $s = Join-Path $RuntimeSrc $sub
            $d = Join-Path $Root $sub
            if (Test-Path $s) {
                New-Item -ItemType Directory -Force -Path $d | Out-Null
                robocopy $s $d /E /COPY:DAT /R:2 /W:1 /NFL /NDL /NJH /NJS | Out-Null
            }
        }
        Write-Host "  Runtime storage restored." -ForegroundColor Green
    }
} else {
    Write-Host "`n[6/9] No transfer_package backup found; will initialize schema via Alembic after venv setup." -ForegroundColor Cyan
}

# 7. Backend Python venv & dependencies
Write-Host "`n[7/9] Setting up backend Python virtual environment..." -ForegroundColor Yellow
$BackendDir = Join-Path $Root "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    & python -m venv (Join-Path $BackendDir ".venv")
}
& $VenvPython -m pip install --upgrade pip -q
& $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt") -q
if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
Write-Host "  Backend dependencies installed." -ForegroundColor Green

if (-not $RestoredFromBackup) {
    Push-Location $BackendDir
    try {
        & $VenvPython -m alembic upgrade head
        & $VenvPython -m app.seed.seed_users
    } finally {
        Pop-Location
    }
}

# 8. Frontend npm dependencies
Write-Host "`n[8/9] Installing frontend dependencies..." -ForegroundColor Yellow
Push-Location (Join-Path $Root "frontend")
try {
    & npm install
    if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
} finally {
    Pop-Location
}
Write-Host "  Frontend dependencies installed." -ForegroundColor Green

# 9. Verify database connectivity via SQLAlchemy
Write-Host "`n[9/9] Verifying backend database connectivity..." -ForegroundColor Yellow
Push-Location $BackendDir
try {
    & $VenvPython -c "from app.db.session import engine; from sqlalchemy import text; c=engine.connect(); print('DB check:', c.execute(text('SELECT 1')).scalar()); c.close()"
    if ($LASTEXITCODE -ne 0) { throw "Backend DB connectivity verification failed." }
} finally {
    Pop-Location
}

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "  AEGIS-CI Setup Complete!" -ForegroundColor Green
Write-Host "  Run .\Start-AEGIS.ps1 to launch the application." -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
