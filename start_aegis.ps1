# AEGIS-CI Local Startup Script (Windows PowerShell)
$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$PgBin = "C:\Users\yogan\AppData\Local\Temp\access-review-pg\pgsql\bin"
$PgData = Join-Path $Root "storage\pg_data"
$PgLog = Join-Path $Root "storage\pg_logs\postgres.log"

Write-Host "1. Checking PostgreSQL on port 5433..." -ForegroundColor Cyan
$pgListening = Get-NetTCPConnection -LocalPort 5433 -ErrorAction SilentlyContinue
if (-not $pgListening) {
    Remove-Item (Join-Path $PgData "postmaster.pid") -ErrorAction SilentlyContinue
    & "$PgBin\pg_ctl.exe" -D $PgData -l $PgLog -o "-p 5433" start
    Start-Sleep -Seconds 2
} else {
    Write-Host "PostgreSQL is already running on 127.0.0.1:5433." -ForegroundColor Green
}

Write-Host "2. Starting FastAPI Backend (127.0.0.1:8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload"

Write-Host "3. Starting React Frontend (127.0.0.1:5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm run dev -- --host 127.0.0.1 --port 5173"

Write-Host "AEGIS-CI started! Open http://127.0.0.1:5173 in your browser." -ForegroundColor Green
