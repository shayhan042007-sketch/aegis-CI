# AEGIS-CI — Platform Connectors & Integration Documentation

**Requirement F.3 — Implemented platform connectors and integration documentation.**

AEGIS-CI is a local-first, offline investigation platform. It has no live connections to external telecom operators, banks, payment networks, NCRP, or the 1930 helpline. All "connectors" are deterministic, local file ingest connectors that parse investigator-supplied evidence exports into a normalized, provenance-preserving event model. No external API keys, credentials, or network calls are required.

## 1. Connectors overview

| Connector | Parser type | File formats | Source (synthetic demo) | Records normalized |
|-----------|-------------|--------------|-------------------------|--------------------|
| CDR connector | `CDR` | `.csv` | `demo_data/operation_nila/SYNTHETIC_operation_nila_cdr.csv` | Call detail records (caller, callee, start/end, duration, IMEI, IMSI, cell towers, location area) |
| IPDR connector | `IPDR` | `.csv` | `SYNTHETIC_operation_nila_ipdr.csv` | IP detail records (source/dest IP, ports, protocol, bytes, session duration) |
| CAF connector | `CAF` | `.csv` | `SYNTHETIC_operation_nila_caf.csv` | Customer Acquisition Forms (subscriber identity, ID documents, address, activation) |
| BANK connector | `BANK` | `.xlsx` | `SYNTHETIC_operation_nila_bank.xlsx` | Bank statement transactions (date, debit/credit, balance, counterparty, narration, UTR) |
| UPI connector | `UPI` | `.csv` | `SYNTHETIC_operation_nila_upi.csv` | UPI transactions (sender/receiver VPA, transaction ID, amount, timestamp, status) |
| TOWER connector | `TOWER` | `.csv` | `SYNTHETIC_operation_nila_tower.csv` | Tower/location records (cell ID, LAC, latitude/longitude, signal strength, timestamp) |

Parser version: `1.0.0` (`PARSER_VERSION` in `backend/app/services/parsing/parsers.py`). Parsers are deterministic — identical input always yields identical output, fingerprints, and conclusions.

## 2. Ingestion flow (per evidence file)

1. **Upload** — `POST /api/v1/police/cases/{case_id}/evidence` (IO role only). Multipart upload with title, category, evidence type, source organization, and received date.
2. **Validation at intake** — SHA-256 hash of the uploaded file is computed and stored; magic-byte inspection confirms the file type matches the declared extension (e.g., a `.csv` that is actually an executable is rejected). The original file is stored read-only in the evidence vault (`storage/evidence_vault`, configured via `EVIDENCE_VAULT_DIR`). Originals are never modified.
3. **Working copy** — A byte-identical working copy is created from the vault for parsing (`create_working_copy_file`). All parsing happens on the working copy; the vault original is immutable.
4. **Parsing run** — `POST /api/v1/police/evidence/{evidence_id}/process` with `parser_type`. Runs synchronously when `run_synchronously=true`. Each run is recorded as an `EvidenceProcessingRun` with full audit logging.
5. **Reading** — `read_evidence_table` parses the file by extension (CSV or XLSX). Scanned PDFs with insufficient extractable text are marked `requires_ocr_review` and failed safely without inventing data. Legacy `.xls` binary files are not supported.
6. **Column mapping & ambiguity detection** — `build_column_mapping_preview` maps source columns to canonical fields per parser type. Ambiguous column names are surfaced for IO review; a run cannot complete with missing required canonical fields.
7. **Row-level parsing** — `parse_row` normalizes timestamps (to UTC with timezone-assumption tracking), phone numbers, IPs, ports, amounts (Decimal), coordinates, and identifiers. Each row receives a validation status: `VALID`, `VALID_WITH_WARNINGS`, or `QUARANTINED`.
8. **Quarantine** — Malformed rows are stored as `RejectedRow` (original row data + validation errors + warnings). They are never silently dropped; the investigator sees exactly which rows were quarantined and why.
9. **Normalized events** — Valid rows become `NormalizedEvent` records with raw and normalized values, fingerprint, and normalized payload JSONB.
10. **Non-destructive duplicate detection** — Canonical SHA-256 fingerprints detect exact duplicates within the run and across prior imports in the same case. Duplicates are logged as `DuplicateCandidate` records; the original event is preserved and no data is deleted.
11. **Coverage manifest & gap detection** — A `CoverageManifest` is built per run: requested vs observed time range, row counts (valid/warning/quarantine/duplicate), missing required fields, and detected gaps. Gaps use a 48-hour threshold (e.g., the Operation Nila CDR set exhibits a documented 14-day coverage gap). Classification: `UNKNOWN_COVERAGE`, `EXPLICIT_GAPS_DETECTED`, `CONFIRMED_COVERAGE`, or `OBSERVED_RANGE_ONLY`. Note on the manifest: "Missing records do not prove absence of activity."

## 3. Downstream use of normalized records

Normalized events feed the Phase 5–9 pipelines, all deterministic and offline:

- **Entity Resolution & Identity Lifecycle Ledger** — phone/IP/identity clustering with reissued-number conflict detection (conflicts are flagged, never auto-merged).
- **Cross-Record Correlation** — CGNAT/timezone/tower-aware correlation with attribution grades (`GRADE_A` … `GRADE_C_UNCERTAIN`); CGNAT-shared IPs without source ports yield candidate pools, not positive attribution.
- **Pattern Detection** — nodal/escrow narration, balance-proportionality notices, coverage-gap limitations.
- **Evidence Graph** — React Flow graph of entities and relations (light theme).
- **APCI Claims** — proof-carrying claims with `ROBUST` / `FRAGILE` / `BLOCKED` classifier, assumption ledger, counter-evidence, and selective reassessment with immutable `ClaimVersion` snapshots.
- **Investigation Reports** — ReportLab PDFs (`INVESTIGATION_SUMMARY`, `DIGITAL_EVIDENCE_ANALYSIS`, `APCI_INTELLIGENCE`) with SHA-256 verification and immutable versioning.

## 4. Configuration

Parsing behavior is controlled per run via `config_snapshot`: `column_mapping` (manual override of auto-mapping), `default_timezone`, `default_currency`, `requested_start`, `requested_end`. Gap threshold constant: `GAP_THRESHOLD_HOURS = 48.0` in `backend/app/services/parsing/runner.py`.

## 5. Key files

- `backend/app/services/parsing/readers.py` — CSV/XLSX table readers
- `backend/app/services/parsing/column_mapper.py` — canonical field mapping and ambiguity detection
- `backend/app/services/parsing/parsers.py` — CDR/IPDR/CAF/BANK/UPI/TOWER row parsers + fingerprints
- `backend/app/services/parsing/normalizer.py` — timestamp/IP/phone/amount/coordinate normalization
- `backend/app/services/parsing/runner.py` — run execution, quarantine, duplicate detection, coverage manifest
- `backend/app/services/evidence_vault.py` — read-only vault storage + working copies + path-traversal blocking
- `backend/app/api/v1/police_evidence.py` — evidence upload API
- `backend/app/api/v1/police_parsing.py` — processing run API
