"""phase5 evidence parsing, normalisation, quarantine, duplicates and coverage

Revision ID: 0004_phase5_parsing
Revises: 0003_phase4_cases_and_evidence
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase5_parsing"
down_revision: Union[str, None] = "0003_phase4_cases_and_evidence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "parser_configurations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column(
            "parser_type",
            sa.Enum("CDR", "IPDR", "CAF", "BANK", "UPI", "TOWER", name="parser_type_enum"),
            nullable=False,
        ),
        sa.Column("version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("column_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("default_timezone", sa.String(length=64), nullable=True),
        sa.Column("default_currency", sa.String(length=12), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )

    op.create_table(
        "evidence_processing_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parser_config_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("working_copy_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("initiated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parser_type", sa.String(length=40), nullable=False),
        sa.Column("parser_name", sa.String(length=120), nullable=False),
        sa.Column("parser_version", sa.String(length=32), nullable=False),
        sa.Column("input_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum("QUEUED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED", name="processing_status_enum"),
            nullable=False,
        ),
        sa.Column("config_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warning_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quarantined_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("output_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parser_config_id"], ["parser_configurations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["working_copy_id"], ["evidence_working_copies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["initiated_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_evidence_processing_runs_case_id", "evidence_processing_runs", ["case_id"])
    op.create_index("ix_evidence_processing_runs_evidence_id", "evidence_processing_runs", ["evidence_id"])
    op.create_index("ix_evidence_processing_runs_status", "evidence_processing_runs", ["status"])
    op.create_index("ix_evidence_processing_runs_created_at", "evidence_processing_runs", ["created_at"])

    op.create_table(
        "normalized_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("processing_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("record_type", sa.String(length=40), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("source_page_number", sa.Integer(), nullable=True),
        sa.Column("source_record_id", sa.String(length=120), nullable=True),
        sa.Column("validation_status", sa.String(length=32), nullable=False),
        sa.Column("warning_messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("original_timestamp_raw", sa.String(length=120), nullable=True),
        sa.Column("original_timezone_raw", sa.String(length=64), nullable=True),
        sa.Column("normalized_timestamp_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timestamp_uncertain", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("timezone_assumption", sa.String(length=120), nullable=True),
        sa.Column("primary_identifier_raw", sa.String(length=200), nullable=True),
        sa.Column("primary_identifier_norm", sa.String(length=200), nullable=True),
        sa.Column("secondary_identifier_raw", sa.String(length=200), nullable=True),
        sa.Column("secondary_identifier_norm", sa.String(length=200), nullable=True),
        sa.Column("amount_raw", sa.String(length=80), nullable=True),
        sa.Column("amount_decimal", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=12), nullable=True),
        sa.Column("ip_address_raw", sa.String(length=64), nullable=True),
        sa.Column("ip_address_norm", sa.String(length=64), nullable=True),
        sa.Column("source_port", sa.Integer(), nullable=True),
        sa.Column("dest_ip_norm", sa.String(length=64), nullable=True),
        sa.Column("dest_port", sa.Integer(), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("normalized_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("original_row_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["processing_run_id"], ["evidence_processing_runs.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_normalized_events_case_id", "normalized_events", ["case_id"])
    op.create_index("ix_normalized_events_evidence_id", "normalized_events", ["evidence_id"])
    op.create_index("ix_normalized_events_processing_run_id", "normalized_events", ["processing_run_id"])
    op.create_index("ix_normalized_events_record_type", "normalized_events", ["record_type"])
    op.create_index("ix_normalized_events_validation_status", "normalized_events", ["validation_status"])
    op.create_index("ix_normalized_events_normalized_timestamp_utc", "normalized_events", ["normalized_timestamp_utc"])
    op.create_index("ix_normalized_events_primary_identifier_norm", "normalized_events", ["primary_identifier_norm"])
    op.create_index("ix_normalized_events_secondary_identifier_norm", "normalized_events", ["secondary_identifier_norm"])
    op.create_index("ix_normalized_events_ip_address_norm", "normalized_events", ["ip_address_norm"])
    op.create_index("ix_normalized_events_fingerprint", "normalized_events", ["fingerprint"])

    op.create_table(
        "rejected_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("processing_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("original_row_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("validation_errors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("warning_messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["processing_run_id"], ["evidence_processing_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_rejected_rows_case_id", "rejected_rows", ["case_id"])
    op.create_index("ix_rejected_rows_evidence_id", "rejected_rows", ["evidence_id"])
    op.create_index("ix_rejected_rows_processing_run_id", "rejected_rows", ["processing_run_id"])

    op.create_table(
        "duplicate_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("processing_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("matched_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("matched_evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("duplicate_kind", sa.String(length=40), nullable=False),
        sa.Column("matching_basis", sa.String(length=200), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["processing_run_id"], ["evidence_processing_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["normalized_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["matched_event_id"], ["normalized_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["matched_evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_duplicate_candidates_case_id", "duplicate_candidates", ["case_id"])
    op.create_index("ix_duplicate_candidates_processing_run_id", "duplicate_candidates", ["processing_run_id"])
    op.create_index("ix_duplicate_candidates_fingerprint", "duplicate_candidates", ["fingerprint"])

    op.create_table(
        "coverage_manifests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("processing_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parser_version", sa.String(length=32), nullable=False),
        sa.Column("requested_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observed_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observed_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("coverage_classification", sa.String(length=40), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warning_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quarantined_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_required_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("detected_gaps", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["processing_run_id"], ["evidence_processing_runs.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("processing_run_id", name="uq_coverage_manifests_run_id"),
    )
    op.create_index("ix_coverage_manifests_case_id", "coverage_manifests", ["case_id"])
    op.create_index("ix_coverage_manifests_evidence_id", "coverage_manifests", ["evidence_id"])


def downgrade() -> None:
    op.drop_table("coverage_manifests")
    op.drop_table("duplicate_candidates")
    op.drop_table("rejected_rows")
    op.drop_table("normalized_events")
    op.drop_table("evidence_processing_runs")
    op.drop_table("parser_configurations")
    op.execute("DROP TYPE IF EXISTS processing_status_enum;")
    op.execute("DROP TYPE IF EXISTS parser_type_enum;")
