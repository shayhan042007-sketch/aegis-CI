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
- **M1 FlowSAGE**: Local case-graph model and investigator suggestion path with bounded inference, graph snapshot fingerprint, and evidence/event provenance.
- **M2.1–M2.3 Lead Ranking**: Reproducible synthetic candidate dataset, identifier-free feature schema, CPU LightGBM ranker, held-out synthetic evaluation, and model-aligned Tree SHAP explanations. Synthetic evaluation does not establish real-world accuracy.
- **M2.4 Investigator Lead Ranking**: Separate read-only lead-ranking suggestions endpoint and investigator UI, with score, SHAP contributions, source references, model/schema versions, and explicit `UNVERIFIED INVESTIGATIVE LEAD` labeling. Suggestions never confirm relationships; investigators retain all review and decision authority.
- **M2.5 Investigator Lead Triage**: Append-only, idempotent investigator dispositions (`investigating`, `useful`, `not_actionable`, `deferred`) with score/explanation/provenance snapshots, model artifact SHA-256 and graph snapshot identity. Changed graphs or model artifacts require refreshed suggestions. Dispositions never confirm relationships or establish identity or guilt.
- **M2.6 Multi-Model Intelligence Fusion**: Separate unified suggestions view combines FlowSAGE and LightGBM scores using configurable weighted fusion, matches stable case entity references, and identifies model agreement, score disagreement, or single-model candidates. Individual explanations, provenance and graph snapshot hashes remain visible. Model agreement is not proof; investigator authority is unchanged.
- **M2.7 Intelligence Quality and Model Monitoring**: Administrator-only read-only monitoring reports model versions, schema compatibility and artifact SHA-256 validation, aggregate inference successes/failures/latencies/candidate counts, model agreement, and append-only investigator disposition proportions. Newly trained artifacts pin their weight-file digest; legacy artifacts remain load-validated and display an unpinned integrity state. New LightGBM artifacts include aggregate training feature quantiles for configurable PSI drift alerts; older artifacts show baseline unavailable. Metrics are process-local and reset when an API worker restarts. Drift describes feature-distribution change only and does not establish outcome performance; investigator dispositions are usefulness assessments, not ground-truth labels.
- **M2.8 Deployment operations**: A Docker Compose single-host stack, non-root API/frontend containers, PostgreSQL/runtime volumes, secure production cookie and secret checks, proxy rate limiting, structured logs, liveness/readiness probes, model artifact directory checks, and backup/restore/migration/demo guidance are available. Production readiness remains unverified until target-host TLS, PostgreSQL migration/restore, and operational security validation pass. See [Deployment and Operations](docs/DEPLOYMENT_OPERATIONS.md).
- **M3 Behaviour Shift**: Separate case-authorized, read-only temporal advisory compares available event frequency, UTC timing, activity categories, and observed sequence transitions against a chronological baseline. Missing timestamps are counted and excluded; each suggestion includes baseline/recent windows, severity, source event/evidence IDs, and limitations. A shift is a review prompt, never proof of criminal activity.
- **M4 Gap Predictor**: Separate case-authorized, read-only advisory inspects evidence categories, processing coverage manifests, normalized events and transaction identifiers, relationship review state, and current APCI claim verification. It prioritizes confirmed versus potential coverage, timeline, transaction, relationship, and claim gaps with rationale and source references. Potential gaps explicitly account for unavailable data; no case or evidence state is changed. See [M3/M4 technical notes and synthetic checks](docs/BEHAVIOUR_SHIFT_GAP_PREDICTOR.md).
- **M3 End-to-End Investigation Intelligence Integration**: APCI surfaces unified FlowSAGE/LightGBM leads as read-only investigator review context with individual scores, explanations, graph snapshots and source evidence links. Investigators inspect evidence and chain-of-custody, then independently manage dispositions and APCI verification; ML predictions never become claims or verification automatically. Reproduce the synthetic model-backed workflow using [DEMO_GUIDE.md](DEMO_GUIDE.md) and `python -m app.seed.train_synthetic_demo_models`. Synthetic artifacts and their metrics do not establish real-world accuracy.
- **M4 Final system validation & hackathon demonstration**: The Windows setup/start scripts, synthetic Operation Nila evidence path, model artifact preparation, and end-to-end investigator sequence are documented in [DEMO_GUIDE.md](DEMO_GUIDE.md). Focused backend tests and the frontend production build are the validation baseline; a live PostgreSQL-backed workflow must be run on the demonstration machine. This project remains a local synthetic-data prototype, not a production deployment certification.
- **M5 Tamil Name Twin**: A separate read-only, case-authorized advisory endpoint compares Tamil-script, Latin-transliterated, and mixed-script subscriber names using Unicode normalization, transliteration-key character/token similarity, and an approximate phonetic key. Suggestions retain entity IDs and event/evidence provenance, show component reasons and score categories, and never merge or confirm identities. See [Tamil Name Twin notes](docs/TAMIL_NAME_TWIN.md) for thresholds, synthetic evaluation fixtures, and limits.
- **M6 Scam Typology Router**: A separate case-scoped hybrid rules router ranks eight Indian cybercrime typologies from complaint cues plus existing normalized events, graph relationships, correlations, and pattern summaries. It returns supporting, missing, and contradictory indicators, source provenance, and versioned scores. IO decisions are append-only snapshot reviews; they do not accuse, confirm guilt, modify evidence, or alter relationships. See [Scam Typology Router notes](docs/SCAM_TYPOLOGY_ROUTER.md) for scoring, fixtures, and limitations.
- **M7 MO Fingerprint**: A separate read-only advisory view compares versioned, privacy-conscious operational fingerprints across cases actively assigned to the same investigator. Weighted comparisons expose shared and differing stages, payment/contact patterns, timing, graph features, provenance, and incomplete dimensions. No cases, entities, or relationships are linked; similarity does not establish common offenders, identity, or guilt. See [MO Fingerprint notes](docs/MO_FINGERPRINT.md) for construction, synthetic fixture checks, and limitations.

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
