# AEGIS-CI Deployment and Operations

M2.8 provides a single-host container deployment and repeatable demonstration path. A successful image build does not establish production readiness; validate the exact host, TLS termination, backup restore, migration path, and access controls before operational use.

## Deployment boundary

- Docker Compose starts PostgreSQL, the FastAPI service, and the static frontend/reverse proxy. PostgreSQL and FastAPI are private-network services; only the frontend port is published.
- The frontend proxy limits requests by source IP: authentication endpoints are limited to 10 requests/minute with a short burst, and API traffic has a general 20 requests/second limit. `429` is returned when a limit is exceeded. Keep the API container unpublished so clients cannot bypass the proxy limits.
- Limits use the transport peer address seen by the frontend container. If a TLS proxy/load balancer is in front, enforce per-client limits there too (or configure a narrowly trusted real-IP chain); do not trust arbitrary forwarded client-IP headers.
- Compose binds the frontend to `127.0.0.1:8080` by default. Put a maintained TLS reverse proxy or load balancer on the same host in front of it, or explicitly bind to a private interface protected by firewall rules. Set `AUTH_COOKIE_SECURE=true` (the production default), use an exact HTTPS `CORS_ORIGINS` value, and configure the outer proxy to forward its HTTPS scheme. Do not expose the service over public plaintext HTTP.
- Compose runs one API instance. M2.7 inference counters are process-local and reset on restart; multi-worker or multi-host metrics need an external aggregate store before scaling.
- The local model directories are mounted read-only from `storage/models`. Startup logs record only whether each configured directory exists; the admin monitoring registry performs full artifact digest/schema validation. Missing models leave model-backed suggestions unavailable while ordinary case workflows remain available.

## Secrets and startup

1. Copy `.env.example` to an untracked root `.env`.
2. Generate separate 32-byte random values (64 lowercase hex characters) for `POSTGRES_PASSWORD` and `JWT_SECRET_KEY`. For example, in PowerShell:
   ```powershell
   $bytes = [byte[]]::new(32)
   $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
   $rng.GetBytes($bytes)
   [Convert]::ToHexString($bytes).ToLowerInvariant()
   ```
   Run it twice and keep the results in the untracked `.env` or a secret manager.
3. Set `CORS_ORIGINS` to the exact HTTPS browser origin, `ALLOWED_HOSTS` to the public hostname plus `localhost,127.0.0.1`, `HTTP_PORT` to the private/reverse-proxy listener, and keep `AUTH_COOKIE_SECURE=true`.
4. Start one instance with `docker compose up --build -d`. The database health check gates API startup; `MIGRATE_ON_STARTUP=true` runs `alembic upgrade head` before Uvicorn starts. The API container is non-root and has no host-published port.
5. Check `http(s)://<host>/api/v1/health/live` for process liveness and `/api/v1/health/ready` for database readiness. Use `/api/v1/health` as the existing combined health contract.
6. Inspect `docker compose ps` and `docker compose logs --tail=100 api frontend db`. Application logs are JSON and avoid request bodies, tokens, query strings, case IDs, and caller IPs.

`backend/.env.example` is for the existing Windows local setup flow. `scripts/configure_env.ps1` creates a local-only `backend/.env` with random secrets; the Windows setup remains a developer/demo path and does not enable HTTPS.

## Migrations and rollback

For the single-host Compose deployment, startup migration is enabled by default. For controlled production change windows, set `MIGRATE_ON_STARTUP=false`, take and verify a backup, then run once before starting new API instances:

```powershell
docker compose run --rm --no-deps --entrypoint alembic api upgrade head
```

Review the migration chain with `docker compose run --rm --no-deps --entrypoint alembic api history`. Avoid automatic downgrade as an application rollback: migrations may be destructive or reject rollback when data exists. Restore a verified pre-upgrade database backup into an isolated instance, validate it, then switch traffic according to the deployment change procedure. Existing Phase 0 rollback constraints are documented in [phase0-rollback.md](phase0-rollback.md).

## Backup and restoration

