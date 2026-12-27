"""phase6 deterministic investigation intelligence engine

Revision ID: 0005_phase6_intelligence
Revises: 0004_phase5_parsing
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase6_intelligence"
down_revision: Union[str, None] = "0004_phase5_parsing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "intel_analysis_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("module_name", sa.String(length=60), nullable=False),
        sa.Column("initiated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="COMPLETED"),
        sa.Column("config_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["initiated_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_intel_analysis_runs_case_id", "intel_analysis_runs", ["case_id"])
    op.create_index("ix_intel_analysis_runs_created_at", "intel_analysis_runs", ["created_at"])

    op.create_table(
        "intel_entities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("canonical_value", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("confidence_category", sa.String(length=32), nullable=False),
        sa.Column("source_event_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_intel_entities_case_id", "intel_entities", ["case_id"])
    op.create_index("ix_intel_entities_entity_type", "intel_entities", ["entity_type"])
    op.create_index("ix_intel_entities_canonical_value", "intel_entities", ["canonical_value"])

    op.create_table(
        "intel_entity_identifiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("identifier_type", sa.String(length=40), nullable=False),
        sa.Column("raw_value", sa.String(length=255), nullable=False),
        sa.Column("normalized_value", sa.String(length=255), nullable=False),
        sa.Column("source_evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["entity_id"], ["intel_entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_event_id"], ["normalized_events.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_intel_entity_identifiers_case_id", "intel_entity_identifiers", ["case_id"])
    op.create_index("ix_intel_entity_identifiers_entity_id", "intel_entity_identifiers", ["entity_id"])
    op.create_index("ix_intel_entity_identifiers_normalized_value", "intel_entity_identifiers", ["normalized_value"])

    op.create_table(
        "intel_identity_windows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("identifier_type", sa.String(length=40), nullable=False),
        sa.Column("identifier_value", sa.String(length=255), nullable=False),
        sa.Column("holder_entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("holder_name", sa.String(length=255), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_reissued_conflict", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("conflict_note", sa.Text(), nullable=True),
        sa.Column("confidence_category", sa.String(length=32), nullable=False),
        sa.Column("source_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["holder_entity_id"], ["intel_entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_event_id"], ["normalized_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_intel_identity_windows_case_id", "intel_identity_windows", ["case_id"])
    op.create_index("ix_intel_identity_windows_identifier_value", "intel_identity_windows", ["identifier_value"])
    op.create_index("ix_intel_identity_windows_valid_from", "intel_identity_windows", ["valid_from"])
    op.create_index("ix_intel_identity_windows_valid_to", "intel_identity_windows", ["valid_to"])

    op.create_table(
        "intel_entity_relationships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relationship_type", sa.String(length=60), nullable=False),
        sa.Column("confidence_category", sa.String(length=32), nullable=False),
        sa.Column("match_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("is_inferred", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("review_status", sa.String(length=32), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("source_event_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_evidence_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_entity_id"], ["intel_entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_entity_id"], ["intel_entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_intel_entity_relationships_case_id", "intel_entity_relationships", ["case_id"])
    op.create_index("ix_intel_entity_relationships_source_entity_id", "intel_entity_relationships", ["source_entity_id"])
    op.create_index("ix_intel_entity_relationships_target_entity_id", "intel_entity_relationships", ["target_entity_id"])
    op.create_index("ix_intel_entity_relationships_relationship_type", "intel_entity_relationships", ["relationship_type"])

    op.create_table(
        "intel_correlations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("correlation_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("attribution_grade", sa.String(length=40), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("time_window_minutes", sa.Integer(), nullable=True),
        sa.Column("is_timezone_uncertain", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source_event_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_evidence_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_intel_correlations_case_id", "intel_correlations", ["case_id"])
    op.create_index("ix_intel_correlations_correlation_type", "intel_correlations", ["correlation_type"])

    op.create_table(
        "intel_patterns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pattern_type", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("alternative_explanations", sa.Text(), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("severity_hint", sa.String(length=20), nullable=False),
        sa.Column("threshold_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("triggering_event_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_evidence_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_intel_patterns_case_id", "intel_patterns", ["case_id"])
    op.create_index("ix_intel_patterns_pattern_type", "intel_patterns", ["pattern_type"])

    op.create_table(
        "intel_guidance_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("missing_or_uncertain", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="OPEN"),
        sa.Column("entity_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evidence_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_intel_guidance_items_case_id", "intel_guidance_items", ["case_id"])
    op.create_index("ix_intel_guidance_items_priority", "intel_guidance_items", ["priority"])
    op.create_index("ix_intel_guidance_items_status", "intel_guidance_items", ["status"])


def downgrade() -> None:
    op.drop_table("intel_guidance_items")
    op.drop_table("intel_patterns")
    op.drop_table("intel_correlations")
    op.drop_table("intel_entity_relationships")
    op.drop_table("intel_identity_windows")
    op.drop_table("intel_entity_identifiers")
    op.drop_table("intel_entities")
    op.drop_table("intel_analysis_runs")
