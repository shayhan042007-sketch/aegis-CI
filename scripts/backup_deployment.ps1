param(
    [string]$OutputDirectory = "",
    [string]$ComposeFile = "docker-compose.yml"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $Root ("backups\aegis-ci-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ"))
}
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$OutputDirectory = (Resolve-Path $OutputDirectory).Path
Push-Location $Root
try {
    docker compose -f $ComposeFile exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/aegis-ci-backup.dump'
    if ($LASTEXITCODE -ne 0) { throw "Database dump failed." }
    docker compose -f $ComposeFile cp db:/tmp/aegis-ci-backup.dump (Join-Path $OutputDirectory "aegis-ci-backup.dump")
    if ($LASTEXITCODE -ne 0) { throw "Could not copy the database dump out of the database container." }
    docker compose -f $ComposeFile exec -T db pg_restore --list /tmp/aegis-ci-backup.dump | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "The database dump failed pg_restore archive validation." }
    docker compose -f $ComposeFile exec -T api sh -c 'tar -C /data -czf /tmp/aegis-runtime-data.tar.gz .'
    if ($LASTEXITCODE -ne 0) { throw "Runtime data archive failed." }
    docker compose -f $ComposeFile cp api:/tmp/aegis-runtime-data.tar.gz (Join-Path $OutputDirectory "runtime-data.tar.gz")
    if ($LASTEXITCODE -ne 0) { throw "Could not copy runtime data out of the API container." }
    $ModelDirectory = Join-Path $Root "storage\models"
    if (Test-Path $ModelDirectory) {
        Copy-Item -LiteralPath $ModelDirectory -Destination (Join-Path $OutputDirectory "models") -Recurse -Force
    }
    Get-ChildItem -LiteralPath $OutputDirectory -File -Recurse | ForEach-Object {
        $relative = $_.FullName.Substring($OutputDirectory.Length).TrimStart([char[]]@('\', '/'))
        "{0}  {1}" -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant(), $relative
    } | Set-Content -LiteralPath (Join-Path $OutputDirectory "SHA256SUMS.txt") -Encoding UTF8
    Write-Host "Created database, runtime, and available model backups in $OutputDirectory. Protect and encrypt this directory."
} finally {
    Pop-Location
}
