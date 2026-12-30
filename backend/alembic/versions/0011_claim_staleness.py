"""Track generated claim material changes without rewriting investigator work.

Revision ID: 0011_claim_staleness
Revises: 0010_phase0_lifecycle_hardening
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0011_claim_staleness"
down_revision: Union[str, None] = "0010_phase0_lifecycle_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("investigation_claims", sa.Column("material_digest", sa.String(64), nullable=True))
    op.add_column(
        "investigation_claims",
        sa.Column("is_stale", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("investigation_claims", sa.Column("stale_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("investigation_claims", sa.Column("stale_reason", sa.Text(), nullable=True))
    op.create_table(
        "claim_staleness_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(20), nullable=False),
        sa.Column("previous_digest", sa.String(64), nullable=True),
        sa.Column("observed_digest", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("event_type IN ('STALE', 'ACKNOWLEDGED')", name="ck_claim_staleness_event"),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_claim_staleness_claim_created",
        "claim_staleness_history",
        ["claim_id", "created_at"],
    )
    op.execute(
        """CREATE OR REPLACE FUNCTION prevent_claim_staleness_history_mutation()
        RETURNS TRIGGER AS $$ BEGIN
            RAISE EXCEPTION 'claim_staleness_history is append-only; % operations are prohibited', TG_OP;
        END; $$ LANGUAGE plpgsql;"""
    )
    op.execute(
        "CREATE TRIGGER trg_claim_staleness_history_no_row_mutation "
        "BEFORE UPDATE OR DELETE ON claim_staleness_history "
        "FOR EACH ROW EXECUTE FUNCTION prevent_claim_staleness_history_mutation();"
    )
    op.execute(
        "CREATE TRIGGER trg_claim_staleness_history_no_truncate "
        "BEFORE TRUNCATE ON claim_staleness_history "
        "FOR EACH STATEMENT EXECUTE FUNCTION prevent_claim_staleness_history_mutation();"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE claim_staleness_history FROM PUBLIC;")

    # Legacy generated claims have no trustworthy prior material digest. Mark
    # those claims for an explicit reassessment rather than silently treating
    # the first post-migration generation as an unchanged baseline.
    import uuid

    bind = op.get_bind()
    generated_claims = bind.execute(
        sa.text(
            "SELECT id FROM investigation_claims "
            "WHERE intel_refs IS NOT NULL AND intel_refs <> '[]'::jsonb"
        )
    ).scalars().all()
    baseline_reason = (
        "Pre-0011 generated claim has no historical material digest; regenerate and review before acknowledgement."
    )
    for claim_id in generated_claims:
        bind.execute(
            sa.text(
                "UPDATE investigation_claims SET is_stale = TRUE, stale_at = now(), stale_reason = :reason "
                "WHERE id = :claim_id"
            ),
            {"claim_id": claim_id, "reason": baseline_reason},
        )
        bind.execute(
            sa.text(
                "INSERT INTO claim_staleness_history "
                "(id, claim_id, event_type, previous_digest, observed_digest, reason) "
                "VALUES (:id, :claim_id, 'STALE', NULL, :unknown_digest, :reason)"
            ),
            {
                "id": uuid.uuid4(),
                "claim_id": claim_id,
                "unknown_digest": "0" * 64,
                "reason": baseline_reason,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    protected = bind.execute(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM claim_staleness_history LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM investigation_claims "
            "WHERE material_digest IS NOT NULL OR is_stale OR stale_at IS NOT NULL "
            "OR stale_reason IS NOT NULL LIMIT 1)"
        )
    ).scalar_one()
    if protected:
        raise RuntimeError(
            "Refusing to downgrade 0011: claim staleness history or material digests exist. "
            "Retain revision 0011 and roll back application code to a non-destructive claim generator."
        )

    op.execute("DROP TRIGGER IF EXISTS trg_claim_staleness_history_no_row_mutation ON claim_staleness_history;")
    op.execute("DROP TRIGGER IF EXISTS trg_claim_staleness_history_no_truncate ON claim_staleness_history;")
    op.execute("DROP FUNCTION IF EXISTS prevent_claim_staleness_history_mutation();")
    op.drop_index("ix_claim_staleness_claim_created", table_name="claim_staleness_history")
    op.drop_table("claim_staleness_history")
    op.drop_column("investigation_claims", "stale_reason")
    op.drop_column("investigation_claims", "stale_at")
    op.drop_column("investigation_claims", "is_stale")
    op.drop_column("investigation_claims", "material_digest")
