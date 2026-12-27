import io
import uuid
from decimal import Decimal
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.seed.operation_nila import DEMO_DIR, generate_operation_nila_files
from app.services.parsing.column_mapper import build_column_mapping_preview
from app.services.parsing.normalizer import (
    normalize_amount,
    normalize_ip,
    normalize_phone,
    normalize_port,
    normalize_timestamp,
)

client = TestClient(app)


def _login(email: str, password: str, portal: str = "complainant") -> dict[str, str]:
    path = "/api/v1/auth/complainant/login" if portal == "complainant" else "/api/v1/auth/police/login"
    res = client.post(path, json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_case_as_io1() -> tuple[str, dict[str, str], dict[str, str]]:
    c1 = _login("complainant1@example.test", "AegisComp1!2026")
    io1 = _login("io1@example.test", "AegisIo1!2026", portal="police")
    io2 = _login("io2@example.test", "AegisIo2!2026", portal="police")

    comp = client.post(
        "/api/v1/complainant/complaints",
        json={
            "address": "10 Synthetic Road, Theni",
            "district": "Theni",
            "state": "Tamil Nadu",
            "category": "Digital Arrest / Impersonation",
            "incident_datetime": "2026-12-01T10:00:00Z",
            "incident_description": "Synthetic Operation Nila complaint for Phase 5 parsing tests.",
            "idempotency_key": uuid.uuid4().hex,
        },
        headers=c1,
    ).json()
    case_res = client.post(f"/api/v1/police/complaints/{comp['id']}/create-case", headers=io1).json()
    return case_res["id"], io1, io2


def _upload_evidence(
    case_id: str,
    headers: dict[str, str],
    filename: str,
    content: bytes,
    mime: str,
    category: str,
    ev_type: str,
) -> dict:
    res = client.post(
        f"/api/v1/police/cases/{case_id}/evidence",
        data={
            "title": f"Synthetic {ev_type}",
            "category": category,
            "evidence_type": ev_type,
            "description": "Synthetic Operation Nila evidence file.",
            "source_organization": "Demo Provider",
            "date_received": "2026-12-20T09:00:00Z",
            "receiving_officer_name": "Inspector Aravindhan R",
        },
        files={"file": (filename, content, mime)},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_normalisation_rules_unit():
    # Indian phone numbers
    assert normalize_phone("+91 98765-43210").normalized == "+919876543210"
    assert normalize_phone("09876543210").normalized == "+919876543210"
    assert normalize_phone("12345").valid is False

    # Timezone ambiguity vs explicit
    amb = normalize_timestamp("2026-12-01 11:05:00")
    assert amb.uncertain is True
    assert amb.utc_dt is None

    ist = normalize_timestamp("2026-12-01 11:05:00", configured_timezone="Asia/Kolkata")
    assert ist.uncertain is False
    assert ist.utc_dt.hour == 5 and ist.utc_dt.minute == 35

    # Decimal financial amounts (no float)
    amt = normalize_amount("₹1,82,00,000.50")
    assert amt.valid is True
    assert amt.decimal_value == Decimal("18200000.50")
    assert amt.currency == "INR"
    assert normalize_amount("ABC").valid is False

    # IP & ports
    assert normalize_ip("198.51.100.25").canonical == "198.51.100.25"
    assert normalize_ip("999.999.1.1").valid is False
    assert normalize_port("70000")[1] is not None
    assert normalize_port("443") == (443, None)


def test_column_alias_and_ambiguity_detection():
    # Ambiguous headers for calling_number ("MSISDN" and "A_PARTY" both present)
    prev = build_column_mapping_preview("CDR", ["MSISDN", "A_PARTY", "B_PARTY", "CALL_START"])
    assert prev.is_ready is False
    assert "calling_number" in prev.ambiguous_fields
    assert set(prev.ambiguous_fields["calling_number"]) == {"MSISDN", "A_PARTY"}

    # Manual disambiguation resolves it
    prev_resolved = build_column_mapping_preview(
        "CDR",
        ["MSISDN", "A_PARTY", "B_PARTY", "CALL_START"],
        manual_mapping={"calling_number": "A_PARTY"},
    )
    assert prev_resolved.is_ready is True


def test_operation_nila_end_to_end_parsers_quarantine_duplicates_coverage():
    generate_operation_nila_files()
    case_id, io1, io2 = _create_case_as_io1()

    # 1. CDR CSV: 5 rows -> 2 valid/warn, 2 quarantined, 14-day gap detected, original hash unchanged
    cdr_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_cdr.csv").read_bytes()
    cdr_ev = _upload_evidence(case_id, io1, "cdr.csv", cdr_bytes, "text/csv", "TELECOM", "CDR")

    # Unassigned IO2 cannot preview or process
    assert (
        client.post(
            f"/api/v1/police/evidence/{cdr_ev['id']}/mapping-preview",
            json={"parser_type": "CDR"},
            headers=io2,
        ).status_code
        == 403
    )

    cdr_run = client.post(
        f"/api/v1/police/evidence/{cdr_ev['id']}/process",
        json={"parser_type": "CDR", "run_synchronously": True},
        headers=io1,
    ).json()
    assert cdr_run["status"] == "COMPLETED"
    assert cdr_run["total_rows"] == 5
    assert cdr_run["quarantined_rows"] == 2
    assert cdr_run["warning_rows"] == 1  # Ambiguous timezone row

    cov = client.get(f"/api/v1/police/processing-runs/{cdr_run['id']}/coverage", headers=io1).json()
    assert cov["coverage_classification"] == "EXPLICIT_GAPS_DETECTED"
    assert len(cov["detected_gaps"]) == 1
    assert cov["detected_gaps"][0]["duration_hours"] > 300  # ~14 day gap

    quar = client.get(f"/api/v1/police/processing-runs/{cdr_run['id']}/quarantine", headers=io1).json()
    assert len(quar) == 2

    evts = client.get(
        f"/api/v1/police/processing-runs/{cdr_run['id']}/normalized-events", headers=io1
    ).json()
    assert all(e["source_row_number"] > 0 for e in evts)

    # Original hash remains intact
    ver = client.post(f"/api/v1/police/evidence/{cdr_ev['id']}/verify-integrity", headers=io1).json()
    assert ver["result"] == "VERIFIED"

    # 2. XLSX CDR test
    xlsx_buf = io.BytesIO()
    pd.DataFrame(
        [{"A_PARTY": "9000010001", "B_PARTY": "9000010002", "CALL_START": "2026-12-16 10:00:00+05:30"}]
    ).to_excel(xlsx_buf, index=False)
    xlsx_ev = _upload_evidence(
        case_id,
        io1,
        "cdr.xlsx",
        xlsx_buf.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "TELECOM",
        "CDR",
    )
    xlsx_run = client.post(
        f"/api/v1/police/evidence/{xlsx_ev['id']}/process",
        json={"parser_type": "CDR", "run_synchronously": True},
        headers=io1,
    ).json()
    assert xlsx_run["status"] == "COMPLETED"
    assert xlsx_run["valid_rows"] == 1

    # 3. IPDR CSV (missing source port warning + invalid IP quarantine)
    ipdr_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_ipdr.csv").read_bytes()
    ipdr_ev = _upload_evidence(case_id, io1, "ipdr.csv", ipdr_bytes, "text/csv", "TELECOM", "IPDR")
    ipdr_run = client.post(
        f"/api/v1/police/evidence/{ipdr_ev['id']}/process",
        json={"parser_type": "IPDR", "run_synchronously": True},
        headers=io1,
    ).json()
    assert ipdr_run["status"] == "COMPLETED"
    assert ipdr_run["warning_rows"] == 1
    assert ipdr_run["quarantined_rows"] == 1

    # 4. CAF CSV (reissued number)
    caf_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_caf.csv").read_bytes()
    caf_ev = _upload_evidence(case_id, io1, "caf.csv", caf_bytes, "text/csv", "TELECOM", "CAF")
    caf_run = client.post(
        f"/api/v1/police/evidence/{caf_ev['id']}/process",
        json={"parser_type": "CAF", "run_synchronously": True},
        headers=io1,
    ).json()
    assert caf_run["status"] == "COMPLETED"
    assert caf_run["valid_rows"] == 3

    # 5. BANK XLSX (duplicate transaction + malformed amount quarantine)
    bank_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_bank.xlsx").read_bytes()
    bank_ev = _upload_evidence(
        case_id,
        io1,
        "bank.xlsx",
        bank_bytes,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "FINANCIAL",
        "Bank Statements",
    )
    bank_run = client.post(
        f"/api/v1/police/evidence/{bank_ev['id']}/process",
        json={"parser_type": "BANK", "run_synchronously": True},
        headers=io1,
    ).json()
    assert bank_run["status"] == "COMPLETED"
    assert bank_run["duplicate_rows"] == 1
    assert bank_run["quarantined_rows"] == 1

    dups = client.get(f"/api/v1/police/processing-runs/{bank_run['id']}/duplicates", headers=io1).json()
    assert len(dups) == 1
    assert dups[0]["duplicate_kind"] == "EXACT_DUPLICATE"

    # 6. UPI CSV & TOWER CSV
    upi_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_upi.csv").read_bytes()
    upi_ev = _upload_evidence(
        case_id, io1, "upi.csv", upi_bytes, "text/csv", "FINANCIAL", "UPI Transaction Records"
    )
    upi_run = client.post(
        f"/api/v1/police/evidence/{upi_ev['id']}/process",
        json={"parser_type": "UPI", "run_synchronously": True},
        headers=io1,
    ).json()
    assert upi_run["status"] == "COMPLETED"
    assert upi_run["valid_rows"] == 1

    tower_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_tower.csv").read_bytes()
    tower_ev = _upload_evidence(
        case_id, io1, "tower.csv", tower_bytes, "text/csv", "TELECOM", "Tower / Location Records"
    )
    tower_run = client.post(
        f"/api/v1/police/evidence/{tower_ev['id']}/process",
        json={"parser_type": "TOWER", "run_synchronously": True},
        headers=io1,
    ).json()
    assert tower_run["status"] == "COMPLETED"
    assert tower_run["valid_rows"] == 1


def test_processing_failure_and_safe_retry():
    case_id, io1, _ = _create_case_as_io1()
    bad_csv = b"UNKNOWN_COL_A,UNKNOWN_COL_B\n1,2\n"
    ev = _upload_evidence(case_id, io1, "bad.csv", bad_csv, "text/csv", "TELECOM", "CDR")

    failed = client.post(
        f"/api/v1/police/evidence/{ev['id']}/process",
        json={"parser_type": "CDR", "run_synchronously": True},
        headers=io1,
    ).json()
    assert failed["status"] == "FAILED"
    assert "Column mapping incomplete" in failed["error_message"]

    retried = client.post(
        f"/api/v1/police/processing-runs/{failed['id']}/retry?run_synchronously=true",
        headers=io1,
    )
    assert retried.status_code == 200
    assert retried.json()["id"] != failed["id"]


def test_smart_parser_autodetect_and_batch_auto_process():
    generate_operation_nila_files()
    case_id, io1, _ = _create_case_as_io1()

    # Upload tower.csv mistakenly tagged as CAF -> mapping-preview with parser_type=null auto-detects TOWER
    tower_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_tower.csv").read_bytes()
    tower_ev = _upload_evidence(case_id, io1, "tower.csv", tower_bytes, "text/csv", "TELECOM", "CAF")
    prev = client.post(
        f"/api/v1/police/evidence/{tower_ev['id']}/mapping-preview",
        json={"parser_type": None},
        headers=io1,
    )
    assert prev.status_code == 200
    assert prev.json()["parser_type"] == "TOWER"
    assert prev.json()["is_ready"] is True

    # Upload remaining files and batch auto-process all in 1 click
    cdr_bytes = (DEMO_DIR / "SYNTHETIC_operation_nila_cdr.csv").read_bytes()
    _upload_evidence(case_id, io1, "cdr.csv", cdr_bytes, "text/csv", "TELECOM", "CDR")

    batch = client.post(f"/api/v1/police/cases/{case_id}/evidence/auto-process-all", headers=io1)
    assert batch.status_code == 200
    runs = batch.json()
    assert len(runs) == 2
    assert {r["parser_type"] for r in runs} == {"TOWER", "CDR"}
    assert all(r["status"] == "COMPLETED" for r in runs)
