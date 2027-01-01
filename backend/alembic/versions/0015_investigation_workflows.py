"""Persist investigator workflow enhancements.

Revision ID: 0015_investigation_workflows
Revises: 0014_scam_typology_review
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0015_investigation_workflows"
down_revision: Union[str, None] = "0014_scam_typology_review"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    u = postgresql.UUID(as_uuid=True)
    op.add_column("evidence_records", sa.Column("review_status", sa.String(24), nullable=False, server_default="PENDING_REVIEW"))
    op.add_column("evidence_records", sa.Column("reviewed_by_user_id", u, nullable=True))
    op.add_column("evidence_records", sa.Column("review_note", sa.Text(), nullable=True))
    op.add_column("evidence_records", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_evidence_records_reviewed_by_user", "evidence_records", "users", ["reviewed_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_check_constraint("ck_evidence_records_review_status", "evidence_records", "review_status IN ('PENDING_REVIEW','REVIEWED','REQUIRES_FOLLOW_UP')")
    op.create_index("ix_evidence_records_review_status", "evidence_records", ["review_status"])
    op.create_table("user_notifications",
        sa.Column("id", u, primary_key=True), sa.Column("user_id", u, nullable=False), sa.Column("case_id", u),
        sa.Column("event_key", sa.String(180), nullable=False, unique=True), sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("title", sa.String(200), nullable=False), sa.Column("body", sa.Text(), nullable=False),
        sa.Column("resource_path", sa.String(500)), sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"))
    op.create_index("ix_user_notifications_user_id", "user_notifications", ["user_id"])
    op.create_index("ix_user_notifications_case_id", "user_notifications", ["case_id"])
    op.create_index("ix_user_notifications_is_read", "user_notifications", ["is_read"])
    op.create_index("ix_user_notifications_created_at", "user_notifications", ["created_at"])
    op.create_table("investigation_tasks",
        sa.Column("id", u, primary_key=True), sa.Column("case_id", u, nullable=False), sa.Column("assigned_to_user_id", u, nullable=False),
        sa.Column("created_by_user_id", u, nullable=False), sa.Column("title", sa.String(200), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False), sa.Column("status", sa.String(20), nullable=False), sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="RESTRICT"), sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("priority IN ('LOW','MEDIUM','HIGH','CRITICAL')", name="ck_investigation_task_priority"), sa.CheckConstraint("status IN ('PENDING','IN_PROGRESS','COMPLETED','CANCELLED')", name="ck_investigation_task_status"))
    for col in ("case_id", "assigned_to_user_id", "status", "due_at"):
        op.create_index(f"ix_investigation_tasks_{col}", "investigation_tasks", [col])
    op.create_table("investigation_task_comments",
        sa.Column("id", u, primary_key=True), sa.Column("task_id", u, nullable=False),
        sa.Column("author_user_id", u, nullable=False), sa.Column("comment_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["task_id"], ["investigation_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], ondelete="RESTRICT"))
    op.create_index("ix_investigation_task_comments_task_id", "investigation_task_comments", ["task_id"])
    op.create_table("evidence_checklist_items",
        sa.Column("id", u, primary_key=True), sa.Column("case_id", u, nullable=False), sa.Column("category", sa.String(100), nullable=False), sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.Text()), sa.Column("evidence_id", u), sa.Column("updated_by_user_id", u, nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["evidence_id"], ["evidence_records.id"], ondelete="SET NULL"), sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("case_id", "category", name="uq_evidence_checklist_case_category"), sa.CheckConstraint("status IN ('PENDING','COLLECTED','NOT_APPLICABLE')", name="ck_evidence_checklist_status"))
    op.create_index("ix_evidence_checklist_items_case_id", "evidence_checklist_items", ["case_id"])
    op.create_table("graph_bookmarks",
        sa.Column("id", u, primary_key=True), sa.Column("case_id", u, nullable=False), sa.Column("user_id", u, nullable=False), sa.Column("item_kind", sa.String(20), nullable=False),
        sa.Column("item_id", u, nullable=False), sa.Column("note", sa.Text()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("case_id", "user_id", "item_kind", "item_id", name="uq_graph_bookmark_owner_item"), sa.CheckConstraint("item_kind IN ('ENTITY','RELATIONSHIP')", name="ck_graph_bookmark_kind"))
    op.create_index("ix_graph_bookmarks_case_id", "graph_bookmarks", ["case_id"])
    op.create_index("ix_graph_bookmarks_user_id", "graph_bookmarks", ["user_id"])
    op.create_table("case_handovers",
        sa.Column("id", u, primary_key=True), sa.Column("case_id", u, nullable=False), sa.Column("sender_user_id", u, nullable=False), sa.Column("receiver_user_id", u, nullable=False),
        sa.Column("summary", sa.Text(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")), sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"), sa.ForeignKeyConstraint(["sender_user_id"], ["users.id"], ondelete="RESTRICT"), sa.ForeignKeyConstraint(["receiver_user_id"], ["users.id"], ondelete="RESTRICT"))
    op.create_index("ix_case_handovers_case_id", "case_handovers", ["case_id"])
    op.create_index("ix_case_handovers_receiver_user_id", "case_handovers", ["receiver_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    protected_tables = (
        "user_notifications", "investigation_tasks", "investigation_task_comments",
        "evidence_checklist_items", "graph_bookmarks", "case_handovers",
    )
    populated = [
        name for name in protected_tables
        if bind.execute(sa.text(f'SELECT EXISTS (SELECT 1 FROM "{name}" LIMIT 1)')).scalar_one()
    ]
    reviewed_evidence = bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM evidence_records WHERE review_status <> 'PENDING_REVIEW' OR reviewed_at IS NOT NULL)"
    )).scalar_one()
    if populated or reviewed_evidence:
        details = ", ".join(populated + (["reviewed evidence"] if reviewed_evidence else []))
        raise RuntimeError(f"Refusing to downgrade 0015: preserve populated workflow data ({details}).")
    op.drop_index("ix_case_handovers_receiver_user_id", table_name="case_handovers")
    op.drop_index("ix_case_handovers_case_id", table_name="case_handovers")
    op.drop_table("case_handovers")
    op.drop_index("ix_graph_bookmarks_user_id", table_name="graph_bookmarks")
    op.drop_index("ix_graph_bookmarks_case_id", table_name="graph_bookmarks")
    op.drop_table("graph_bookmarks")
    op.drop_index("ix_evidence_checklist_items_case_id", table_name="evidence_checklist_items")
    op.drop_table("evidence_checklist_items")
    op.drop_index("ix_investigation_task_comments_task_id", table_name="investigation_task_comments")
    op.drop_table("investigation_task_comments")
    for col in ("due_at", "status", "assigned_to_user_id", "case_id"):
        op.drop_index(f"ix_investigation_tasks_{col}", table_name="investigation_tasks")
    op.drop_table("investigation_tasks")
    for col in ("created_at", "is_read", "case_id", "user_id"):
        op.drop_index(f"ix_user_notifications_{col}", table_name="user_notifications")
    op.drop_table("user_notifications")
    op.drop_index("ix_evidence_records_review_status", table_name="evidence_records")
    op.drop_constraint("ck_evidence_records_review_status", "evidence_records", type_="check")
    op.drop_constraint("fk_evidence_records_reviewed_by_user", "evidence_records", type_="foreignkey")
    op.drop_column("evidence_records", "reviewed_at")
    op.drop_column("evidence_records", "review_note")
    op.drop_column("evidence_records", "reviewed_by_user_id")
    op.drop_column("evidence_records", "review_status")
