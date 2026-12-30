<#
.SYNOPSIS
    Generates a local backend/.env (and root .env if missing) from backend/.env.example
    with cryptographically random JWT_SECRET_KEY and local PostgreSQL credentials.
#>
param(
    [string]$DbHost = "127.0.0.1",
    [int]$DbPort = 5433,
    [string]$DbName = "aegis_ci",
    [string]$DbUser = "aegis_user",
    [string]$DbPassword = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$BackendEnv = Join-Path $Root "backend\.env"
$BackendExample = Join-Path $Root "backend\.env.example"

if ((Test-Path $BackendEnv) -and (-not $Force)) {
    Write-Host "backend/.env already exists. Pass -Force to overwrite." -ForegroundColor Yellow
    return
}

if (-not (Test-Path $BackendExample)) {
    throw "Template not found: $BackendExample"
}

function New-RandomHex([int]$ByteCount) {
    $bytes = New-Object byte[] $ByteCount
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLower()
}

if (-not $DbPassword) {
    $DbPassword = New-RandomHex 16
}
$JwtSecret = New-RandomHex 32

$content = Get-Content -Path $BackendExample -Raw
$content = $content -replace "(?m)^DATABASE_URL=.*$", "DATABASE_URL=postgresql+psycopg://${DbUser}:${DbPassword}@${DbHost}:${DbPort}/${DbName}"
$content = $content -replace "(?m)^JWT_SECRET_KEY=.*$", "JWT_SECRET_KEY=${JwtSecret}"

Set-Content -Path $BackendEnv -Value $content -Encoding UTF8
Write-Host "Generated $BackendEnv with fresh local secrets." -ForegroundColor Green
Write-Host "Database URL configured for ${DbHost}:${DbPort}/${DbName} (role: ${DbUser})."
