# AEGIS-CI — Submission Coverage Map (Section F)

Maps each of the nine submission requirements under **F. Submission Requirements** to where it is evidenced in this repository, its current status, and how to verify it.

| # | Requirement | Status | Evidence in repo | How to verify |
|---|-------------|--------|------------------|---------------|
| F.1 | Working application and source code | Complete | `backend/` (FastAPI + SQLAlchemy + Alembic), `frontend/` (React + Vite + Tailwind), `docs/PLATFORM_CONNECTORS.md` | Backend: `cd backend && .venv\Scripts\python.exe -m pytest` → 34 passed. Frontend: `cd frontend && npm run build` → TypeScript + Vite build OK (`dist/`). |
| F.2 | Installation and deployment instructions | Complete | `README.md` (Options A & B), `DEMO_GUIDE.md` (offline startup), `setup_aegis.ps1`, `Start-AEGIS.ps1`, `GITHUB_SETUP.md`, `DATABASE_TRANSFER.md`, `backend/.env.example` | Follow `README.md` "Local Development Setup"; health check `GET /api/v1/health` returns database connected. |
| F.3 | Implemented platform connectors and integration documentation | Complete | `docs/PLATFORM_CONNECTORS.md`; connectors: `backend/app/services/parsing/{readers,column_mapper,parsers,normalizer,runner}.py` | CDR/IPDR/CAF/BANK/UPI/TOWER parsers, SHA-256 intake, working copies, quarantine, duplicate detection, coverage manifest + gap detection documented and exercised by `tests/test_phase5_parsing.py`. |
| F.4 | Details of APIs, permissions and external services used | Complete | `docs/API_PERMISSIONS_EXTERNAL_SERVICES.md`; auth `backend/app/core/security.py`; RBAC `backend/app/core/permissions.py` | JWT (HttpOnly cookie + Bearer), Argon2id, login throttling, revocation blocklist; RBAC matrix COMPLAINANT/IO/ADMIN; no external services (offline, `NullLocalLLMProvider`). |
| F.5 | Evidence of successful end-to-end live integrations | Complete | `backend/tests/test_phase10_e2e_security.py`; `IMPLEMENTATION_STATUS.md` ("17-step E2E verified; 34 pytest tests pass"); `storage/report_outputs/` (versioned PDFs) | Run the full test suite — 34 tests pass, including cross-case isolation (IO/Admin cannot reach other cases) and path-traversal blocking on vault/report file resolution. |
| F.6 | Demonstration accounts and authorized test environment | Complete | `demo_credentials.local.txt` (gitignored, local only), `DEMO_GUIDE.md` §2, `backend/app/seed/seed_users.py` | 5 seeded accounts (2 complainant, 2 IO, 1 admin); idempotent seeding; 17-step Operation Nila demo sequence in `DEMO_GUIDE.md` §3. |
| F.7 | Sample conversation records and extracted intelligence | Complete | `docs/samples/operation_nila_sample_conversation.json` + `.md` | Full case-scoped assistant conversation (5 turns incl. a prompt-injection attempt that was answered as a normal query, not obeyed), with extracted entities, tools executed, findings, evidence/claim refs, APCI claims and AUV rankings from a live Operation Nila case. |
| F.8 | Example investigation report | Complete | `storage/report_outputs/` — versioned ReportLab PDFs (`_v1`, `_v2` with SHA-256), e.g. per-case folders with `INVESTIGATION_SUMMARY`, `DIGITAL_EVIDENCE_ANALYSIS`, `APCI_INTELLIGENCE` | Generate via UI at `/police/cases/:id/reports` or API `POST/GET /api/v1/police/cases/{id}/reports`; PDFs carry SHA-256 verification and immutable versioning (`tests/test_phase9_reports.py`). |
| F.9 | Known limitations and outstanding access requirements | Complete | `DEMO_GUIDE.md` §4 (Known Limitations); `docs/PLATFORM_CONNECTORS.md` §5; `docs/API_PERMISSIONS_EXTERNAL_SERVICES.md` §3 | Synthetic data only; no NCRP/1930/bank/telecom connections; no `.xls` OCR or scanned-PDF OCR; deterministic assistant (no bundled LLM weights); AUV is a heuristic, not a guilt score. |

## Verification summary (this session)

- Backend test suite: **34 passed** (`backend/.venv\Scripts\python.exe -m pytest`).
- Frontend build: **OK** (`npm run build`, TypeScript + Vite).
- Sample conversation record generated end-to-end against the local PostgreSQL database and written to `docs/samples/`.
