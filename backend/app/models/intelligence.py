import uuid
from sqlalchemy import text
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Identity,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IntelligenceAnalysisRun(Base):
    __tablename__ = "intel_analysis_runs"
    __table_args__ = (
        Index(
            "uq_intel_analysis_run_idempotency",
            "case_id",
            "module_name",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    module_name: Mapped[str] = mapped_column(String(60), nullable=False)
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    initiated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    config_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    result_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class IntelEntity(Base):
    __tablename__ = "intel_entities"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    canonical_value: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    confidence_category: Mapped[str] = mapped_column(String(32), nullable=False)
    source_event_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IntelEntityIdentifier(Base):
    __tablename__ = "intel_entity_identifiers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intel_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    identifier_type: Mapped[str] = mapped_column(String(40), nullable=False)
    raw_value: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False
    )
    source_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("normalized_events.id", ondelete="CASCADE"), nullable=False
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)


class IntelIdentityWindow(Base):
    """Identity Lifecycle Ledger tracking temporal validity and reissued numbers."""

    __tablename__ = "intel_identity_windows"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    identifier_type: Mapped[str] = mapped_column(String(40), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    holder_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intel_entities.id", ondelete="CASCADE"), nullable=False
    )
    holder_name: Mapped[str] = mapped_column(String(255), nullable=False)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    is_reissued_conflict: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    conflict_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_category: Mapped[str] = mapped_column(String(32), nullable=False)
    source_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("normalized_events.id", ondelete="CASCADE"), nullable=False
    )
    source_evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IntelEntityRelationship(Base):
    __tablename__ = "intel_entity_relationships"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intel_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intel_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    confidence_category: Mapped[str] = mapped_column(String(32), nullable=False)
    match_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_inferred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), default="PENDING_REVIEW", nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_event_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    source_evidence_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IntelRelationshipReviewHistory(Base):
    """Append-only record of IO decisions about generated entity relationships."""

    __tablename__ = "intel_relationship_review_history"
    __table_args__ = (
        Index(
            "uq_intel_relationship_review_request_key",
            "case_id",
            "request_key",
            unique=True,
            postgresql_where=text("request_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_number: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    relationship_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    request_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    request_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    relationship_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    relationship_type: Mapped[str] = mapped_column(String(60), nullable=False)
    source_entity_key: Mapped[str] = mapped_column(String(320), nullable=False)
    target_entity_key: Mapped[str] = mapped_column(String(320), nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class IntelGuidanceStatusHistory(Base):
    """Append-only history of investigator decisions on generated guidance."""

    __tablename__ = "intel_guidance_status_history"
    __table_args__ = (
        Index("ix_intel_guidance_history_case_id", "case_id"),
        Index("ix_intel_guidance_history_fingerprint", "guidance_fingerprint"),
        Index("ix_intel_guidance_history_decision", "case_id", "guidance_fingerprint", "decision_number"),
        Index(
            "uq_intel_guidance_request_key",
            "case_id",
            "request_key",
            unique=True,
            postgresql_where=text("request_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_number: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False
    )
    guidance_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source_guidance_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    request_key: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    request_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    migration_backfill: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IntelLeadReviewHistory(Base):
    """Append-only investigator dispositions of model-generated lead suggestions."""

    __tablename__ = "intel_lead_review_history"
    __table_args__ = (
        Index("ix_intel_lead_review_case_decision", "case_id", "decision_number"),
        Index("ix_intel_lead_review_fingerprint_decision", "case_id", "lead_fingerprint", "decision_number"),
        Index(
            "uq_intel_lead_review_request_key",
            "case_id",
            "request_key",
            unique=True,
        ),
        CheckConstraint(
            "disposition IN ('investigating', 'useful', 'not_actionable', 'deferred')",
            name="ck_intel_lead_review_disposition",
        ),
        CheckConstraint("model_score >= 0.0 AND model_score <= 1.0", name="ck_intel_lead_review_score"),
        CheckConstraint("lead_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_intel_lead_review_fingerprint_sha256"),
        CheckConstraint("model_artifact_sha256 ~ '^[0-9a-f]{64}$'", name="ck_intel_lead_review_artifact_sha256"),
        CheckConstraint("graph_snapshot_ref ~ '^sha256:[0-9a-f]{64}$'", name="ck_intel_lead_review_graph_snapshot"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="ck_intel_lead_review_request_hash"),
        CheckConstraint("source_node_ref <> target_node_ref", name="ck_intel_lead_review_distinct_endpoints"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_number: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False
    )
    lead_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source_node_ref: Mapped[str] = mapped_column(String(320), nullable=False)
    target_node_ref: Mapped[str] = mapped_column(String(320), nullable=False)
    disposition: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    investigator_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    model_artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(80), nullable=False)
    graph_snapshot_ref: Mapped[str] = mapped_column(String(71), nullable=False)
    model_score: Mapped[float] = mapped_column(Float, nullable=False)
    explanation_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_event_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    source_evidence_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    request_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class IntelScamTypologyReview(Base):
    """Append-only investigator review of one case typology suggestion snapshot."""

    __tablename__ = "intel_scam_typology_reviews"
    __table_args__ = (
        Index("ix_intel_scam_typology_review_case_decision", "case_id", "decision_number"),
        Index("ix_intel_scam_typology_review_fingerprint_decision", "case_id", "classification_fingerprint", "decision_number"),
        Index("uq_intel_scam_typology_review_request_key", "case_id", "request_key", unique=True),
        CheckConstraint(
            "decision IN ('supported_for_review', 'not_supported', 'needs_more_information')",
            name="ck_intel_scam_typology_review_decision",
        ),
        CheckConstraint("classification_score >= 0.0 AND classification_score <= 100.0", name="ck_intel_scam_typology_review_score"),
        CheckConstraint("classification_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_intel_scam_typology_review_fingerprint"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="ck_intel_scam_typology_review_request_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_number: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="RESTRICT"), nullable=False)
    classification_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    typology_key: Mapped[str] = mapped_column(String(80), nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    investigator_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    taxonomy_version: Mapped[str] = mapped_column(String(100), nullable=False)
    classification_score: Mapped[float] = mapped_column(Float, nullable=False)
    source_event_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    source_evidence_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    request_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class IntelCorrelation(Base):
    __tablename__ = "intel_correlations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    correlation_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    attribution_grade: Mapped[str] = mapped_column(String(40), nullable=False)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    time_window_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_timezone_uncertain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_event_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    source_evidence_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IntelPattern(Base):
    __tablename__ = "intel_patterns"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pattern_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    alternative_explanations: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity_hint: Mapped[str] = mapped_column(String(20), nullable=False)
    threshold_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    triggering_event_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    source_evidence_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IntelGuidanceItem(Base):
    __tablename__ = "intel_guidance_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    missing_or_uncertain: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", nullable=False, index=True)
    entity_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evidence_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