Pause evidence intake and case writes during the archive window so the database dump and persistent files form a coordinated recovery point. Run the backup helper from the repository root with the deployment running:

```powershell
.\scripts\backup_deployment.ps1
```

It creates a PostgreSQL custom-format dump, a tar archive of the persistent runtime volume (evidence, attachments, and generated reports), a copy of available model artifacts, and SHA-256 checksums. The output directory is gitignored. Store backups encrypted with restricted access; they can contain sensitive evidence and personal data. Copy backups off-host and test restoration regularly.

To verify checksums, run this from the backup directory:

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $parts = $_ -split "  ", 2
  $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $parts[1]).Hash.ToLowerInvariant()
  if ($actual -ne $parts[0]) { throw "SHA-256 mismatch: $($parts[1])" }
}
```

For a restore rehearsal, use a fresh isolated Compose project and empty volumes. Verify the manifest first, then copy and restore the database dump and runtime archive:

```powershell
docker compose stop frontend api
docker compose cp .\backups\aegis-ci-<stamp>\aegis-ci-backup.dump db:/tmp/aegis-ci-restore.dump
docker compose exec -T db sh -c 'pg_restore --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/aegis-ci-restore.dump'
docker compose cp .\backups\aegis-ci-<stamp>\runtime-data.tar.gz api:/tmp/aegis-runtime-restore.tar.gz
docker compose exec -T api sh -c 'tar -C /data -xzf /tmp/aegis-runtime-restore.tar.gz'
Copy-Item -Recurse -Force .\backups\aegis-ci-<stamp>\models .\storage\models
docker compose up -d
```

Use these commands only against an empty isolated restore database/volume. Restoring over an existing database overwrites rows and may conflict with objects; stop writers and take a second verified backup first. Then verify readiness and the investigator workflow. See [DATABASE_TRANSFER.md](../DATABASE_TRANSFER.md) for the Windows PostgreSQL transfer path.

## Synthetic demonstration workflow

Never load the bundled synthetic Operation Nila material as real evidence. The workbook and companion files are synthetic examples; preserve their `SYNTHETIC` labels. For an isolated demo only, copy `.env.example`, set `AEGIS_ENVIRONMENT=development` and `AUTH_COOKIE_SECURE=false`, then set unique passwords for all five `SEED_*` variables before starting Compose. Seed accounts with:

```powershell
docker compose exec api python -m app.seed.seed_users
```

Upload the tracked files under `demo_data/operation_nila/` through the normal complainant/investigator workflow. Sign in with the configured demo account passwords, submit a complaint, create a case, upload the synthetic files, parse them, inspect provenance/chain-of-custody, and review intelligence suggestions. Model output and dispositions remain unverified investigative material; investigators make all decisions.

For a reproducible account seed without fixed known passwords, set `SEED_COMPLAINANT1_PASSWORD`, `SEED_COMPLAINANT2_PASSWORD`, `SEED_IO1_PASSWORD`, `SEED_IO2_PASSWORD`, and `SEED_ADMIN_PASSWORD` to unique values before seeding. The seeder’s built-in demonstration passwords are suitable only for an isolated synthetic demo, never for deployment with real cases.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| API container exits before serving | Inspect `docker compose logs api`; confirm secrets, PostgreSQL health, and `alembic upgrade head` success. |
| `/health/live` works but `/health/ready` fails | Inspect PostgreSQL health/logs and `DATABASE_URL`; readiness failure means API data operations should not be sent. |
| Browser login does not persist | Production cookies require HTTPS and `AUTH_COOKIE_SECURE=true`; confirm TLS termination and the exact frontend origin. |
| Login receives HTTP 429 | Wait for the per-IP window to reset; review proxy logs without logging the request URI or credentials. |
| ML suggestions are unavailable | Check admin Intelligence Monitoring, artifact directory/version/schema/digest, and read-only model mount. Non-ML workflows remain available. |
| Evidence/report files disappear after redeploy | Confirm `runtime_data` is mounted and included in backup/restore; do not use ephemeral container storage. |
| Frontend returns API 502 | Check API health and that frontend and API share the Compose private network. |
