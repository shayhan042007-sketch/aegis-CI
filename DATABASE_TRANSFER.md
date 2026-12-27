# AEGIS-CI Database & Runtime Data Transfer Guide

This guide explains how to transfer the **live PostgreSQL 16.9 database (`aegis_ci`)** and **all persistent runtime files** (evidence vault, working copies, complaint attachments, and generated PDF reports) to another Windows developer laptop without copying raw `pg_data` files or committing secrets to Git.

## 1. On the Source Machine (Export)

Make sure PostgreSQL 16.9 is running on port `5433`, then run:

```powershell
.\scripts\export_transfer_package.ps1
```

This creates `./transfer_package/` (excluded from Git via `.gitignore`) containing:

- `database/aegis_ci_backup.dump` — PostgreSQL 16.9 custom-format backup (schema, tables, indexes, constraints, sequences, Alembic version, and all synthetic/Operation Nila records).
- `database/aegis_ci_backup.sql` — Plain SQL equivalent (`--no-owner --no-acl`).
- `runtime_storage/storage/evidence_vault/` — Original read-only evidence files and working copies.
- `runtime_storage/storage/complaint_attachments/` — Complainant-uploaded files.
- `runtime_storage/storage/report_outputs/` & `runtime_storage/backend/storage/report_outputs/` — Generated PDF investigation reports.
- `SHA256SUMS.txt` — Cryptographic SHA-256 manifest for every exported file.

## 2. Transferring to the Target Laptop

Transfer `./transfer_package/` securely via USB drive, encrypted archive (`.zip` / `.7z`), or private file share. **Do not push `transfer_package/` to GitHub.**

## 3. On the Target Machine (Restore & Verify)

1. Clone the Git repository.
2. Place the `transfer_package/` folder inside the cloned repository root (or pass `-TransferPackageDir <path>` to `setup_aegis.ps1`).
3. Run the automated setup script:

```powershell
.\setup_aegis.ps1
```

`setup_aegis.ps1` will:
- Initialize a dedicated local PostgreSQL cluster in `storage\pg_data` on port `5433` (isolated from any existing PostgreSQL installation).
- Generate a fresh `backend\.env` with a new `JWT_SECRET_KEY` and local DB password.
- Create `aegis_user` and `aegis_ci`.
- Restore `aegis_ci_backup.dump` using `pg_restore --no-owner --no-acl`.
- Copy `runtime_storage` into `storage\` and `backend\storage\` while preserving directory structure and SHA-256 file integrity.

## 4. Verify File Integrity After Transfer

Run in PowerShell from inside `transfer_package\`:

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $parts = $_ -split "  ", 2
    $actual = (Get-FileHash -Algorithm SHA256 -Path $parts[1]).Hash.ToLower()
    if ($actual -ne $parts[0]) { Write-Error "Mismatch: $($parts[1])" }
}
Write-Host "All transfer files verified!" -ForegroundColor Green
```
