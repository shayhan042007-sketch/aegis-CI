import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (
    admin,
    auth,
    complainant,
    health,
    police,
    police_apci,
    police_assistant,
    police_cases,
    police_evidence,
    police_intelligence,
    police_parsing,
    police_reports,
    police_workflow,
)
from app.core.config import settings
from app.core.logging_config import configure_logging
from app.db.session import engine

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger("aegis.http")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("application_starting")
    try:
        artifact_directories = {
            "flowsage": settings.FLOW_SAGE_ARTIFACT_DIR,
            "lead_ranker": settings.LEAD_RANKER_ARTIFACT_DIR,
        }
        statuses = {
            name: "directory_present" if directory and Path(directory).is_dir() else "unavailable"
            for name, directory in artifact_directories.items()
        }
        logger.info("model_artifact_startup_status", extra={"model_statuses": statuses})
    except Exception:
        logger.warning("model_artifact_startup_check_unavailable")
    try:
        yield
    finally:
        engine.dispose()
        logger.info("application_stopped")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    description="AEGIS-CI — Local-First Assumption-Aware, Proof-Carrying Cybercrime Investigation Workbench",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
if settings.ENVIRONMENT.lower() == "production":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)


class RequestLoggingMiddleware:
    """Pure ASGI logger so request handling does not buffer bodies or add middleware tasks."""

    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.application(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status_code = None

        async def logged_send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message["headers"] = headers
            await send(message)

        try:
            await self.application(scope, receive, logged_send)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            logger.info("http_request_complete", extra={
                "request_id": request_id,
                "method": scope.get("method"),
                "route": route,
                "status_code": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            })


app.add_middleware(RequestLoggingMiddleware)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_request_error", extra={
        "request_id": getattr(request.state, "request_id", None),
        "method": request.method,
        "route": getattr(request.scope.get("route"), "path", "unmatched"),
    })
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected internal server error occurred."},
    )


app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(complainant.router, prefix="/api/v1")
app.include_router(police.router, prefix="/api/v1")
app.include_router(police_cases.router, prefix="/api/v1")
app.include_router(police_evidence.router, prefix="/api/v1")
app.include_router(police_parsing.router, prefix="/api/v1")
app.include_router(police_intelligence.router, prefix="/api/v1")
app.include_router(police_apci.router, prefix="/api/v1")
app.include_router(police_assistant.router, prefix="/api/v1")
app.include_router(police_reports.router, prefix="/api/v1")
app.include_router(police_workflow.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
