<#
.SYNOPSIS
    Exports a consistent PostgreSQL backup of aegis_ci and all runtime storage files
    into ./transfer_package/ for transferring AEGIS-CI to another Windows developer laptop.
.DESCRIPTION
    - Uses pg_dump (PostgreSQL 16.9) to export ONLY the aegis_ci database (no system DBs,
      never copies live pg_data).
    - Exports both custom-format (.dump) and plain SQL (.sql) backups.
    - Copies runtime storage (evidence_vault, complaint_attachments, report_outputs,
      and backend/storage) preserving directory structure and generates a SHA-256 manifest.
#>
param(
    [string]$PgBin = "",
    [string]$PgHost = "127.0.0.1",
    [int]$PgPort = 5433,
    [string]$DbName = "aegis_ci",
    [string]$DbUser = "aegis_user",
    [string]$DbPassword = "",
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $OutputDir) {
    $OutputDir = Join-Path $Root "transfer_package"
}

function Resolve-PgDump {
    param([string]$ExplicitBin)

    if ($ExplicitBin) {
        $candidate = Join-Path $ExplicitBin "pg_dump.exe"
        if (Test-Path $candidate) { return $candidate }
        throw "pg_dump.exe not found in specified -PgBin directory: '$ExplicitBin'."
    }

    $binMarker = Join-Path $Root "storage\pg_bin_path.txt"
    if (Test-Path $binMarker) {
        $savedBin = (Get-Content $binMarker -Raw).Trim()
        if ($savedBin -and (Test-Path (Join-Path $savedBin "pg_dump.exe"))) {
            return (Join-Path $savedBin "pg_dump.exe")
        }
    }

    $onPath = Get-Command pg_dump.exe -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }

    $searchDirs = @(
        "C:\Program Files\PostgreSQL\16\bin",
        "C:\Program Files\PostgreSQL\17\bin",
        "$env:LOCALAPPDATA\Temp\access-review-pg\pgsql\bin"
    )
    foreach ($dir in $searchDirs) {
        if ($dir -and (Test-Path (Join-Path $dir "pg_dump.exe"))) {
            return (Join-Path $dir "pg_dump.exe")
        }
    }

    throw "pg_dump.exe not found on PATH or standard PostgreSQL directories. Pass -PgBin <path>."
}

$PgDump = Resolve-PgDump -ExplicitBin $PgBin

# Obtain database password from parameter, environment variable, or masked interactive prompt
$ResolvedPassword = $DbPassword
if (-not $ResolvedPassword -and $env:AEGIS_DB_PASSWORD) {
    $ResolvedPassword = $env:AEGIS_DB_PASSWORD
}
if (-not $ResolvedPassword -and $env:PGPASSWORD) {
    $ResolvedPassword = $env:PGPASSWORD
}
if (-not $ResolvedPassword) {
    $secPass = Read-Host "Enter PostgreSQL password for user '$DbUser'" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPass)
    try {
        $ResolvedPassword = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}
if (-not $ResolvedPassword) {
    throw "A database password is required via -DbPassword, `$env:AEGIS_DB_PASSWORD, `$env:PGPASSWORD, or interactive prompt."
}

$DbOutDir = Join-Path $OutputDir "database"
$RuntimeOutDir = Join-Path $OutputDir "runtime_storage"
New-Item -ItemType Directory -Force -Path $DbOutDir | Out-Null
New-Item -ItemType Directory -Force -Path $RuntimeOutDir | Out-Null

$DumpCustom = Join-Path $DbOutDir "aegis_ci_backup.dump"
$DumpSql = Join-Path $DbOutDir "aegis_ci_backup.sql"

Write-Host "1. Exporting PostgreSQL database '$DbName' using $PgDump..." -ForegroundColor Cyan
$env:PGPASSWORD = $ResolvedPassword
try {
    & $PgDump -h $PgHost -p $PgPort -U $DbUser -F c -b -v -f $DumpCustom $DbName
    if ($LASTEXITCODE -ne 0) { throw "pg_dump (custom format) failed with exit code $LASTEXITCODE" }

    & $PgDump -h $PgHost -p $PgPort -U $DbUser -F p --no-owner --no-acl -f $DumpSql $DbName
    if ($LASTEXITCODE -ne 0) { throw "pg_dump (plain SQL) failed with exit code $LASTEXITCODE" }
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

Write-Host "2. Exporting runtime storage directories (preserving structure)..." -ForegroundColor Cyan
$StorageTargets = @(
    @{ Src = (Join-Path $Root "storage\evidence_vault"); Dst = (Join-Path $RuntimeOutDir "storage\evidence_vault") },
    @{ Src = (Join-Path $Root "storage\complaint_attachments"); Dst = (Join-Path $RuntimeOutDir "storage\complaint_attachments") },
    @{ Src = (Join-Path $Root "storage\report_outputs"); Dst = (Join-Path $RuntimeOutDir "storage\report_outputs") },
    @{ Src = (Join-Path $Root "backend\storage"); Dst = (Join-Path $RuntimeOutDir "backend\storage") }
)

foreach ($item in $StorageTargets) {
    if (Test-Path $item.Src) {
        New-Item -ItemType Directory -Force -Path $item.Dst | Out-Null
        robocopy $item.Src $item.Dst /E /COPY:DAT /R:2 /W:1 /NFL /NDL /NJH /NJS | Out-Null
        if ($LASTEXITCODE -ge 8) {
            throw "robocopy failed for $($item.Src) with exit code $LASTEXITCODE"
        }
    }
}

Write-Host "3. Generating SHA-256 verification manifest..." -ForegroundColor Cyan
$ManifestPath = Join-Path $OutputDir "SHA256SUMS.txt"
$Hashes = @()
Get-ChildItem -Recurse -File $OutputDir | Where-Object { $_.FullName -ne $ManifestPath } | Sort-Object FullName | ForEach-Object {
    $h = (Get-FileHash -Algorithm SHA256 -Path $_.FullName).Hash.ToLower()
    $rel = $_.FullName.Substring($OutputDir.Length + 1).Replace("\", "/")
    $Hashes += "$h  $rel"
}
$Hashes | Set-Content -Path $ManifestPath -Encoding UTF8

Write-Host "Transfer package exported successfully to: $OutputDir" -ForegroundColor Green
Write-Host "  - Database custom dump: $DumpCustom"
Write-Host "  - Database SQL dump:    $DumpSql"
Write-Host "  - Runtime storage:      $RuntimeOutDir"
Write-Host "  - SHA-256 manifest:     $ManifestPath ($($Hashes.Count) files)"
