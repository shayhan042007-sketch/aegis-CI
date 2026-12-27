"""phase4 case management and digital evidence intake

Revision ID: 0003_phase4_cases_and_evidence
Revises: 0002_phase3_complaints_cases
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase4_cases_and_evidence"
down_revision: Union[str, None] = "0002_phase3_complaints_cases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Extend cases & case_assignments without destroying Phase 3 data
    op.add_column("cases", sa.Column("status_reason", sa.Text(), nullable=True))
    op.create_index("ix_cases_category", "cases", ["category"], unique=False)
    op.create_index("ix_cases_district", "cases", ["district"], unique=False)
    op.create_index("ix_cases_status", "cases", ["status"], unique=False)
    op.create_index("ix_cases_created_at", "cases", ["created_at"], unique=False)

    op.drop_constraint("uq_case_assignments_case_io", "case_assignments", type_="unique")
    op.add_column("case_assignments", sa.Column("assignment_reason", sa.Text(), nullable=True))
    op.add_column("case_assignments", sa.Column("unassigned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "case_assignments",
        sa.Column("unassigned_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("case_assignments", sa.Column("unassigned_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_case_assignments_unassigned_by",
        "case_assignments",
        "users",
        ["unassigned_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_case_assignments_is_active", "case_assignments", ["is_active"], unique=False)
    # Partial unique index: at most one active assignment per (case_id, io_user_id) while preserving history
    op.execute(
        "CREATE UNIQUE INDEX uq_active_case_assignment ON case_assignments (case_id, io_user_id) WHERE is_active = true;"
    )

    op.create_table(
        "case_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=True),
        sa.Column("to_status", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_case_status_history_case_id", "case_status_history", ["case_id"], unique=False)

    op.create_table(
        "case_investigation_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_case_investigation_notes_case_id", "case_investigation_notes", ["case_id"], unique=False)

    op.create_table(
        "evidence_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("evidence_number", sa.String(length=40), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "category",
            sa.Enum("TELECOM", "FINANCIAL", "DIGITAL", name="evidence_category_enum"),
            nullable=False,
        ),
        sa.Column("evidence_type", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_organization", sa.String(length=150), nullable=False),
        sa.Column("source_reference_number", sa.String(length=120), nullable=True),
        sa.Column("date_received", sa.DateTime(timezone=True), nullable=False),
        sa.Column("coverage_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("coverage_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("receiving_officer_name", sa.String(length=150), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_rel_path", sa.String(length=500), nullable=False),
        sa.Column("declared_mime_type", sa.String(length=120), nullable=False),
        sa.Column("detected_mime_type", sa.String(length=120), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("original_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_evidence_records_evidence_number", "evidence_records", ["evidence_number"], unique=True)
    op.create_index("ix_evidence_records_case_id", "evidence_records", ["case_id"], unique=False)
    op.create_index("ix_evidence_records_category", "evidence_records", ["category"], unique=False)
    op.create_index("ix_evidence_records_evidence_type", "evidence_records", ["evidence_type"], unique=False)
    op.create_index("ix_evidence_records_original_sha256", "evidence_records", ["original_sha256"], unique=False)
    op.create_index("ix_evidence_records_created_at", "evidence_records", ["created_at"], unique=False)

    op.create_table(
        "evidence_working_copies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(length=200), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_rel_path", sa.String(length=500), nullable=False),
        sa.Column("working_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_evidence_working_copies_evidence_id", "evidence_working_copies", ["evidence_id"], unique=False)
    op.create_index("ix_evidence_working_copies_case_id", "evidence_working_copies", ["case_id"], unique=False)

    op.create_table(
        "evidence_integrity_checks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("checked_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expected_sha256", sa.String(length=64), nullable=False),
        sa.Column("computed_sha256", sa.String(length=64), nullable=True),
        sa.Column(
            "result",
            sa.Enum("VERIFIED", "INTEGRITY_MISMATCH", "MISSING_FILE", name="integrity_result_enum"),
            nullable=False,
        ),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["checked_by_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_evidence_integrity_checks_evidence_id", "evidence_integrity_checks", ["evidence_id"], unique=False)

    op.create_table(
        "evidence_chain_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("destination_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_description", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("sha256_snapshot", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_officer_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["destination_officer_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_evidence_chain_events_evidence_id", "evidence_chain_events", ["evidence_id"], unique=False)
    op.create_index("ix_evidence_chain_events_case_id", "evidence_chain_events", ["case_id"], unique=False)
    op.create_index("ix_evidence_chain_events_event_type", "evidence_chain_events", ["event_type"], unique=False)
    op.create_index("ix_evidence_chain_events_created_at", "evidence_chain_events", ["created_at"], unique=False)

    op.create_table(
        "evidence_transfers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_officer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_officer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING_ACKNOWLEDGEMENT", "ACKNOWLEDGED", name="transfer_status_enum"),
            nullable=False,
        ),
        sa.Column("initiated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledgement_remarks", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_officer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["to_officer_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_evidence_transfers_evidence_id", "evidence_transfers", ["evidence_id"], unique=False)
    op.create_index("ix_evidence_transfers_case_id", "evidence_transfers", ["case_id"], unique=False)

    # Append-only DB protection for evidence_chain_events
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_chain_event_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'evidence_chain_events is append-only; % operations are prohibited', TG_OP;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_evidence_chain_immutable
        BEFORE UPDATE OR DELETE ON evidence_chain_events
        FOR EACH ROW
        EXECUTE FUNCTION prevent_chain_event_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_evidence_chain_immutable ON evidence_chain_events;")
    op.execute("DROP FUNCTION IF EXISTS prevent_chain_event_mutation();")
    op.drop_table("evidence_transfers")
    op.drop_table("evidence_chain_events")
    op.drop_table("evidence_integrity_checks")
    op.drop_table("evidence_working_copies")
    op.drop_table("evidence_records")
    op.drop_table("case_investigation_notes")
    op.drop_table("case_status_history")
    op.execute("DROP TYPE IF EXISTS transfer_status_enum;")
    op.execute("DROP TYPE IF EXISTS integrity_result_enum;")
    op.execute("DROP TYPE IF EXISTS evidence_category_enum;")
    op.execute("DROP INDEX IF EXISTS uq_active_case_assignment;")
    op.drop_index("ix_case_assignments_is_active", table_name="case_assignments")
    op.drop_constraint("fk_case_assignments_unassigned_by", "case_assignments", type_="foreignkey")
    op.drop_column("case_assignments", "unassigned_reason")
    op.drop_column("case_assignments", "unassigned_by_user_id")
    op.drop_column("case_assignments", "unassigned_at")
    op.drop_column("case_assignments", "assignment_reason")
    op.create_unique_constraint("uq_case_assignments_case_io", "case_assignments", ["case_id", "io_user_id"])
    op.drop_index("ix_cases_created_at", table_name="cases")
    op.drop_index("ix_cases_status", table_name="cases")
    op.drop_index("ix_cases_district", table_name="cases")
    op.drop_index("ix_cases_category", table_name="cases")
    op.drop_column("cases", "status_reason")
