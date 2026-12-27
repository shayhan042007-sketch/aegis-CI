import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.security import hash_password, verify_password
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)


def test_health_and_database_connectivity():
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["api_status"] == "ok"
    assert body["database_status"] == "connected"
    assert body["version"] == "0.1.0"


def test_argon2id_password_hashing():
    hashed = hash_password("StrongPass!2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass!2026", hashed) is True
    assert verify_password("WrongPass!2026", hashed) is False


def test_unauthenticated_access_denied():
    for path in (
        "/api/v1/auth/me",
        "/api/v1/complainant/profile",
        "/api/v1/police/dashboard",
        "/api/v1/police/complaint-queue",
        "/api/v1/admin/users",
    ):
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 for {path}, got {res.status_code}"


def test_complainant_registration_and_own_profile():
    unique_email = f"reg_{uuid.uuid4().hex[:8]}@example.test"
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test Complainant",
            "email": unique_email,
            "phone_number": "+91-90000-99999",
            "password": "ValidPass!2026",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert "password_hash" not in data["user"]
    assert data["user"]["role"] == "COMPLAINANT"

    token = data["access_token"]
    profile_res = client.get(
        "/api/v1/complainant/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile_res.status_code == 200
    assert profile_res.json()["email"] == unique_email


def test_invalid_password_and_successful_login():
    bad = client.post(
        "/api/v1/auth/complainant/login",
        json={"email": "complainant1@example.test", "password": "WrongPassword!1"},
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/v1/auth/complainant/login",
        json={"email": "complainant1@example.test", "password": "AegisComp1!2026"},
    )
    assert good.status_code == 200
    assert good.json()["user"]["role"] == "COMPLAINANT"
    assert "password_hash" not in good.json()["user"]


def test_logout_revokes_token():
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "complainant2@example.test", "password": "AegisComp2!2026"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_before = client.get("/api/v1/auth/me", headers=headers)
    assert me_before.status_code == 200

    out = client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200

    me_after = client.get("/api/v1/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_complainant_denied_police_and_admin_endpoints():
    login = client.post(
        "/api/v1/auth/complainant/login",
        json={"email": "complainant1@example.test", "password": "AegisComp1!2026"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/police/dashboard", headers=headers).status_code == 403
    assert client.get("/api/v1/police/complaint-queue", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403


def test_io_permissions_and_admin_denial():
    login = client.post(
        "/api/v1/auth/police/login",
        json={"email": "io1@example.test", "password": "AegisIo1!2026"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/police/dashboard", headers=headers).status_code == 200
    assert client.get("/api/v1/police/complaint-queue", headers=headers).status_code == 200
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/audit-logs", headers=headers).status_code == 403


def test_admin_denied_restricted_investigation_content():
    login = client.post(
        "/api/v1/auth/police/login",
        json={"email": "admin@example.test", "password": "AegisAdmin!2026"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/admin/users", headers=headers).status_code == 200
    assert client.get("/api/v1/admin/audit-logs", headers=headers).status_code == 200
    assert client.get("/api/v1/police/cases/00000000-0000-0000-0000-000000000001/evidence", headers=headers).status_code == 403
    assert client.get("/api/v1/police/dashboard", headers=headers).status_code == 403


def test_audit_log_is_append_only_at_db_level():
    db = SessionLocal()
    try:
        with pytest.raises(DBAPIError):
            db.execute(text("UPDATE audit_logs SET action = 'TAMPERED' WHERE id = 1"))
            db.commit()
        db.rollback()

        with pytest.raises(DBAPIError):
            db.execute(text("DELETE FROM audit_logs WHERE id = 1"))
            db.commit()
        db.rollback()
    finally:
        db.close()
