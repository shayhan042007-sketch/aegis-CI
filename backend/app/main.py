from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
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
)
from app.core.config import settings

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AEGIS-CI — Local-First Assumption-Aware, Proof-Carrying Cybercrime Investigation Workbench",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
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
app.include_router(admin.router, prefix="/api/v1")
