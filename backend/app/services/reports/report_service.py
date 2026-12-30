"""Report generation orchestrator, immutable storage, and versioning."""

import hashlib
import os
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from app.core.config import settings
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.models.case import InvestigationCase
from app.models.report import InvestigationReport, ReportType
from app.models.user import User
from app.services.reports.collector import collect_and_validate_report_data
from app.services.reports.pdf_renderer import render_report_pdf

REPORTS_ROOT = Path(settings.REPORT_OUTPUTS_DIR).resolve()


def generate_case_report(
    db: Session,
    *,
    case_id: uuid.UUID,
    report_type: ReportType,
    prepared_by: User,
) -> InvestigationReport:
    """Collect, validate, render PDF, SHA-256 hash, and store immutable report version."""
    case = db.execute(select(InvestigationCase).where(InvestigationCase.id == case_id)).scalar_one()

    max_ver = db.execute(
        select(func.max(InvestigationReport.version_number)).where(
            InvestigationReport.case_id == case_id,
            InvestigationReport.report_type == report_type,
        )
    ).scalar_one()
    next_version = (max_ver or 0) + 1

    short_type = {
        ReportType.INVESTIGATION_SUMMARY: "SUM",
        ReportType.DIGITAL_EVIDENCE_ANALYSIS: "EVD",
        ReportType.APCI_INTELLIGENCE: "APCI",
    }[report_type]
    report_ref = f"AEGIS-RPT-{case.case_number}-{short_type}-V{next_version}"

    snapshot, warnings = collect_and_validate_report_data(db, case_id, report_type, prepared_by)

    case_dir = (REPORTS_ROOT / str(case_id)).resolve()
    if REPORTS_ROOT.resolve() not in case_dir.parents:
        raise HTTPException(status_code=400, detail="Invalid report storage directory.")
    case_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4().hex}_v{next_version}.pdf"
    dest_path = (case_dir / stored_filename).resolve()
    if case_dir not in dest_path.parents:
        raise HTTPException(status_code=400, detail="Unsafe report path.")

    render_report_pdf(
        dest_path,
        report_type=report_type,
        report_reference=report_ref,
        version_number=next_version,
        snapshot=snapshot,
    )

    pdf_bytes = dest_path.read_bytes()
    file_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    try:
        os.chmod(dest_path, 0o444)
    except OSError:
        pass

    report = InvestigationReport(
        case_id=case_id,
        report_type=report_type,
        report_reference=report_ref,
        version_number=next_version,
        generated_by_user_id=prepared_by.id,
        generated_by_name=prepared_by.full_name,
        report_status="GENERATED",
        stored_filename=stored_filename,
        storage_rel_path=f"{case_id}/{stored_filename}",
        file_sha256=file_sha256,
        file_size_bytes=len(pdf_bytes),
        content_snapshot=snapshot,
        report_metadata={
            "warnings": warnings,
            "evidence_count": len(snapshot["evidence"]),
            "claims_count": len(snapshot["claims"]),
        },
    )
    db.add(report)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=prepared_by.id,
        action="INVESTIGATION_REPORT_GENERATED",
        object_type="investigation_report",
        object_id=str(report.id),
    )
    db.commit()
    db.refresh(report)
    return report


def resolve_report_file(storage_rel_path: str) -> Path:
    target = (REPORTS_ROOT / storage_rel_path).resolve()
    if REPORTS_ROOT.resolve() not in target.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid report path.")
    return target
