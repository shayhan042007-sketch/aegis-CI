from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthResponse)
def liveness_check():
    """Process liveness probe; deliberately independent of database availability."""
    return HealthResponse(api_status="ok", database_status="not_checked", version=settings.APP_VERSION)


@router.get("/health/ready", response_model=HealthResponse)
def readiness_check(db: Session = Depends(get_db)):
    """Readiness probe; returns 503 when PostgreSQL cannot serve requests."""
    return health_check(db)


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    """Report real API status and live PostgreSQL connectivity."""
    try:
        db.execute(text("SELECT 1"))
        return HealthResponse(
            api_status="ok",
            database_status="connected",
            version=settings.APP_VERSION,
        )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=HealthResponse(
                api_status="degraded",
                database_status="unavailable",
                version=settings.APP_VERSION,
            ).model_dump(),
        )
