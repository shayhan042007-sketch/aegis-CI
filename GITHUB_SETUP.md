# AEGIS-CI GitHub Repository & Portability Guide

## 1. What Goes Into GitHub

Only source code, migrations, synthetic demo seed datasets, setup scripts, and documentation should be pushed to GitHub:

- `backend/` (excluding `.venv/`, `.pytest_cache/`, `.env`, `backend/storage/`)
- `frontend/` (excluding `node_modules/`, `dist/`, `.vite/`)
- `demo_data/operation_nila/` (synthetic Operation Nila CSV/XLSX files)
- `scripts/` (`export_transfer_package.ps1`, `configure_env.ps1`)
- `setup_aegis.ps1`, `Start-AEGIS.ps1`
- `README.md`, `DATABASE_TRANSFER.md`, `GITHUB_SETUP.md`, `DEMO_GUIDE.md`, `IMPLEMENTATION_STATUS.md`
- `.gitignore`, `.env.example`, `backend/.env.example`

## 2. What Must NEVER Be Committed to GitHub

`.gitignore` blocks all secrets and runtime artifacts:

- `.env`, `.env.local`, `backend/.env`, `backend/.env.local`
- `demo_credentials.local.txt`
- `transfer_package/` and `*.dump`
- `storage/pg_data/`, `storage/pg_logs/`
- `storage/evidence_vault/*`, `storage/complaint_attachments/*`, `storage/report_outputs/*`, `backend/storage/`

## 3. Pushing to a New GitHub Repository

```powershell
git status
# Confirm no .env, transfer_package, or storage/pg_data files appear in untracked/staged output
git add .
git commit -m "AEGIS-CI complete prototype with portable Windows setup and transfer scripts"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

## 4. Onboarding a New Developer

Send your teammate:
1. The GitHub repository URL.
2. The separate `transfer_package/` archive (see `DATABASE_TRANSFER.md`).
3. Have them run `.\setup_aegis.ps1` once, then `.\Start-AEGIS.ps1` for daily startup.
