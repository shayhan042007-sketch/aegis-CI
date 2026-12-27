import uuid
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.main import app
from app.models.audit import AuditLog

client = TestClient(app)


def _login(email: str, password: str, portal: str = "complainant") -> dict[str, str]:
    path = "/api/v1/auth/complainant/login" if portal == "complainant" else "/api/v1/auth/police/login"
    res = client.post(path, json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_sample_complaint(headers: dict[str, str], idem: str | None = None) -> dict:
    payload = {
        "address": "12 Gandhi Road, Theni",
        "district": "Theni",
        "state": "Tamil Nadu",
        "category": "Digital Arrest / Impersonation",
        "incident_datetime": "2026-12-20T14:30:00Z",
        "incident_description": "Caller impersonated law enforcement and coerced a synthetic transfer.",
        "amount_lost": 50000,
        "transaction_id": "UTR-SYNTH-1001",
        "bank_name": "Demo Bank",
        "account_or_upi": "demo@upi",
        "suspected_identifiers": "+91-90000-11111",
        "idempotency_key": idem or uuid.uuid4().hex,
    }
    res = client.post("/api/v1/complainant/complaints", json=payload, headers=headers)
    assert res.status_code == 201
    return res.json()


def test_complaint_submission_reference_and_idempotency():
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    idem = uuid.uuid4().hex
    first = _create_sample_complaint(c1_headers, idem=idem)
    assert first["reference_number"].startswith("AEGIS-CMP-")
    assert first["status"] == "SUBMITTED"

    # Repeated click with same idempotency_key returns existing complaint, not duplicate
    second = _create_sample_complaint(c1_headers, idem=idem)
    assert second["id"] == first["id"]
    assert second["reference_number"] == first["reference_number"]


def test_complainant_isolation_and_police_block():
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    c2_headers = _login("complainant2@example.test", "AegisComp2!2026")

    created = _create_sample_complaint(c1_headers)
    cid = created["id"]

    # Own access succeeds
    own = client.get(f"/api/v1/complainant/complaints/{cid}", headers=c1_headers)
    assert own.status_code == 200
    assert "internal_notes" not in own.json()

    # Other complainant blocked
    other = client.get(f"/api/v1/complainant/complaints/{cid}", headers=c2_headers)
    assert other.status_code == 403

    # Complainant blocked from police queue and detail
    assert client.get("/api/v1/police/complaint-queue", headers=c1_headers).status_code == 403
    assert client.get(f"/api/v1/police/complaints/{cid}", headers=c1_headers).status_code == 403


def test_admin_denied_complaint_evidence_and_notes():
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    created = _create_sample_complaint(c1_headers)
    cid = created["id"]

    admin_headers = _login("admin@example.test", "AegisAdmin!2026", portal="police")
    assert client.get("/api/v1/police/complaint-queue", headers=admin_headers).status_code == 403
    assert client.get(f"/api/v1/police/complaints/{cid}", headers=admin_headers).status_code == 403


def test_file_upload_validation_and_sha256():
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    created = _create_sample_complaint(c1_headers)
    cid = created["id"]

    # Disallowed extension blocked
    bad_ext = client.post(
        f"/api/v1/complainant/complaints/{cid}/attachments",
        files={"file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=c1_headers,
    )
    assert bad_ext.status_code == 400

    # Spoofed PDF magic bytes blocked
    spoof_pdf = client.post(
        f"/api/v1/complainant/complaints/{cid}/attachments",
        files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER", "application/pdf")},
        headers=c1_headers,
    )
    assert spoof_pdf.status_code == 400

    # Valid PNG accepted and hashed
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    ok_png = client.post(
        f"/api/v1/complainant/complaints/{cid}/attachments",
        files={"file": ("receipt.png", png_bytes, "image/png")},
        headers=c1_headers,
    )
    assert ok_png.status_code == 201
    assert len(ok_png.json()["sha256_hash"]) == 64


def test_io_review_info_request_internal_notes_and_case_creation():
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    io_headers = _login("io1@example.test", "AegisIo1!2026", portal="police")

    created = _create_sample_complaint(c1_headers)
    cid = created["id"]

    # IO accesses queue without needing prior case assignment
    queue = client.get(
        f"/api/v1/police/complaint-queue?search={created['reference_number']}",
        headers=io_headers,
    )
    assert queue.status_code == 200
    assert queue.json()["total"] >= 1

    # IO opens detail -> status moves to UNDER_REVIEW
    detail = client.get(f"/api/v1/police/complaints/{cid}", headers=io_headers)
    assert detail.status_code == 200
    assert detail.json()["status"] == "UNDER_REVIEW"

    # IO adds confidential internal note
    note_res = client.post(
        f"/api/v1/police/complaints/{cid}/internal-notes",
        json={"note_text": "Confidential IO verification note."},
        headers=io_headers,
    )
    assert note_res.status_code == 201

    # Complainant never sees internal_notes
    comp_view = client.get(f"/api/v1/complainant/complaints/{cid}", headers=c1_headers).json()
    assert "internal_notes" not in comp_view
    assert "Confidential IO verification note." not in str(comp_view)

    # IO requests additional info -> complainant responds -> IO marks received
    req_res = client.post(
        f"/api/v1/police/complaints/{cid}/request-information",
        json={"question_text": "Please provide the full UTR screenshot."},
        headers=io_headers,
    )
    assert req_res.status_code == 200
    assert req_res.json()["status"] == "INFORMATION_REQUESTED"

    resp_res = client.post(
        f"/api/v1/complainant/complaints/{cid}/responses",
        json={"response_text": "Uploaded UTR receipt and confirmed bank branch."},
        headers=c1_headers,
    )
    assert resp_res.status_code == 201

    comp_after_resp = client.get(f"/api/v1/complainant/complaints/{cid}", headers=c1_headers).json()
    assert comp_after_resp["status"] == "INFORMATION_RECEIVED"

    ack_res = client.post(
        f"/api/v1/police/complaints/{cid}/mark-information-received",
        json={},
        headers=io_headers,
    )
    assert ack_res.status_code == 200
    assert ack_res.json()["status"] == "UNDER_REVIEW"

    # Accept does NOT auto-create a case
    acc_res = client.post(
        f"/api/v1/police/complaints/{cid}/accept",
        json={"note": "Verified for investigation."},
        headers=io_headers,
    )
    assert acc_res.status_code == 200
    assert acc_res.json()["is_accepted_decision"] is True
    assert acc_res.json()["linked_case"] is None

    # Explicit CREATE INVESTIGATION CASE
    case_res = client.post(f"/api/v1/police/complaints/{cid}/create-case", headers=io_headers)
    assert case_res.status_code == 201
    case_id = case_res.json()["id"]
    assert case_res.json()["case_number"].startswith("TN-CYB-")

    # Duplicate case creation prevented
    dup_case = client.post(f"/api/v1/police/complaints/{cid}/create-case", headers=io_headers)
    assert dup_case.status_code == 409

    # IO1 (assigned) can access case evidence shell; IO2 (unassigned) is denied
    assert client.get(f"/api/v1/police/cases/{case_id}/evidence", headers=io_headers).status_code == 200
    io2_headers = _login("io2@example.test", "AegisIo2!2026", portal="police")
    assert client.get(f"/api/v1/police/cases/{case_id}/evidence", headers=io2_headers).status_code == 403


def test_complaint_rejection_and_audit_log():
    c1_headers = _login("complainant1@example.test", "AegisComp1!2026")
    io_headers = _login("io1@example.test", "AegisIo1!2026", portal="police")

    created = _create_sample_complaint(c1_headers)
    cid = created["id"]

    rej = client.post(
        f"/api/v1/police/complaints/{cid}/reject",
        json={
            "reason": "Duplicate of prior submission.",
            "public_explanation": "This complaint duplicates an earlier reference.",
        },
        headers=io_headers,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED_CLOSED"

    db = SessionLocal()
    try:
        actions = db.execute(
            select(AuditLog.action).where(AuditLog.object_id == cid)
        ).scalars().all()
        assert "COMPLAINT_SUBMITTED" in actions
        assert "COMPLAINT_REJECTED_CLOSED" in actions
    finally:
        db.close()
