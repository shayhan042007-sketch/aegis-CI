import enum
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class EvidenceCategory(str, enum.Enum):
    TELECOM = "TELECOM"
    FINANCIAL = "FINANCIAL"
    DIGITAL = "DIGITAL"


EVIDENCE_TYPES_BY_CATEGORY: dict[str, tuple[str, ...]] = {
    "TELECOM": (
        "CDR",
        "IPDR",
        "CAF",
        "Subscriber Details",
        "Tower / Location Records",
    ),
    "FINANCIAL": (
        "Bank Statements",
        "UPI Transaction Records",
        "Payment Receipts",
        "Wallet Transaction Records",
        "Beneficiary / Account Details",
    ),
    "DIGITAL": (
        "Screenshots",
        "Email Files",
        "Chat Exports",
        "PDF Documents",
        "Text Files",
        "Other Supporting Documents",
    ),
}


class IntegrityResult(str, enum.Enum):
    VERIFIED = "VERIFIED"
    INTEGRITY_MISMATCH = "INTEGRITY_MISMATCH"
    MISSING_FILE = "MISSING_FILE"


class TransferStatus(str, enum.Enum):
    PENDING_ACKNOWLEDGEMENT = "PENDING_ACKNOWLEDGEMENT"
    ACKNOWLEDGED = "ACKNOWLEDGED"


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"
    __table_args__ = (
        CheckConstraint("review_status IN ('PENDING_REVIEW','REVIEWED','REQUIRES_FOLLOW_UP')", name="ck_evidence_records_review_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[EvidenceCategory] = mapped_column(
        Enum(EvidenceCategory, name="evidence_category_enum", create_type=True),
        nullable=False,
        index=True,
    )
    evidence_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_organization: Mapped[str] = mapped_column(String(150), nullable=False)
    source_reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    date_received: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    coverage_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    coverage_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    receiving_officer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Original file metadata (never expose storage_rel_path in API responses)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_rel_path: Mapped[str] = mapped_column(String(500), nullable=False)
    declared_mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    detected_mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    original_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING_REVIEW", server_default="PENDING_REVIEW", index=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    integrity_checks: Mapped[list["EvidenceIntegrityCheck"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan", order_by="EvidenceIntegrityCheck.checked_at"
    )
    chain_events: Mapped[list["EvidenceChainEvent"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan", order_by="EvidenceChainEvent.created_at"
    )
    working_copies: Mapped[list["EvidenceWorkingCopy"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan", order_by="EvidenceWorkingCopy.created_at"
    )
    transfers: Mapped[list["EvidenceTransfer"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan", order_by="EvidenceTransfer.initiated_at"
    )


class EvidenceWorkingCopy(Base):
    __tablename__ = "evidence_working_copies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(200), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_rel_path: Mapped[str] = mapped_column(String(500), nullable=False)
    working_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    evidence: Mapped["EvidenceRecord"] = relationship(back_populates="working_copies")


class EvidenceIntegrityCheck(Base):
    __tablename__ = "evidence_integrity_checks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    checked_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    expected_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[IntegrityResult] = mapped_column(
        Enum(IntegrityResult, name="integrity_result_enum", create_type=True),
        nullable=False,
    )
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    evidence: Mapped["EvidenceRecord"] = relationship(back_populates="integrity_checks")


class EvidenceChainEvent(Base):
    """Append-only chain-of-custody ledger (protected by DB trigger against UPDATE/DELETE)."""

    __tablename__ = "evidence_chain_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    source_officer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    destination_officer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action_description: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    evidence: Mapped["EvidenceRecord"] = relationship(back_populates="chain_events")


class EvidenceTransfer(Base):
    __tablename__ = "evidence_transfers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_officer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    to_officer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[TransferStatus] = mapped_column(
        Enum(TransferStatus, name="transfer_status_enum", create_type=True),
        nullable=False,
        default=TransferStatus.PENDING_ACKNOWLEDGEMENT,
    )
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledgement_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    evidence: Mapped["EvidenceRecord"] = relationship(back_populates="transfers")
