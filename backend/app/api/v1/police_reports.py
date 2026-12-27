import hashlib
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.report import InvestigationReport
from app.models.user import User
from app.schemas.report import (
    GenerateReportRequest,
    ReportDetailDTO,
    ReportSummaryDTO,
    ReportVerifyIntegrityDTO,
)
from app.services.reports.report_service import generate_case_report, resolve_report_file

router = APIRouter(prefix="/police", tags=["police-reports"])


def _get_authorized_report(db: Session, report_id: uuid.UUID, user: User) -> InvestigationReport:
    report = db.execute(
        select(InvestigationReport).where(InvestigationReport.id == report_id)
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    verify_io_case_access(db, report.case_id, user)
    return report


@router.post(
    "/cases/{case_id}/reports",
    response_model=ReportDetailDTO,
    status_code=status.HTTP_201_CREATED,
)
def generate_report_endpoint(
    case_id: uuid.UUID,
    payload: GenerateReportRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    report = generate_case_report(
        db,
        case_id=case_id,
        report_type=payload.report_type,
        prepared_by=current_user,
    )
    return ReportDetailDTO.model_validate(report)


@router.get("/cases/{case_id}/reports", response_model=list[ReportSummaryDTO])
def list_case_reports(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(InvestigationReport)
            .where(InvestigationReport.case_id == case_id)
            .order_by(desc(InvestigationReport.generated_at))
        )
        .scalars()
        .all()
    )
    return [ReportSummaryDTO.model_validate(r) for r in rows]


@router.get("/reports/{report_id}", response_model=ReportDetailDTO)
def get_report_detail(
    report_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    report = _get_authorized_report(db, report_id, current_user)
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="INVESTIGATION_REPORT_VIEWED",
        object_type="investigation_report",
        object_id=str(report.id),
    )
    db.commit()
    return ReportDetailDTO.model_validate(report)


@router.post("/reports/{report_id}/verify", response_model=ReportVerifyIntegrityDTO)
def verify_report_integrity(
    report_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    report = _get_authorized_report(db, report_id, current_user)
    path = resolve_report_file(report.storage_rel_path)
    if not path.exists() or not path.is_file():
        return ReportVerifyIntegrityDTO(
            report_id=report.id,
            report_reference=report.report_reference,
            expected_sha256=report.file_sha256,
            computed_sha256=None,
            status="MISSING_FILE",
        )
    computed = hashlib.sha256(path.read_bytes()).hexdigest()
    res_status = "VERIFIED" if computed == report.file_sha256 else "INTEGRITY_MISMATCH"
    return ReportVerifyIntegrityDTO(
        report_id=report.id,
        report_reference=report.report_reference,
        expected_sha256=report.file_sha256,
        computed_sha256=computed,
        status=res_status,
    )


@router.get("/reports/{report_id}/download")
def download_report_pdf(
    report_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    report = _get_authorized_report(db, report_id, current_user)
    path = resolve_report_file(report.storage_rel_path)
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Generated PDF file is missing.")

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="INVESTIGATION_REPORT_DOWNLOADED",
        object_type="investigation_report",
        object_id=str(report.id),
    )
    db.commit()

    def _iter_pdf():
        with path.open("rb") as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                yield chunk

    safe_name = f"{report.report_reference}.pdf"
    return StreamingResponse(
        _iter_pdf(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
