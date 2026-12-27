import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict

from app.models.report import ReportType


class GenerateReportRequest(BaseModel):
    report_type: ReportType


class ReportSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    report_type: ReportType
    report_reference: str
    version_number: int
    generated_by_user_id: uuid.UUID
    generated_by_name: str
    report_status: str
    file_sha256: str
    file_size_bytes: int
    report_metadata: dict
    generated_at: datetime


class ReportDetailDTO(ReportSummaryDTO):
    content_snapshot: dict


class ReportVerifyIntegrityDTO(BaseModel):
    report_id: uuid.UUID
    report_reference: str
    expected_sha256: str
    computed_sha256: str | None
    status: str  # VERIFIED | INTEGRITY_MISMATCH | MISSING_FILE
