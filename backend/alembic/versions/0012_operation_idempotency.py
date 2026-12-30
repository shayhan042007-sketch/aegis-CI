"""Persist request idempotency keys for lifecycle operations.

Revision ID: 0012_operation_idempotency
Revises: 0011_claim_staleness
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0012_operation_idempotency"
down_revision: Union[str, None] = "0011_claim_staleness"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "intel_analysis_runs",
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "uq_intel_analysis_run_idempotency",
        "intel_analysis_runs",
        ["case_id", "module_name", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    for table_name, prefix in (
        ("intel_relationship_review_history", "intel_relationship_review_request_key"),
        ("intel_guidance_status_history", "intel_guidance_request_key"),
    ):
        op.add_column(table_name, sa.Column("request_key", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column(table_name, sa.Column("request_hash", sa.String(64), nullable=True))
        op.create_index(
            f"uq_{prefix}",
            table_name,
            ["case_id", "request_key"],
            unique=True,
            postgresql_where=sa.text("request_key IS NOT NULL"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    protected = bind.execute(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM intel_analysis_runs WHERE idempotency_key IS NOT NULL LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM intel_relationship_review_history WHERE request_key IS NOT NULL LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM intel_guidance_status_history WHERE request_key IS NOT NULL LIMIT 1)"
        )
    ).scalar_one()
    if protected:
        raise RuntimeError(
            "Refusing to downgrade 0012: idempotency records exist. Retain revision 0012 and roll back application code."
        )

    op.drop_index("uq_intel_guidance_request_key", table_name="intel_guidance_status_history")
    op.drop_column("intel_guidance_status_history", "request_hash")
    op.drop_column("intel_guidance_status_history", "request_key")
    op.drop_index("uq_intel_relationship_review_request_key", table_name="intel_relationship_review_history")
    op.drop_column("intel_relationship_review_history", "request_hash")
    op.drop_column("intel_relationship_review_history", "request_key")
    op.drop_index("uq_intel_analysis_run_idempotency", table_name="intel_analysis_runs")
    op.drop_column("intel_analysis_runs", "idempotency_key")
