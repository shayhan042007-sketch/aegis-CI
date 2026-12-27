# AEGIS-CI — Autonomous Evidence Graph & Investigation System

Local-first, assumption-aware, proof-carrying cybercrime investigation support platform.

## Architecture Overview

- **Frontend**: React + TypeScript + Tailwind CSS (`/complainant` and `/police` portals)
- **Backend**: Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic
- **Database**: PostgreSQL (local persistent instance)
- **Authentication**: Argon2id password hashing + JWT (`HttpOnly` cookie + token revocation blocklist + login throttling)

## Implemented Phases

- **Phase 2**: Project foundation, PostgreSQL + Alembic, Argon2id + JWT auth, RBAC (`COMPLAINANT`, `IO`, `ADMIN`), append-only hash-chained `audit_logs`, synthetic user seeding.
- **Phase 3**: Complainant Portal (multi-section complaint submission, SHA-256 attachment validation, reference numbers, status timeline, additional information responses) and Police Complaint Review Queue (search/filter/sort/pagination, internal notes, info requests, accept/reject, explicit `CREATE INVESTIGATION CASE`).
- **Phase 4**: Police Case Management (dashboard, lifecycle status history, confidential investigation notes, admin IO assignment/reassignment) and Digital Evidence Intake (streaming vault storage, SHA-256 verification, working-copy separation, append-only chain of custody, transfer & acknowledgement workflow).
- **Phase 5**: Evidence Ingestion, Parsing & Normalisation Engine (CSV/XLSX/JSON/structured-PDF readers, CDR/IPDR/CAF/BANK/UPI/TOWER parsers, column alias/ambiguity detection, provenance-preserving normalisation, quarantine, non-destructive duplicate detection, coverage manifest, and synthetic Operation Nila dataset).
- **Phase 6**: Deterministic Investigation Intelligence Engine (Entity Resolution + Identity Lifecycle Ledger + RapidFuzz candidate matching, CGNAT/timezone/tower-aware Cross-Record Correlation, Pandas/NetworkX Pattern Detection, Investigation Guidance, and React Flow Evidence Graph).
- **Phase 7**: APCI Reasoning & Proof-Carrying Claims (Proof-Carrying Claim Engine, Assumption Ledger, deterministic Interpretation Sweep, `ROBUST`/`FRAGILE`/`BLOCKED` classifier, Semantic Ceiling evaluator, Counter-Evidence collector, Claim Verifier, selective reassessment with immutable `ClaimVersion` snapshots, and Assumption Unlock Value (AUV) prioritisation).
- **Phase 8**: Local AI Investigation Assistant (deterministic query understanding & entity extraction, Investigation Tool Router, evidence-grounded response generator with APCI semantic-ceiling & robustness verification, case-scoped conversation persistence, and optional `LocalLLMProvider` interface defaulting to `NullLocalLLMProvider`).
- **Phase 9**: Intelligent Investigation Report Generation (`INVESTIGATION_SUMMARY`, `DIGITAL_EVIDENCE_ANALYSIS`, and `APCI_INTELLIGENCE` multi-page ReportLab PDFs with immutable versioning, SHA-256 verification, and audit logging).
- **Phase 10**: Final integration, security & audit hardening, cross-case isolation & E2E verification, and [DEMO_GUIDE.md](DEMO_GUIDE.md).

## Local Development Setup (Windows PowerShell)

### Option A: Automated Portable Setup (Recommended)

1. Ensure **Python 3.12+**, **Node.js (LTS)**, and **PostgreSQL 16.9** are installed.
2. If transferring existing data, place `transfer_package/` in the project root (see [DATABASE_TRANSFER.md](DATABASE_TRANSFER.md)).
3. Run first-time setup:
   ```powershell
   .\setup_aegis.ps1
   ```
4. Launch PostgreSQL, FastAPI (`127.0.0.1:8000`), and Vite (`127.0.0.1:5173`) with one command:
   ```powershell
   .\Start-AEGIS.ps1
   ```

### Option B: Manual Setup

1. Ensure PostgreSQL is running on `127.0.0.1:5433` with database `aegis_ci`.
2. Run `.\scripts\configure_env.ps1` (or copy `backend\.env.example` to `backend\.env` and set `JWT_SECRET_KEY` and `DATABASE_URL`).
3. Backend:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   alembic upgrade head
   python -m app.seed.seed_users
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
4. Frontend:
   ```powershell
   cd frontend
   npm install
   npm run dev -- --host 127.0.0.1 --port 5173
   ```

See [GITHUB_SETUP.md](GITHUB_SETUP.md) for pushing to GitHub without leaking secrets or runtime data.
