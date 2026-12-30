from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "AEGIS-CI"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    CORS_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173"
    ALLOWED_HOSTS: str = "localhost,127.0.0.1,testserver"
    AUTH_COOKIE_SECURE: bool | None = None
    AUTH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    LOG_LEVEL: str = "INFO"

    EVIDENCE_VAULT_DIR: str = "../storage/evidence_vault"
    COMPLAINT_ATTACHMENTS_DIR: str = "../storage/complaint_attachments"
    REPORT_OUTPUTS_DIR: str = "../storage/report_outputs"
    MAX_EVIDENCE_UPLOAD_MB: int = 50
    FLOW_SAGE_ARTIFACT_DIR: str | None = None
    LEAD_RANKER_ARTIFACT_DIR: str | None = None
    INTELLIGENCE_FUSION_FLOW_SAGE_WEIGHT: float = 0.5
    INTELLIGENCE_FUSION_LEAD_RANKER_WEIGHT: float = 0.5
    INTELLIGENCE_FUSION_SCORE_DISAGREEMENT_THRESHOLD: float = 0.25
    INTELLIGENCE_DRIFT_PSI_THRESHOLD: float = 0.2

    @model_validator(mode="after")
    def validate_runtime_security(self):
        if len(self.JWT_SECRET_KEY) < 32 or self.JWT_SECRET_KEY.lower().startswith("change_me"):
            raise ValueError("JWT_SECRET_KEY must be a generated secret of at least 32 characters")
        if self.ENVIRONMENT.lower() == "production":
            if self.cors_origins_list == ["*"] or "*" in self.cors_origins_list:
                raise ValueError("Production CORS_ORIGINS cannot contain a wildcard")
            if self.AUTH_COOKIE_SECURE is False:
                raise ValueError("Production authentication cookies must use Secure")
            if not self.allowed_hosts_list or "*" in self.allowed_hosts_list:
                raise ValueError("Production ALLOWED_HOSTS must explicitly list permitted hosts")
            if any(not origin.startswith("https://") for origin in self.cors_origins_list):
                raise ValueError("Production CORS_ORIGINS must use HTTPS origins")
            if self.AUTH_COOKIE_SAMESITE == "none" and self.AUTH_COOKIE_SECURE is not True:
                raise ValueError("SameSite=None requires Secure authentication cookies")
        return self

    model_config = SettingsConfigDict(
        env_file=(
            str(Path(__file__).resolve().parents[3] / ".env"),
            str(Path(__file__).resolve().parents[2] / ".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def auth_cookie_secure(self) -> bool:
        return self.AUTH_COOKIE_SECURE if self.AUTH_COOKIE_SECURE is not None else self.ENVIRONMENT.lower() == "production"

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.ALLOWED_HOSTS.split(",") if host.strip()]


settings = Settings()
