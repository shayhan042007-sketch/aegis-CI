# AEGIS-CI — APIs, Permissions & External Services

**Requirement F.4 — Details of APIs, permissions and external services used.**

## 1. API surface

- **Base URL (local dev):** `http://127.0.0.1:8000`
- **Health check:** `GET /api/v1/health` → `{"api_status":"ok","database_status":"connected","version":"0.1.0"}`
- **Framework:** FastAPI (Python 3.12), SQLAlchemy 2.0 ORM, Alembic migrations, PostgreSQL 16.9 on `127.0.0.1:5433`, database `aegis_ci`.
- **Frontend:** React + TypeScript + Tailwind, Vite dev server on `http://127.0.0.1:5173`; CORS restricted to `127.0.0.1:5173` and `localhost:5173` (`CORS_ORIGINS`).

### Endpoint groups

| Module | Base path | Summary |
|--------|-----------|---------|
| Health | `/api/v1/health` | API + database status |
| Auth | `/api/v1/auth/complainant/login`, `/api/v1/auth/police/login` | Argon2id password verify; JWT access token (Bearer; HttpOnly cookie supported); login throttling (5 attempts, 15-min lockout); token revocation blocklist |
| Complainant | `/api/v1/complainant/*` | Complaint submission (6-step wizard), SHA-256 + magic-byte attachment validation, reference numbers (`AEGIS-CMP-2026-XXXXXX`), status timeline, additional-information responses |
| Police queue | `/api/v1/police/complaints/*` | Review queue: search/filter/sort/pagination, internal notes (not visible to complainant), info requests, accept/reject, explicit case creation (`TN-CYB-2026-XXXXXX`) |
| Cases | `/api/v1/police/cases/*` | Case dashboard, lifecycle status history, confidential investigation notes |
| Admin | `/api/v1/admin/*` | IO assignment/reassignment (assignment history preserved), audit trail |
| Evidence | `/api/v1/police/cases/*/evidence` | Streaming vault intake, SHA-256 integrity, working copies, append-only chain of custody, transfers & acknowledgements |
| Parsing | `/api/v1/police/evidence/*/process` | CDR/IPDR/CAF/BANK/UPI/TOWER parsing, quarantine, duplicate detection, coverage manifest |
| Intelligence | `/api/v1/police/cases/*/intelligence/*` | Entity resolution, identity lifecycle ledger, correlations, patterns, guidance, evidence graph |
| APCI | `/api/v1/police/cases/*/apci/*` | Proof-carrying claims, assumption ledger, semantic ceiling, counter-evidence, verifier, selective reassessment, AUV |
| Assistant | `/api/v1/police/cases/*/assistant/*` | Case-scoped conversations, deterministic query understanding, tool router, grounded responses, prompt-injection resistance |
| Reports | `/api/v1/police/cases/*/reports` | ReportLab multi-page PDFs: `INVESTIGATION_SUMMARY`, `DIGITAL_EVIDENCE_ANALYSIS`, `APCI_INTELLIGENCE`; immutable versioning, SHA-256 verification |

## 2. Authentication & permissions

- **Password hashing:** Argon2id (`backend/app/core/security.py`).
- **Session:** JWT access token, 30-minute expiry; HS256; revocable via blocklist (`revoked_tokens`).
- **RBAC roles:** `COMPLAINANT`, `IO` (Investigating Officer), `ADMIN`. Guards are FastAPI dependencies (`require_io`, `verify_io_case_access`, etc. in `backend/app/core/permissions.py`).
- **Cross-case isolation:** An IO can only access cases assigned to them; Admin cannot read confidential case content (evidence, intelligence, APCI claims, assistant conversations, reports). Verified by `test_cross_case_isolation_across_all_modules`.
- **Audit:** Append-only hash-chained `audit_logs` with a database trigger; every auth, case, evidence, processing, claim, assistant, and report action is recorded.

### RBAC matrix

| Action | COMPLAINANT | IO (assigned) | ADMIN |
|--------|-------------|---------------|-------|
| Submit/view own complaints | ✅ | — | — |
| Review queue & case creation | — | ✅ (own queue) | ✅ |
| Case lifecycle & confidential notes | — | ✅ (assigned cases) | ✅ (meta only) |
| Assign/reassign IO | — | — | ✅ |
| Evidence intake & processing | — | ✅ (assigned cases) | — |
| Intelligence & APCI | — | ✅ (assigned cases) | — |
| Assistant conversations | — | ✅ (assigned cases) | — |
| Generate/download reports | — | ✅ (assigned cases) | — |
| Audit trail | — | — | ✅ |

## 3. External services

AEGIS-CI is **offline and local-first**. The following are **not** integrated and are not required for operation:

- **NCRP / 1930 helpline** — no connection.
- **Banks / payment networks** — bank records are ingested only as investigator-supplied `.xlsx/.csv` exports via the BANK/UPI connectors.
- **Telecom operators** — CDR/IPDR/CAF/TOWER data is ingested only as investigator-supplied exports via the file connectors.
- **External LLMs / AI APIs** — the assistant defaults to `NullLocalLLMProvider` (deterministic intent classification + template rendering). A `LocalLLMProvider` interface exists for optional local model wiring; no model weights are bundled and no GPU is required.
- **Cloud services** — nothing is sent off the workstation. Storage is local disk (`EVIDENCE_VAULT_DIR`, `REPORT_OUTPUTS_DIR`); database is local PostgreSQL.

## 4. Local storage paths

- Evidence vault: `../storage/evidence_vault` (read-only originals + working copies)
- Report outputs: `../storage/report_outputs` (versioned PDFs with SHA-256)
- PostgreSQL data/logs: `storage/pg_data`, `storage/pg_logs` (per `DEMO_GUIDE.md`)
- Configured in `backend/.env` (created from `backend/.env.example` at setup; `.env` is gitignored and never committed)
