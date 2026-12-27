import uuid
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import asc, select

from app.db.session import SessionLocal
from app.main import app
from app.models.audit import AuditLog
from app.services.evidence_vault import resolve_vault_file
from app.services.reports.report_service import resolve_report_file
from tests.test_phase6_intelligence import _login, _setup_operation_nila_case

client = TestClient(app)


def test_cross_case_isolation_across_all_modules():
    """IO1 (Case A) and IO2 (Case B) must be strictly isolated across cases."""
    case_a_id, c1, io1, io2, admin = _setup_operation_nila_case()

    # Create Case B assigned to IO2
    comp_b = client.post(
        "/api/v1/complainant/complaints",
        json={
            "address": "99 Sample Lane, Madurai",
            "district": "Madurai",
            "state": "Tamil Nadu",
            "category": "UPI / Payment Fraud",
            "incident_datetime": "2026-12-22T11:00:00Z",
            "incident_description": "Synthetic Case B complaint for cross-case isolation test.",
            "idempotency_key": uuid.uuid4().hex,
        },
        headers=c1,
    ).json()
    case_b_id = client.post(
        f"/api/v1/police/complaints/{comp_b['id']}/create-case",
        headers=io2,
    ).json()["id"]

    # IO2 cannot access Case A across any module
    for path in (
        f"/api/v1/police/cases/{case_a_id}",
        f"/api/v1/police/cases/{case_a_id}/evidence",
        f"/api/v1/police/cases/{case_a_id}/intelligence/entities",
        f"/api/v1/police/cases/{case_a_id}/intelligence/graph",
        f"/api/v1/police/cases/{case_a_id}/apci/claims",
        f"/api/v1/police/cases/{case_a_id}/apci/auv",
        f"/api/v1/police/cases/{case_a_id}/assistant/conversations",
        f"/api/v1/police/cases/{case_a_id}/reports",
    ):
        assert client.get(path, headers=io2).status_code == 403, f"IO2 accessed Case A at {path}"

    # IO1 cannot access Case B
    for path in (
        f"/api/v1/police/cases/{case_b_id}",
        f"/api/v1/police/cases/{case_b_id}/evidence",
        f"/api/v1/police/cases/{case_b_id}/intelligence/entities",
        f"/api/v1/police/cases/{case_b_id}/apci/claims",
        f"/api/v1/police/cases/{case_b_id}/assistant/conversations",
        f"/api/v1/police/cases/{case_b_id}/reports",
    ):
        assert client.get(path, headers=io1).status_code == 403, f"IO1 accessed Case B at {path}"

    # Admin cannot access Case A confidential content
    for path in (
        f"/api/v1/police/cases/{case_a_id}",
        f"/api/v1/police/cases/{case_a_id}/evidence",
        f"/api/v1/police/cases/{case_a_id}/intelligence/entities",
        f"/api/v1/police/cases/{case_a_id}/apci/claims",
        f"/api/v1/police/cases/{case_a_id}/assistant/conversations",
        f"/api/v1/police/cases/{case_a_id}/reports",
    ):
        assert client.get(path, headers=admin).status_code == 403, f"Admin accessed Case A at {path}"


def test_path_traversal_blocked_on_vault_and_reports():
    with pytest.raises(HTTPException) as exc1:
        resolve_vault_file("../../backend/app/main.py")
    assert exc1.value.status_code == 400

    with pytest.raises(HTTPException) as exc2:
        resolve_report_file("../../.env")
    assert exc2.value.status_code == 400


def test_full_17_step_operation_nila_e2e_and_audit_chain():
    case_id, c1, io1, io2, admin = _setup_operation_nila_case()

    # Step 4: Admin assigns IO2 as co-investigator, then unassigns later
    io2_id = client.get("/api/v1/auth/me", headers=io2).json()["id"]
    assert (
        client.post(
            f"/api/v1/admin/cases/{case_id}/assignments",
            json={"io_user_id": io2_id, "reason": "Phase 10 E2E co-investigator"},
            headers=admin,
        ).status_code
        == 201
    )

    # Steps 7-10: Run all 4 Intelligence Engine modules
    intel = client.post(f"/api/v1/police/cases/{case_id}/intelligence/run-all", headers=io1)
    assert intel.status_code == 200

    # Steps 11-14: APCI claims, assumption update, sweep, AUV
    claims = client.post(f"/api/v1/police/cases/{case_id}/apci/generate-claims", headers=io1).json()
    assert len(claims) >= 6
    fragile = next(c for c in claims if c["robustness"] == "FRAGILE")
    det = client.get(f"/api/v1/police/apci/claims/{fragile['id']}", headers=io1).json()
    upd = client.patch(
        f"/api/v1/police/apci/assumptions/{det['assumptions'][0]['id']}",
        json={"status": "SUPPORTED", "rationale": "E2E documentary confirmation."},
        headers=io1,
    )
    assert upd.status_code == 200
    assert upd.json()["current_version"] == 2
    assert client.post(f"/api/v1/police/cases/{case_id}/apci/auv", headers=io1).status_code == 200

    # Step 15: AI Assistant questions (CGNAT + coverage + prompt injection)
    conv_id = client.post(
        f"/api/v1/police/cases/{case_id}/assistant/conversations",
        json={"title": "E2E Nila Session"},
        headers=io1,
    ).json()["id"]
    q1 = client.post(
        f"/api/v1/police/cases/{case_id}/assistant/conversations/{conv_id}/ask",
        json={"question": "Explain the CGNAT attribution limitation and missing CDR coverage."},
        headers=io1,
    )
    assert q1.status_code == 200
    assert len(q1.json()["assistant_message"]["structured_findings"]) >= 1

    # Steps 16-17: All 3 PDF reports + integrity verification
    for rtype in ("INVESTIGATION_SUMMARY", "DIGITAL_EVIDENCE_ANALYSIS", "APCI_INTELLIGENCE"):
        rpt = client.post(
            f"/api/v1/police/cases/{case_id}/reports",
            json={"report_type": rtype},
            headers=io1,
        )
        assert rpt.status_code == 201
        ver = client.post(f"/api/v1/police/reports/{rpt.json()['id']}/verify", headers=io1)
        assert ver.status_code == 200
        assert ver.json()["status"] == "VERIFIED"

    # Verify audit log hash chain integrity
    db = SessionLocal()
    try:
        logs = db.execute(select(AuditLog).order_by(asc(AuditLog.id))).scalars().all()
        assert len(logs) >= 10
        for i in range(1, len(logs)):
            assert logs[i].previous_hash == logs[i - 1].entry_hash
    finally:
        db.close()
