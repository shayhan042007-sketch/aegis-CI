"""phase7 apci proof-carrying claims, assumption ledger, sweeps and auv

Revision ID: 0006_phase7_apci_claims
Revises: 0005_phase6_intelligence
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase7_apci_claims"
down_revision: Union[str, None] = "0005_phase6_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("proposed_statement", sa.Text(), nullable=False),
        sa.Column("claim_statement", sa.Text(), nullable=False),
        sa.Column("claim_category", sa.String(length=60), nullable=False),
        sa.Column("claim_type", sa.String(length=32), nullable=False),
        sa.Column("robustness", sa.String(length=20), nullable=False),
        sa.Column("robustness_explanation", sa.Text(), nullable=False),
        sa.Column("semantic_ceiling_statement", sa.Text(), nullable=False),
        sa.Column("semantic_ceiling_violated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("coverage_limitations", sa.Text(), nullable=True),
        sa.Column("alternative_interpretations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("intel_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("computation_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_investigation_claims_case_id", "investigation_claims", ["case_id"])
    op.create_index("ix_investigation_claims_claim_category", "investigation_claims", ["claim_category"])
    op.create_index("ix_investigation_claims_robustness", "investigation_claims", ["robustness"])
    op.create_index("ix_investigation_claims_created_at", "investigation_claims", ["created_at"])

    op.create_table(
        "claim_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("claim_statement", sa.Text(), nullable=False),
        sa.Column("robustness", sa.String(length=20), nullable=False),
        sa.Column("robustness_explanation", sa.Text(), nullable=False),
        sa.Column("semantic_ceiling_violated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("change_reason", sa.Text(), nullable=False),
        sa.Column("canonical_input_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_hash", sa.String(length=64), nullable=False),
        sa.Column("computation_version", sa.String(length=32), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_claim_versions_claim_id", "claim_versions", ["claim_id"])

    op.create_table(
        "claim_evidence_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_sha256", sa.String(length=64), nullable=False),
        sa.Column("processing_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("normalized_event_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_row_number", sa.Integer(), nullable=True),
        sa.Column("source_page_number", sa.Integer(), nullable=True),
        sa.Column("relevant_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("provenance_note", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["processing_run_id"], ["evidence_processing_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["normalized_event_id"], ["normalized_events.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_claim_evidence_links_claim_id", "claim_evidence_links", ["claim_id"])
    op.create_index("ix_claim_evidence_links_evidence_id", "claim_evidence_links", ["evidence_id"])

    op.create_table(
        "claim_assumptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("reason_required", sa.Text(), nullable=False),
        sa.Column("supporting_basis", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="UNRESOLVED"),
        sa.Column("is_critical", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("impact_if_false", sa.Text(), nullable=False),
        sa.Column("evidence_needed_to_resolve", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_claim_assumptions_claim_id", "claim_assumptions", ["claim_id"])
    op.create_index("ix_claim_assumptions_case_id", "claim_assumptions", ["case_id"])
    op.create_index("ix_claim_assumptions_category", "claim_assumptions", ["category"])
    op.create_index("ix_claim_assumptions_status", "claim_assumptions", ["status"])

    op.create_table(
        "assumption_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("assumption_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=False),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assumption_id"], ["claim_assumptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_assumption_history_assumption_id", "assumption_history", ["assumption_id"])

    op.create_table(
        "interpretation_sweeps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claim_version", sa.Integer(), nullable=False),
        sa.Column("tested_assumptions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resulting_robustness", sa.String(length=20), nullable=False),
        sa.Column("computation_version", sa.String(length=32), nullable=False),
        sa.Column("scope_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_interpretation_sweeps_claim_id", "interpretation_sweeps", ["claim_id"])

    op.create_table(
        "interpretation_scenarios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("sweep_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scenario_key", sa.String(length=80), nullable=False),
        sa.Column("scenario_description", sa.Text(), nullable=False),
        sa.Column("assumption_tested", sa.Text(), nullable=False),
        sa.Column("claim_survives", sa.Boolean(), nullable=False),
        sa.Column("outcome_summary", sa.Text(), nullable=False),
        sa.Column("evidence_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["sweep_id"], ["interpretation_sweeps.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_interpretation_scenarios_sweep_id", "interpretation_scenarios", ["sweep_id"])

    op.create_table(
        "claim_counter_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("counter_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("source_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_claim_counter_evidence_claim_id", "claim_counter_evidence", ["claim_id"])

    op.create_table(
        "claim_verification_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claim_version", sa.Integer(), nullable=False),
        sa.Column("computation_version", sa.String(length=32), nullable=False),
        sa.Column("rule_config_version", sa.String(length=32), nullable=False),
        sa.Column("canonical_input", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output_hash", sa.String(length=64), nullable=False),
        sa.Column("verification_passed", sa.Boolean(), nullable=False),
        sa.Column("checks_detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("executed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["executed_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_claim_verification_runs_claim_id", "claim_verification_runs", ["claim_id"])

    op.create_table(
        "claim_dependencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dependency_type", sa.String(length=40), nullable=False),
        sa.Column("dependency_object_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_claim_dependencies_case_id", "claim_dependencies", ["case_id"])
    op.create_index("ix_claim_dependencies_claim_id", "claim_dependencies", ["claim_id"])
    op.create_index("ix_claim_dependencies_dependency_object_id", "claim_dependencies", ["dependency_object_id"])

    op.create_table(
        "auv_evaluations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_title", sa.String(length=220), nullable=False),
        sa.Column("suggested_evidence_request", sa.Text(), nullable=False),
        sa.Column("assumption_category", sa.String(length=60), nullable=False),
        sa.Column("auv_score", sa.Float(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("affected_claim_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("affected_assumption_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("resolves_blocking_issue", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("effort_weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("formula_used", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_auv_evaluations_case_id", "auv_evaluations", ["case_id"])
    op.create_index("ix_auv_evaluations_auv_score", "auv_evaluations", ["auv_score"])


def downgrade() -> None:
    op.drop_table("auv_evaluations")
    op.drop_table("claim_dependencies")
    op.drop_table("claim_verification_runs")
    op.drop_table("claim_counter_evidence")
    op.drop_table("interpretation_scenarios")
    op.drop_table("interpretation_sweeps")
    op.drop_table("assumption_history")
    op.drop_table("claim_assumptions")
    op.drop_table("claim_evidence_links")
    op.drop_table("claim_versions")
    op.drop_table("investigation_claims")
