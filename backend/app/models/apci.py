import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Index,
    String,
    Text,
    text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class InvestigationClaim(Base):
    """Proof-carrying analytical claim (Module A)."""

    __tablename__ = "investigation_claims"
    __table_args__ = (
        Index(
            "uq_investigation_claims_case_generation_key",
            "case_id",
            "generation_key",
            unique=True,
            postgresql_where=text("generation_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    proposed_statement: Mapped[str] = mapped_column(Text, nullable=False)
    claim_statement: Mapped[str] = mapped_column(Text, nullable=False)
    claim_category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    claim_type: Mapped[str] = mapped_column(String(32), nullable=False)  # OBSERVATION | INFERENCE | HYPOTHESIS
    robustness: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # ROBUST | FRAGILE | BLOCKED
    robustness_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    semantic_ceiling_statement: Mapped[str] = mapped_column(Text, nullable=False)
    semantic_ceiling_violated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    coverage_limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    alternative_interpretations: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    intel_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    computation_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    generation_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    material_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    stale_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stale_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    versions: Mapped[list["ClaimVersion"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="ClaimVersion.version_number"
    )
    evidence_links: Mapped[list["ClaimEvidenceLink"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    assumptions: Mapped[list["ClaimAssumption"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    counter_evidence: Mapped[list["ClaimCounterEvidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    sweeps: Mapped[list["InterpretationSweep"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="InterpretationSweep.created_at"
    )
    verifications: Mapped[list["ClaimVerificationRun"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="ClaimVerificationRun.executed_at"
    )
    intelligence_reference_history: Mapped[list["ClaimIntelligenceReferenceHistory"]] = relationship(
        back_populates="claim", order_by="ClaimIntelligenceReferenceHistory.observed_at"
    )


class ClaimIntelligenceReferenceHistory(Base):
    """Append-only intelligence pointers observed for a claim, never evidence links."""

    __tablename__ = "claim_intelligence_reference_history"
    __table_args__ = (
        CheckConstraint(
            "reference_role IN ('ORIGINAL_INTELLIGENCE', 'NEWLY_DISCOVERED_INTELLIGENCE')",
            name="ck_claim_intel_reference_role",
        ),
        Index(
            "ix_claim_intel_reference_history_claim_observed",
            "claim_id",
            "observed_at",
        ),
        Index(
            "uq_claim_intel_original_reference",
            "claim_id",
            "reference_key",
            unique=True,
            postgresql_where=text("reference_role = 'ORIGINAL_INTELLIGENCE'"),
        ),
        Index(
            "uq_claim_intel_discovered_reference_batch",
            "claim_id",
            "generation_batch_id",
            "reference_key",
            unique=True,
            postgresql_where=text("reference_role = 'NEWLY_DISCOVERED_INTELLIGENCE'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="RESTRICT"), nullable=False
    )
    generation_batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reference_role: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_key: Mapped[str] = mapped_column(String(64), nullable=False)
    reference_type: Mapped[str] = mapped_column(String(80), nullable=False)
    reference_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="intelligence_reference_history")


class ClaimStalenessHistory(Base):
    """Append-only record of generated-claim change detection and IO acknowledgement."""

    __tablename__ = "claim_staleness_history"
    __table_args__ = (
        Index("ix_claim_staleness_claim_created", "claim_id", "created_at"),
        CheckConstraint("event_type IN ('STALE', 'ACKNOWLEDGED')", name="ck_claim_staleness_event"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="RESTRICT"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    previous_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observed_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ClaimVersion(Base):
    """Immutable snapshot of each claim version for auditability and selective reassessment."""

    __tablename__ = "claim_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    claim_statement: Mapped[str] = mapped_column(Text, nullable=False)
    robustness: Mapped[str] = mapped_column(String(20), nullable=False)
    robustness_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    semantic_ceiling_violated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    change_reason: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_input_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    output_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    computation_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="versions")


class ClaimEvidenceLink(Base):
    """Traceable link between a claim and its source evidence/event/hash."""

    __tablename__ = "claim_evidence_links"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_records.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("evidence_processing_runs.id", ondelete="SET NULL"), nullable=True
    )
    normalized_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("normalized_events.id", ondelete="SET NULL"), nullable=True
    )
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    relevant_fields: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    provenance_note: Mapped[str] = mapped_column(Text, nullable=False)

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="evidence_links")


class ClaimAssumption(Base):
    """First-class Assumption Ledger record (Module B)."""

    __tablename__ = "claim_assumptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    reason_required: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="UNRESOLVED", nullable=False, index=True
    )  # UNRESOLVED | SUPPORTED | REJECTED | NOT_APPLICABLE
    is_critical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    impact_if_false: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_needed_to_resolve: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="assumptions")
    history: Mapped[list["AssumptionHistory"]] = relationship(
        back_populates="assumption", cascade="all, delete-orphan", order_by="AssumptionHistory.changed_at"
    )


class AssumptionHistory(Base):
    __tablename__ = "assumption_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assumption_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("claim_assumptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str] = mapped_column(String(32), nullable=False)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    assumption: Mapped["ClaimAssumption"] = relationship(back_populates="history")


class InterpretationSweep(Base):
    """Deterministic Interpretation Sweep run (Module C)."""

    __tablename__ = "interpretation_sweeps"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_version: Mapped[int] = mapped_column(Integer, nullable=False)
    tested_assumptions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    resulting_robustness: Mapped[str] = mapped_column(String(20), nullable=False)
    computation_version: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_note: Mapped[str] = mapped_column(
        Text,
        default="Only configured plausible deterministic scenarios were evaluated.",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="sweeps")
    scenarios: Mapped[list["InterpretationScenario"]] = relationship(
        back_populates="sweep", cascade="all, delete-orphan"
    )


class InterpretationScenario(Base):
    __tablename__ = "interpretation_scenarios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sweep_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interpretation_sweeps.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scenario_key: Mapped[str] = mapped_column(String(80), nullable=False)
    scenario_description: Mapped[str] = mapped_column(Text, nullable=False)
    assumption_tested: Mapped[str] = mapped_column(Text, nullable=False)
    claim_survives: Mapped[bool] = mapped_column(Boolean, nullable=False)
    outcome_summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    sweep: Mapped["InterpretationSweep"] = relationship(back_populates="scenarios")


class ClaimCounterEvidence(Base):
    """Counter-evidence and alternative explanations (Module F)."""

    __tablename__ = "claim_counter_evidence"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    counter_type: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # CRITICAL | MODERATE | ADVISORY
    source_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="counter_evidence")


class ClaimVerificationRun(Base):
    """Deterministic reproducibility & hash verification run."""

    __tablename__ = "claim_verification_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_version: Mapped[int] = mapped_column(Integer, nullable=False)
    computation_version: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_config_version: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_input: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    output_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checks_detail: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    executed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    claim: Mapped["InvestigationClaim"] = relationship(back_populates="verifications")


class ClaimDependency(Base):
    """Tracks which entity/evidence/intel objects a claim depends on for selective reassessment."""

    __tablename__ = "claim_dependencies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigation_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dependency_type: Mapped[str] = mapped_column(String(40), nullable=False)  # EVIDENCE | RELATIONSHIP | DUPLICATE | ASSUMPTION
    dependency_object_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class AuvEvaluation(Base):
    """Assumption Unlock Value (AUV) evidence-request prioritisation (Module G)."""

    __tablename__ = "auv_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_title: Mapped[str] = mapped_column(String(220), nullable=False)
    suggested_evidence_request: Mapped[str] = mapped_column(Text, nullable=False)
    assumption_category: Mapped[str] = mapped_column(String(60), nullable=False)
    auv_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)  # HIGH | MEDIUM | LOW
    affected_claim_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    affected_assumption_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    resolves_blocking_issue: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    effort_weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    formula_used: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
