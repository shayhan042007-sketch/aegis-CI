"""phase0 lifecycle safety: claim keys, intelligence snapshots, review history

Revision ID: 0009_phase0_lifecycle_safety
Revises: 0008_phase9_reports
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0009_phase0_lifecycle_safety"
down_revision: Union[str, None] = "0008_phase9_reports"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "investigation_claims",
        sa.Column("generation_key", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_investigation_claims_case_generation_key",
        "investigation_claims",
        ["case_id", "generation_key"],
        unique=True,
        postgresql_where=sa.text("generation_key IS NOT NULL"),
    )

    op.add_column(
        "intel_analysis_runs",
        sa.Column("result_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )

    op.create_table(
        "intel_relationship_review_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("decision_number", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relationship_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("relationship_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("relationship_type", sa.String(length=60), nullable=False),
        sa.Column("source_entity_key", sa.String(length=320), nullable=False),
        sa.Column("target_entity_key", sa.String(length=320), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_intel_relationship_review_history_case_id",
        "intel_relationship_review_history",
        ["case_id"],
    )
    op.create_index(
        "ix_intel_relationship_review_history_fingerprint",
        "intel_relationship_review_history",
        ["relationship_fingerprint"],
    )
    op.create_index(
        "ix_intel_relationship_review_history_created_at",
        "intel_relationship_review_history",
        ["created_at"],
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_intel_relationship_review_history_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'intel_relationship_review_history is append-only; % operations are prohibited', TG_OP;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_intel_relationship_review_history_immutable
        BEFORE UPDATE OR DELETE ON intel_relationship_review_history
        FOR EACH ROW
        EXECUTE FUNCTION prevent_intel_relationship_review_history_mutation();
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    protected = bind.execute(
        sa.text(
            "SELECT "
            "EXISTS (SELECT 1 FROM intel_relationship_review_history LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM intel_analysis_runs WHERE result_snapshot IS NOT NULL LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM investigation_claims WHERE generation_key IS NOT NULL LIMIT 1)"
        )
    ).scalar_one()
    if protected:
        raise RuntimeError(
            "Refusing to downgrade 0009: Phase 0 review, snapshot, or claim-generation data exists. "
            "Retain revision 0009 and roll back application code instead."
        )

    op.execute(
        "DROP TRIGGER IF EXISTS trg_intel_relationship_review_history_immutable "
        "ON intel_relationship_review_history;"
    )
    op.execute("DROP FUNCTION IF EXISTS prevent_intel_relationship_review_history_mutation();")
    op.drop_index(
        "ix_intel_relationship_review_history_created_at",
        table_name="intel_relationship_review_history",
    )
    op.drop_index(
        "ix_intel_relationship_review_history_fingerprint",
        table_name="intel_relationship_review_history",
    )
    op.drop_index(
        "ix_intel_relationship_review_history_case_id",
        table_name="intel_relationship_review_history",
    )
    op.drop_table("intel_relationship_review_history")
    op.drop_column("intel_analysis_runs", "result_snapshot")
    op.drop_index(
        "uq_investigation_claims_case_generation_key",
        table_name="investigation_claims",
    )
    op.drop_column("investigation_claims", "generation_key")
