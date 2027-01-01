import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.models.evidence import IntegrityResult
from app.models.user import User, UserRole
from app.schemas.case_evidence import EvidenceIntegrityCheckItem
from app.api.v1.police_workflow import BookmarkCreate, ChecklistPatch, TaskCreate, _require_workflow_user

client = TestClient(app)


def test_workflow_payloads_reject_invalid_values():
    with pytest.raises(ValidationError):
        TaskCreate(assigned_to_user_id="00000000-0000-0000-0000-000000000001", title="Task", priority="URGENT")
    with pytest.raises(ValidationError):
        ChecklistPatch(category="Bank", status="VERIFIED")
    with pytest.raises(ValidationError):
        BookmarkCreate(item_kind="PERSON", item_id="00000000-0000-0000-0000-000000000001")


def test_workflow_authorization_guard_rejects_complainant():
    user = User(full_name="Case user", email="case@example.test", password_hash="x", role=UserRole.COMPLAINANT)
    with pytest.raises(HTTPException) as error:
        _require_workflow_user(user)
    assert error.value.status_code == 403


@pytest.mark.parametrize(
    ("result", "status"),
    [
        (IntegrityResult.VERIFIED, "VERIFIED"),
        (IntegrityResult.INTEGRITY_MISMATCH, "INTEGRITY_MISMATCH"),
        (IntegrityResult.MISSING_FILE, "VERIFICATION_UNAVAILABLE"),
    ],
)
def test_integrity_response_uses_user_facing_status_and_explanation(result, status):
    item = EvidenceIntegrityCheckItem(
        id="00000000-0000-0000-0000-000000000001",
        checked_by_user_id="00000000-0000-0000-0000-000000000002",
        expected_sha256="a" * 64,
        computed_sha256="b" * 64 if result == IntegrityResult.INTEGRITY_MISMATCH else ("a" * 64 if result == IntegrityResult.VERIFIED else None),
        result=result,
        remarks=None,
        checked_at=datetime.now(timezone.utc),
    )
    assert item.status == status
    assert item.explanation
    assert item.current_sha256 == item.computed_sha256


def test_protected_workflow_api_requires_authentication():
    assert client.get("/api/v1/police/notifications").status_code == 401
    assert client.get("/api/v1/police/cases/00000000-0000-0000-0000-000000000001/timeline").status_code == 401
    assert client.post("/api/v1/police/handovers/00000000-0000-0000-0000-000000000001/acknowledge").status_code == 401


def test_frontend_workflow_endpoints_are_registered_in_openapi():
    paths = app.openapi()["paths"]
    expected = [
        "/api/v1/police/notifications",
        "/api/v1/police/cases/{case_id}/timeline",
        "/api/v1/police/cases/{case_id}/tasks",
        "/api/v1/police/cases/{case_id}/checklist",
        "/api/v1/police/cases/{case_id}/bookmarks",
        "/api/v1/police/cases/{case_id}/handovers",
        "/api/v1/police/cases/{case_id}/geo-events",
        "/api/v1/police/search",
        "/api/v1/police/evidence/{evidence_id}/review",
    ]
    assert all(path in paths for path in expected)


def test_migration_0015_upgrade_and_downgrade_cover_workflow_schema_and_guard_data():
    migration_path = Path(__file__).parents[1] / "alembic" / "versions" / "0015_investigation_workflows.py"
    source = migration_path.read_text(encoding="utf-8")
    for table in ("user_notifications", "investigation_tasks", "investigation_task_comments", "evidence_checklist_items", "graph_bookmarks", "case_handovers"):
        assert f'op.create_table("{table}"' in source
        assert f'op.drop_table("{table}")' in source
    assert 'op.add_column("evidence_records"' in source
    assert "Refusing to downgrade 0015" in source
