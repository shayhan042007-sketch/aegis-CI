import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReportType(str, enum.Enum):
    INVESTIGATION_SUMMARY = "INVESTIGATION_SUMMARY"
    DIGITAL_EVIDENCE_ANALYSIS = "DIGITAL_EVIDENCE_ANALYSIS"
    APCI_INTELLIGENCE = "APCI_INTELLIGENCE"


class InvestigationReport(Base):
    """Immutable, versioned, hash-verified PDF investigation report."""

    __tablename__ = "investigation_reports"
    __table_args__ = (
        UniqueConstraint("case_id", "report_type", "version_number", name="uq_report_case_type_ver"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_type: Mapped[ReportType] = mapped_column(
        Enum(ReportType, name="report_type_enum", create_type=True), nullable=False, index=True
    )
    report_reference: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    generated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    generated_by_name: Mapped[str] = mapped_column(String(150), nullable=False)
    report_status: Mapped[str] = mapped_column(String(32), default="GENERATED", nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_rel_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    report_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
