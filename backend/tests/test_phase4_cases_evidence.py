import hashlib
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.db.session import SessionLocal
from app.main import app
from app.models.audit import AuditLog
from app.models.evidence import EvidenceRecord
from app.services.evidence_vault import resolve_vault_file

client = TestClient(app)


def _login(email: str, password: str, portal: str = "complainant") -> dict[str, str]:
    path = "/api/v1/auth/complainant/login" if portal == "complainant" else "/api/v1/auth/police/login"
    res = client.post(path, json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_case_as_io1() -> tuple[str, str, dict[str, str], dict[str, str], dict[str, str], dict[str, str]]:
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    io1_headers = _login("io1@example.test", "AegisIo1!2026", portal="police")
    io2_headers = _login("io2@example.test", "AegisIo2!2026", portal="police")
    admin_headers = _login("admin@example.test", "AegisAdmin!2026", portal="police")

    comp_res = client.post(
        "/api/v1/complainant/complaints",
        json={
            "address": "42 Lake View, Theni",
            "district": "Theni",
            "state": "Tamil Nadu",
            "category": "Digital Arrest / Impersonation",
            "incident_datetime": "2026-12-21T10:00:00Z",
            "incident_description": "Synthetic fraud complaint for Phase 4 case and evidence testing.",
            "amount_lost": 300000,
            "idempotency_key": uuid.uuid4().hex,
        },
        headers=c1_headers,
    )
    assert comp_res.status_code == 201
    complaint_id = comp_res.json()["id"]

    case_res = client.post(f"/api/v1/police/complaints/{complaint_id}/create-case", headers=io1_headers)
    assert case_res.status_code == 201
    case_id = case_res.json()["id"]
    return complaint_id, case_id, c1_headers, io1_headers, io2_headers, admin_headers


def test_case_access_status_history_and_assignment_lifecycle():
    _, case_id, c1_headers, io1_headers, io2_headers, admin_headers = _create_case_as_io1()

    # Assigned IO1 can access workspace; unassigned IO2 cannot; complainant & admin denied
    assert client.get(f"/api/v1/police/cases/{case_id}", headers=io1_headers).status_code == 200
    assert client.get(f"/api/v1/police/cases/{case_id}", headers=io2_headers).status_code == 403
    assert client.get(f"/api/v1/police/cases/{case_id}", headers=c1_headers).status_code == 403
    assert client.get(f"/api/v1/police/cases/{case_id}", headers=admin_headers).status_code == 403

    # Status change: ON_HOLD requires reason
    bad_hold = client.patch(
        f"/api/v1/police/cases/{case_id}/status",
        json={"status": "ON_HOLD"},
        headers=io1_headers,
    )
    assert bad_hold.status_code == 422

    ok_status = client.patch(
        f"/api/v1/police/cases/{case_id}/status",
        json={"status": "UNDER_INVESTIGATION", "reason": "Initial evidence collection started."},
        headers=io1_headers,
    )
    assert ok_status.status_code == 200
    assert ok_status.json()["to_status"] == "UNDER_INVESTIGATION"

    # IO cannot modify assignments; Admin can assign IO2 and then unassign IO2
    io2_me = client.get("/api/v1/auth/me", headers=io2_headers).json()["id"]
    assert (
        client.post(
            f"/api/v1/admin/cases/{case_id}/assignments",
            json={"io_user_id": io2_me, "reason": "Unauthorized attempt"},
            headers=io1_headers,
        ).status_code
        == 403
    )

    assign_res = client.post(
        f"/api/v1/admin/cases/{case_id}/assignments",
        json={"io_user_id": io2_me, "reason": "Co-investigator added for CDR review."},
        headers=admin_headers,
    )
    assert assign_res.status_code == 201
    assert client.get(f"/api/v1/police/cases/{case_id}", headers=io2_headers).status_code == 200

    unassign_res = client.post(
        f"/api/v1/admin/cases/{case_id}/assignments/{io2_me}/unassign",
        json={"reason": "Reassigned to another unit."},
        headers=admin_headers,
    )
    assert unassign_res.status_code == 200
    assert client.get(f"/api/v1/police/cases/{case_id}", headers=io2_headers).status_code == 403

    # Assignment history preserved
    ws = client.get(f"/api/v1/police/cases/{case_id}", headers=io1_headers).json()
    assert len(ws["assignments"]) == 2


def test_evidence_intake_validation_integrity_and_working_copy():
    _, case_id, c1_headers, io1_headers, io2_headers, admin_headers = _create_case_as_io1()

    form_data = {
        "title": "Synthetic CDR Extract",
        "category": "TELECOM",
        "evidence_type": "CDR",
        "description": "Synthetic call detail records for Operation Nila.",
        "source_organization": "Demo Telecom",
        "source_reference_number": "REQ-CDR-01",
        "date_received": "2026-12-22T09:00:00Z",
        "receiving_officer_name": "Inspector Aravindhan R",
    }

    # Reject executable
    bad_exe = client.post(
        f"/api/v1/police/cases/{case_id}/evidence",
        data=form_data,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=io1_headers,
    )
    assert bad_exe.status_code == 400

    # Reject MIME/signature mismatch
    bad_pdf = client.post(
        f"/api/v1/police/cases/{case_id}/evidence",
        data=form_data,
        files={"file": ("cdr.pdf", b"NOT_A_PDF", "application/pdf")},
        headers=io1_headers,
    )
    assert bad_pdf.status_code == 400

    # Valid CSV upload (and duplicate filename allowed without overwriting original)
    csv_bytes = b"msisdn,other_party,call_time\n9000000001,9000000002,2026-12-20T10:00:00Z\n"
    expected_sha = hashlib.sha256(csv_bytes).hexdigest()

    up1 = client.post(
        f"/api/v1/police/cases/{case_id}/evidence",
        data=form_data,
        files={"file": ("cdr.csv", csv_bytes, "text/csv")},
        headers=io1_headers,
    )
    assert up1.status_code == 201
    ev1 = up1.json()
    assert ev1["original_sha256"] == expected_sha
    assert "storage_rel_path" not in ev1

    up2 = client.post(
        f"/api/v1/police/cases/{case_id}/evidence",
        data=form_data,
        files={"file": ("cdr.csv", csv_bytes, "text/csv")},
        headers=io1_headers,
    )
    assert up2.status_code == 201
    assert up2.json()["evidence_number"] != ev1["evidence_number"]

    ev_id = ev1["id"]

    # Security: complainant, unassigned IO2, and Admin cannot access/download evidence
    for h in (c1_headers, io2_headers, admin_headers):
        assert client.get(f"/api/v1/police/evidence/{ev_id}", headers=h).status_code == 403
        assert client.get(f"/api/v1/police/evidence/{ev_id}/download", headers=h).status_code == 403

    # Integrity verification -> VERIFIED
    ver1 = client.post(f"/api/v1/police/evidence/{ev_id}/verify-integrity", headers=io1_headers)
    assert ver1.status_code == 200
    assert ver1.json()["result"] == "VERIFIED"

    # Working copy creation -> separate hash & original untouched
    wc = client.post(
        f"/api/v1/police/evidence/{ev_id}/working-copy",
        json={"purpose": "Manual review copy"},
        headers=io1_headers,
    )
    assert wc.status_code == 201
    assert wc.json()["working_sha256"] == expected_sha

    # Download original -> succeeds and records chain event
    dl = client.get(f"/api/v1/police/evidence/{ev_id}/download", headers=io1_headers)
    assert dl.status_code == 200
    assert dl.content == csv_bytes

    # Tamper & missing-file detection on original vault file
    db = SessionLocal()
    try:
        rec = db.execute(select(EvidenceRecord).where(EvidenceRecord.id == uuid.UUID(ev_id))).scalar_one()
        vault_path = resolve_vault_file(rec.storage_rel_path)
    finally:
        db.close()

    vault_path.chmod(0o644)
    vault_path.write_bytes(csv_bytes + b"\nTAMPERED")
    ver_mismatch = client.post(f"/api/v1/police/evidence/{ev_id}/verify-integrity", headers=io1_headers)
    assert ver_mismatch.status_code == 200
    assert ver_mismatch.json()["result"] == "INTEGRITY_MISMATCH"

    vault_path.unlink()
    ver_missing = client.post(f"/api/v1/police/evidence/{ev_id}/verify-integrity", headers=io1_headers)
    assert ver_missing.status_code == 200
    assert ver_missing.json()["result"] == "MISSING_FILE"


def test_chain_of_custody_transfer_acknowledgement_and_immutability():
    _, case_id, _, io1_headers, io2_headers, admin_headers = _create_case_as_io1()
    io2_me = client.get("/api/v1/auth/me", headers=io2_headers).json()["id"]

    # Assign IO2 to case so transfer is valid
    assert (
        client.post(
            f"/api/v1/admin/cases/{case_id}/assignments",
            json={"io_user_id": io2_me, "reason": "Joint investigation"},
            headers=admin_headers,
        ).status_code
        == 201
    )

    up = client.post(
        f"/api/v1/police/cases/{case_id}/evidence",
        data={
            "title": "Bank Statement CSV",
            "category": "FINANCIAL",
            "evidence_type": "Bank Statements",
            "description": "Synthetic bank statement.",
            "source_organization": "Demo Bank",
            "date_received": "2026-12-22T12:00:00Z",
            "receiving_officer_name": "Inspector Aravindhan R",
        },
        files={"file": ("bank.csv", b"date,amount\n2026-12-20,50000\n", "text/csv")},
        headers=io1_headers,
    )
    assert up.status_code == 201
    ev_id = up.json()["id"]

    # Initiate transfer to IO2
    tr = client.post(
        f"/api/v1/police/evidence/{ev_id}/transfer",
        json={"to_officer_id": io2_me, "reason": "Financial trail verification"},
        headers=io1_headers,
    )
    assert tr.status_code == 201
    tr_id = tr.json()["id"]
    assert tr.json()["status"] == "PENDING_ACKNOWLEDGEMENT"

    # IO1 cannot acknowledge IO2's transfer
    assert (
        client.post(
            f"/api/v1/police/evidence/transfers/{tr_id}/acknowledge",
            json={"remarks": "Self-ack"},
            headers=io1_headers,
        ).status_code
        == 403
    )

    # IO2 acknowledges transfer
    ack = client.post(
        f"/api/v1/police/evidence/transfers/{tr_id}/acknowledge",
        json={"remarks": "Received for financial review."},
        headers=io2_headers,
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    chain = client.get(f"/api/v1/police/evidence/{ev_id}/chain-of-custody", headers=io1_headers).json()
    event_types = [e["event_type"] for e in chain]
    assert "EVIDENCE_RECEIVED" in event_types
    assert "EVIDENCE_REGISTERED" in event_types
    assert "EVIDENCE_TRANSFERRED" in event_types
    assert "TRANSFER_ACKNOWLEDGED" in event_types

    # DB-level append-only check on evidence_chain_events
    db = SessionLocal()
    try:
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE evidence_chain_events SET event_type = 'TAMPERED'"))
            db.commit()
        db.rollback()

        with pytest.raises(DBAPIError):
            db.execute(text("DELETE FROM evidence_chain_events"))
            db.commit()
        db.rollback()

        actions = db.execute(
            select(AuditLog.action).where(AuditLog.object_id == ev_id)
        ).scalars().all()
        assert "EVIDENCE_UPLOADED" in actions
    finally:
        db.close()
