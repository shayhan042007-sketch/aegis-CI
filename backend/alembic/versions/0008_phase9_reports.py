"""phase9 investigation report generation and versioning

Revision ID: 0008_phase9_reports
Revises: 0007_phase8_assistant
Create Date: 2026-12-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008_phase9_reports"
down_revision: Union[str, None] = "0007_phase8_assistant"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "report_type",
            sa.Enum(
                "INVESTIGATION_SUMMARY",
                "DIGITAL_EVIDENCE_ANALYSIS",
                "APCI_INTELLIGENCE",
                name="report_type_enum",
            ),
            nullable=False,
        ),
        sa.Column("report_reference", sa.String(length=60), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("generated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("generated_by_name", sa.String(length=150), nullable=False),
        sa.Column("report_status", sa.String(length=32), nullable=False, server_default="GENERATED"),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_rel_path", sa.String(length=500), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("report_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["generated_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("case_id", "report_type", "version_number", name="uq_report_case_type_ver"),
    )
    op.create_index("ix_investigation_reports_case_id", "investigation_reports", ["case_id"])
    op.create_index("ix_investigation_reports_report_type", "investigation_reports", ["report_type"])
    op.create_index("ix_investigation_reports_report_reference", "investigation_reports", ["report_reference"], unique=True)
    op.create_index("ix_investigation_reports_file_sha256", "investigation_reports", ["file_sha256"])
    op.create_index("ix_investigation_reports_generated_at", "investigation_reports", ["generated_at"])


def downgrade() -> None:
    op.drop_table("investigation_reports")
    op.execute("DROP TYPE IF EXISTS report_type_enum;")
