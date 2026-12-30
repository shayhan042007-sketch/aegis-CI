"""Append-only investigator scam-typology review ledger.

Revision ID: 0014_scam_typology_review
Revises: 0013_lead_review_history
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0014_scam_typology_review"
down_revision: Union[str, None] = "0013_lead_review_history"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "intel_scam_typology_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("decision_number", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("classification_fingerprint", sa.String(64), nullable=False),
        sa.Column("typology_key", sa.String(80), nullable=False),
        sa.Column("decision", sa.String(40), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("investigator_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("taxonomy_version", sa.String(100), nullable=False),
        sa.Column("classification_score", sa.Float(), nullable=False),
        sa.Column("source_event_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_evidence_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("request_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.CheckConstraint(
            "decision IN ('supported_for_review', 'not_supported', 'needs_more_information')",
            name="ck_intel_scam_typology_review_decision",
        ),
        sa.CheckConstraint("classification_score >= 0.0 AND classification_score <= 100.0", name="ck_intel_scam_typology_review_score"),
        sa.CheckConstraint("classification_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_intel_scam_typology_review_fingerprint"),
        sa.CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="ck_intel_scam_typology_review_request_hash"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["investigator_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_intel_scam_typology_review_case_decision", "intel_scam_typology_reviews", ["case_id", "decision_number"])
    op.create_index("ix_intel_scam_typology_review_fingerprint_decision", "intel_scam_typology_reviews", ["case_id", "classification_fingerprint", "decision_number"])
    op.create_index("uq_intel_scam_typology_review_request_key", "intel_scam_typology_reviews", ["case_id", "request_key"], unique=True)
    op.execute(
        """CREATE OR REPLACE FUNCTION prevent_intel_scam_typology_review_mutation()
        RETURNS TRIGGER AS $$ BEGIN
            RAISE EXCEPTION 'intel_scam_typology_reviews is append-only; % operations are prohibited', TG_OP;
        END; $$ LANGUAGE plpgsql;"""
    )
    op.execute(
        "CREATE TRIGGER trg_intel_scam_typology_review_no_row_mutation "
        "BEFORE UPDATE OR DELETE ON intel_scam_typology_reviews "
        "FOR EACH ROW EXECUTE FUNCTION prevent_intel_scam_typology_review_mutation();"
    )
    op.execute(
        "CREATE TRIGGER trg_intel_scam_typology_review_no_truncate "
        "BEFORE TRUNCATE ON intel_scam_typology_reviews "
        "FOR EACH STATEMENT EXECUTE FUNCTION prevent_intel_scam_typology_review_mutation();"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE intel_scam_typology_reviews FROM PUBLIC;")


def downgrade() -> None:
    bind = op.get_bind()
    protected = bind.execute(sa.text("SELECT EXISTS (SELECT 1 FROM intel_scam_typology_reviews LIMIT 1)")).scalar_one()
    if protected:
        raise RuntimeError("Refusing to downgrade 0014: scam-typology review events exist. Preserve the append-only decision history.")
    op.execute("DROP TRIGGER IF EXISTS trg_intel_scam_typology_review_no_row_mutation ON intel_scam_typology_reviews;")
    op.execute("DROP TRIGGER IF EXISTS trg_intel_scam_typology_review_no_truncate ON intel_scam_typology_reviews;")
    op.execute("DROP FUNCTION IF EXISTS prevent_intel_scam_typology_review_mutation();")
    op.drop_index("uq_intel_scam_typology_review_request_key", table_name="intel_scam_typology_reviews")
    op.drop_index("ix_intel_scam_typology_review_fingerprint_decision", table_name="intel_scam_typology_reviews")
    op.drop_index("ix_intel_scam_typology_review_case_decision", table_name="intel_scam_typology_reviews")
    op.drop_table("intel_scam_typology_reviews")
