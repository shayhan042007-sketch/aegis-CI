"""Persist immutable investigator dispositions of model-generated leads.

Revision ID: 0013_lead_review_history
Revises: 0012_operation_idempotency
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0013_lead_review_history"
down_revision: Union[str, None] = "0012_operation_idempotency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "intel_lead_review_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("decision_number", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_fingerprint", sa.String(64), nullable=False),
        sa.Column("source_node_ref", sa.String(320), nullable=False),
        sa.Column("target_node_ref", sa.String(320), nullable=False),
        sa.Column("disposition", sa.String(32), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("investigator_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("model_version", sa.String(80), nullable=False),
        sa.Column("model_artifact_sha256", sa.String(64), nullable=False),
        sa.Column("feature_schema_version", sa.String(80), nullable=False),
        sa.Column("graph_snapshot_ref", sa.String(71), nullable=False),
        sa.Column("model_score", sa.Float(), nullable=False),
        sa.Column("explanation_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_event_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_evidence_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("request_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.CheckConstraint(
            "disposition IN ('investigating', 'useful', 'not_actionable', 'deferred')",
            name="ck_intel_lead_review_disposition",
        ),
        sa.CheckConstraint("model_score >= 0.0 AND model_score <= 1.0", name="ck_intel_lead_review_score"),
        sa.CheckConstraint("source_node_ref <> target_node_ref", name="ck_intel_lead_review_distinct_endpoints"),
        sa.CheckConstraint("lead_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_intel_lead_review_fingerprint_sha256"),
        sa.CheckConstraint("model_artifact_sha256 ~ '^[0-9a-f]{64}$'", name="ck_intel_lead_review_artifact_sha256"),
        sa.CheckConstraint("graph_snapshot_ref ~ '^sha256:[0-9a-f]{64}$'", name="ck_intel_lead_review_graph_snapshot"),
        sa.CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="ck_intel_lead_review_request_hash"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["investigator_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_intel_lead_review_case_decision",
        "intel_lead_review_history",
        ["case_id", "decision_number"],
    )
    op.create_index(
        "ix_intel_lead_review_fingerprint_decision",
        "intel_lead_review_history",
        ["case_id", "lead_fingerprint", "decision_number"],
    )
    op.create_index(
        "uq_intel_lead_review_request_key",
        "intel_lead_review_history",
        ["case_id", "request_key"],
        unique=True,
    )
    op.execute(
        """CREATE OR REPLACE FUNCTION prevent_intel_lead_review_history_mutation()
        RETURNS TRIGGER AS $$ BEGIN
            RAISE EXCEPTION 'intel_lead_review_history is append-only; % operations are prohibited', TG_OP;
        END; $$ LANGUAGE plpgsql;"""
    )
    op.execute(
        "CREATE TRIGGER trg_intel_lead_review_history_no_row_mutation "
        "BEFORE UPDATE OR DELETE ON intel_lead_review_history "
        "FOR EACH ROW EXECUTE FUNCTION prevent_intel_lead_review_history_mutation();"
    )
    op.execute(
        "CREATE TRIGGER trg_intel_lead_review_history_no_truncate "
        "BEFORE TRUNCATE ON intel_lead_review_history "
        "FOR EACH STATEMENT EXECUTE FUNCTION prevent_intel_lead_review_history_mutation();"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE intel_lead_review_history FROM PUBLIC;")


def downgrade() -> None:
    bind = op.get_bind()
    protected = bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM intel_lead_review_history LIMIT 1)")
    ).scalar_one()
    if protected:
        raise RuntimeError(
            "Refusing to downgrade 0013: lead disposition events exist. "
            "Retain revision 0013 and roll back application code without deleting review history."
        )
    op.execute("DROP TRIGGER IF EXISTS trg_intel_lead_review_history_no_row_mutation ON intel_lead_review_history;")
    op.execute("DROP TRIGGER IF EXISTS trg_intel_lead_review_history_no_truncate ON intel_lead_review_history;")
    op.execute("DROP FUNCTION IF EXISTS prevent_intel_lead_review_history_mutation();")
    op.drop_index("uq_intel_lead_review_request_key", table_name="intel_lead_review_history")
    op.drop_index("ix_intel_lead_review_fingerprint_decision", table_name="intel_lead_review_history")
    op.drop_index("ix_intel_lead_review_case_decision", table_name="intel_lead_review_history")
    op.drop_table("intel_lead_review_history")
