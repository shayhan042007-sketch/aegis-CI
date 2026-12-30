from pathlib import Path

import pytest
from fastapi.responses import Response
from pydantic import ValidationError

from app.api.v1 import health
from app.api.v1.auth import _set_auth_cookie
from app.core.config import Settings, settings
from app.core.security import validate_password_strength
from app.seed import seed_users


def test_production_settings_reject_missing_or_unsafe_secrets():
    common = {"DATABASE_URL": "postgresql+psycopg://user:password@db/aegis", "ENVIRONMENT": "production"}
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, **common, JWT_SECRET_KEY="CHANGE_ME_secret_that_is_long_enough")
    with pytest.raises(ValidationError, match="Secure"):
        Settings(_env_file=None, **common, JWT_SECRET_KEY="a" * 64, AUTH_COOKIE_SECURE=False)
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(_env_file=None, **common, JWT_SECRET_KEY="a" * 64, CORS_ORIGINS="*")
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        Settings(_env_file=None, **common, JWT_SECRET_KEY="a" * 64, ALLOWED_HOSTS="*")


def test_production_cookie_is_secure_and_local_cookie_can_be_http(monkeypatch):
    response = Response()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "AUTH_COOKIE_SECURE", None)
    _set_auth_cookie(response, "example-token")
    assert "secure" in response.headers["set-cookie"].lower()
    response = Response()
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    _set_auth_cookie(response, "example-token")
    assert "secure" not in response.headers["set-cookie"].lower().split("; path")[0]


def test_liveness_is_independent_and_readiness_reports_database_failure():
    assert health.liveness_check().database_status == "not_checked"

    class BrokenDb:
        def execute(self, statement):
            raise OSError("private database detail")

    ready = health.readiness_check(BrokenDb())
    assert ready.status_code == 503
    assert ready.body.find(b"private database detail") == -1


def test_deployment_stack_has_private_api_persistent_data_and_sensitive_rate_limits():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    nginx = (root / "frontend" / "deploy" / "nginx.conf").read_text(encoding="utf-8")
    backend_dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "postgres_data:" in compose and "runtime_data:" in compose
    assert "condition: service_healthy" in compose
    assert "127.0.0.1" in compose and "HTTP_BIND" in compose
    assert "ports:" not in compose.split("  api:", 1)[1].split("  frontend:", 1)[0]
    assert "rate=10r/m" in nginx and "limit_req_status 429" in nginx
    assert "USER 10001:10001" in backend_dockerfile
    assert "JWT_SECRET_KEY:?Set" in compose


def test_sensitive_password_policy_still_rejects_weak_passwords():
    assert validate_password_strength("weak")


def test_production_demo_seed_refuses_known_default_credentials(monkeypatch):
    monkeypatch.setattr(seed_users.settings, "ENVIRONMENT", "production")
    for account in seed_users.DEMO_ACCOUNTS:
        monkeypatch.delenv(account["env_var"], raising=False)
    with pytest.raises(RuntimeError, match="explicit per-account secrets"):
        seed_users.seed_demo_users()
