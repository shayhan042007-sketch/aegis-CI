import hashlib
from fastapi.testclient import TestClient

from app.main import app
from tests.test_phase6_intelligence import _setup_operation_nila_case

client = TestClient(app)


def test_phase9_report_generation_versioning_integrity_and_rbac():
    case_id, c1, io1, io2, admin = _setup_operation_nila_case()
    assert client.post(f"/api/v1/police/cases/{case_id}/intelligence/run-all", headers=io1).status_code == 200
    assert client.post(f"/api/v1/police/cases/{case_id}/apci/generate-claims", headers=io1).status_code == 200
    assert client.post(f"/api/v1/police/cases/{case_id}/apci/auv", headers=io1).status_code == 200

    # Security: Complainant, unassigned IO2, and Admin cannot generate or list reports
    for h in (c1, io2, admin):
        assert (
            client.post(
                f"/api/v1/police/cases/{case_id}/reports",
                json={"report_type": "INVESTIGATION_SUMMARY"},
                headers=h,
            ).status_code
            == 403
        )
        assert client.get(f"/api/v1/police/cases/{case_id}/reports", headers=h).status_code == 403

    # Generate all 3 report types
    generated_ids = []
    for rtype in ("INVESTIGATION_SUMMARY", "DIGITAL_EVIDENCE_ANALYSIS", "APCI_INTELLIGENCE"):
        res = client.post(
            f"/api/v1/police/cases/{case_id}/reports",
            json={"report_type": rtype},
            headers=io1,
        )
        assert res.status_code == 201, res.text
        data = res.json()
        assert data["version_number"] == 1
        assert "storage_rel_path" not in data
        assert len(data["file_sha256"]) == 64
        generated_ids.append(data["id"])

        # Download PDF and verify %PDF- header + SHA-256
        dl = client.get(f"/api/v1/police/reports/{data['id']}/download", headers=io1)
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/pdf"
        assert dl.content.startswith(b"%PDF-")
        assert hashlib.sha256(dl.content).hexdigest() == data["file_sha256"]

        # Verify integrity endpoint
        ver = client.post(f"/api/v1/police/reports/{data['id']}/verify", headers=io1)
        assert ver.status_code == 200
        assert ver.json()["status"] == "VERIFIED"

    # Regenerate APCI_INTELLIGENCE -> creates immutable v2 without overwriting v1
    v2 = client.post(
        f"/api/v1/police/cases/{case_id}/reports",
        json={"report_type": "APCI_INTELLIGENCE"},
        headers=io1,
    )
    assert v2.status_code == 201
    assert v2.json()["version_number"] == 2
    assert v2.json()["id"] != generated_ids[2]

    # Unauthorized download blocked
    for h in (c1, io2, admin):
        assert client.get(f"/api/v1/police/reports/{generated_ids[0]}/download", headers=h).status_code == 403

    # APCI snapshot preserves ROBUST/FRAGILE/BLOCKED and semantic ceilings
    apci_detail = client.get(f"/api/v1/police/reports/{v2.json()['id']}", headers=io1).json()
    snap = apci_detail["content_snapshot"]
    assert len(snap["claims"]) >= 6
    assert any(c["robustness"] == "BLOCKED" for c in snap["claims"])
    assert len(snap["auv_rankings"]) >= 3
