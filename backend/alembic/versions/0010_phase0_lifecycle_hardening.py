"""Harden Phase 0 history, snapshots, and claim intelligence references.

Revision ID: 0010_phase0_lifecycle_hardening
Revises: 0009_phase0_lifecycle_safety
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0010_phase0_lifecycle_hardening"
down_revision: Union[str, None] = "0009_phase0_lifecycle_safety"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _install_append_only_triggers(table_name: str, prefix: str) -> None:
    function_name = f"{prefix}_append_only_guard"
    op.execute(
        f"""CREATE OR REPLACE FUNCTION {function_name}() RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION '{table_name} is append-only; % operations are prohibited', TG_OP;
        END; $$ LANGUAGE plpgsql;"""
    )
    op.execute(
        f"CREATE TRIGGER {prefix}_no_row_mutation BEFORE UPDATE OR DELETE ON {table_name} "
        f"FOR EACH ROW EXECUTE FUNCTION {function_name}();"
    )
    op.execute(
        f"CREATE TRIGGER {prefix}_no_truncate BEFORE TRUNCATE ON {table_name} "
        f"FOR EACH STATEMENT EXECUTE FUNCTION {function_name}();"
    )
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON TABLE {table_name} FROM PUBLIC;")


def upgrade() -> None:
    op.create_table(
        "intel_guidance_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("decision_number", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guidance_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_guidance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("migration_backfill", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_intel_guidance_history_case_id", "intel_guidance_status_history", ["case_id"])
    op.create_index(
        "ix_intel_guidance_history_fingerprint",
        "intel_guidance_status_history",
        ["guidance_fingerprint"],
    )
    op.create_index(
        "ix_intel_guidance_history_decision",
        "intel_guidance_status_history",
        ["case_id", "guidance_fingerprint", "decision_number"],
    )

    op.create_table(
        "claim_intelligence_reference_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("generation_batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reference_role", sa.String(length=40), nullable=False),
        sa.Column("reference_key", sa.String(length=64), nullable=False),
        sa.Column("reference_type", sa.String(length=80), nullable=False),
        sa.Column("reference_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "reference_role IN ('ORIGINAL_INTELLIGENCE', 'NEWLY_DISCOVERED_INTELLIGENCE')",
            name="ck_claim_intel_reference_role",
        ),
        sa.ForeignKeyConstraint(["claim_id"], ["investigation_claims.id"], ondelete="RESTRICT"),
    )
    op.create_index(
        "ix_claim_intel_reference_history_claim_observed",
        "claim_intelligence_reference_history",
        ["claim_id", "observed_at"],
    )
    op.create_index(
        "uq_claim_intel_original_reference",
        "claim_intelligence_reference_history",
        ["claim_id", "reference_key"],
        unique=True,
        postgresql_where=sa.text("reference_role = 'ORIGINAL_INTELLIGENCE'"),
    )
    op.create_index(
        "uq_claim_intel_discovered_reference_batch",
        "claim_intelligence_reference_history",
        ["claim_id", "generation_batch_id", "reference_key"],
        unique=True,
        postgresql_where=sa.text("reference_role = 'NEWLY_DISCOVERED_INTELLIGENCE'"),
    )

    _install_append_only_triggers("intel_relationship_review_history", "intel_relationship_review_history")
    _install_append_only_triggers("intel_guidance_status_history", "intel_guidance_status_history")
    _install_append_only_triggers("claim_intelligence_reference_history", "claim_intel_reference_history")

    op.execute(
        """CREATE OR REPLACE FUNCTION guard_terminal_intelligence_run_snapshot() RETURNS TRIGGER AS $$
        BEGIN
            IF TG_OP = 'TRUNCATE' THEN
                IF EXISTS (SELECT 1 FROM intel_analysis_runs) THEN
                    RAISE EXCEPTION 'intelligence run snapshots cannot be truncated';
                END IF;
                RETURN NULL;
            END IF;
            IF TG_OP = 'DELETE' THEN
                IF OLD.status IN ('COMPLETED', 'FAILED') THEN
                    RAISE EXCEPTION 'terminal intelligence runs cannot be deleted';
                END IF;
                RETURN OLD;
            END IF;
            IF OLD.result_snapshot IS NOT NULL
               AND OLD.result_snapshot->'before' IS DISTINCT FROM NEW.result_snapshot->'before' THEN
                RAISE EXCEPTION 'pre-run intelligence snapshots are immutable';
            END IF;
            IF OLD.status IN ('COMPLETED', 'FAILED')
               AND NEW.result_snapshot IS DISTINCT FROM OLD.result_snapshot THEN
                RAISE EXCEPTION 'terminal intelligence run snapshots are immutable';
            END IF;
            IF OLD.status IN ('COMPLETED', 'FAILED') AND NEW.status IS DISTINCT FROM OLD.status THEN
                RAISE EXCEPTION 'terminal intelligence runs are immutable';
            END IF;
            IF NEW.status = 'COMPLETED' AND (
                NEW.result_snapshot IS NULL
                OR jsonb_typeof(NEW.result_snapshot->'before') IS DISTINCT FROM 'object'
                OR jsonb_typeof(NEW.result_snapshot->'after') IS DISTINCT FROM 'object'
            ) THEN
                RAISE EXCEPTION 'completed intelligence runs require complete before and after snapshots';
            END IF;
            IF NEW.status = 'FAILED' AND (
                NEW.result_snapshot IS NULL
                OR jsonb_typeof(NEW.result_snapshot->'before') IS DISTINCT FROM 'object'
                OR NEW.result_snapshot->'after' IS DISTINCT FROM 'null'::jsonb
            ) THEN
                RAISE EXCEPTION 'failed intelligence runs must retain pre-run snapshot and no post-run snapshot';
            END IF;
            RETURN NEW;
        END; $$ LANGUAGE plpgsql;"""
    )
    op.execute(
        "CREATE TRIGGER trg_terminal_intelligence_run_snapshot "
        "BEFORE UPDATE OR DELETE ON intel_analysis_runs "
        "FOR EACH ROW EXECUTE FUNCTION guard_terminal_intelligence_run_snapshot();"
    )
    op.execute(
        "CREATE TRIGGER trg_intelligence_run_snapshot_no_truncate "
        "BEFORE TRUNCATE ON intel_analysis_runs "
        "FOR EACH STATEMENT EXECUTE FUNCTION guard_terminal_intelligence_run_snapshot();"
    )

    # Preserve the pre-existing original intel_refs exactly once in append-only history.
    bind = op.get_bind()
    existing_claims = bind.execute(
        sa.text(
            "SELECT id, intel_refs FROM investigation_claims "
            "WHERE intel_refs IS NOT NULL AND intel_refs <> '[]'::jsonb"
        )
    ).mappings()
    import hashlib
    import json
    import uuid

    for claim in existing_claims:
        refs = claim["intel_refs"] or []
        batch_id = uuid.uuid4()
        seen: set[str] = set()
        for payload in refs:
            canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            key = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if key in seen:
                continue
            seen.add(key)
            bind.execute(
                sa.text(
                    "INSERT INTO claim_intelligence_reference_history "
                    "(id, claim_id, generation_batch_id, reference_role, reference_key, reference_type, reference_payload) "
                    "VALUES (:id, :claim_id, :batch_id, 'ORIGINAL_INTELLIGENCE', :key, :reference_type, "
                    "CAST(:payload AS jsonb)) ON CONFLICT DO NOTHING"
                ),
                {
                    "id": uuid.uuid4(),
                    "claim_id": claim["id"],
                    "batch_id": batch_id,
                    "key": key,
                    "reference_type": str(payload.get("type", "legacy")) if isinstance(payload, dict) else "legacy",
                    "payload": canonical,
                },
            )


def downgrade() -> None:
    bind = op.get_bind()
    protected = bind.execute(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM intel_guidance_status_history LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM claim_intelligence_reference_history LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM intel_relationship_review_history LIMIT 1) "
            "OR EXISTS (SELECT 1 FROM intel_analysis_runs WHERE result_snapshot IS NOT NULL LIMIT 1)"
        )
    ).scalar_one()
    if protected:
        raise RuntimeError(
            "Refusing to downgrade 0010: Phase 0 history or run snapshots exist. "
            "Retain revision 0010 and roll back application code instead."
        )

    op.execute("DROP TRIGGER IF EXISTS trg_terminal_intelligence_run_snapshot ON intel_analysis_runs;")
    op.execute("DROP TRIGGER IF EXISTS trg_intelligence_run_snapshot_no_truncate ON intel_analysis_runs;")
    op.execute("DROP FUNCTION IF EXISTS guard_terminal_intelligence_run_snapshot();")
    for table_name, prefix in (
        ("intel_relationship_review_history", "intel_relationship_review_history"),
        ("intel_guidance_status_history", "intel_guidance_status_history"),
        ("claim_intelligence_reference_history", "claim_intel_reference_history"),
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {prefix}_no_row_mutation ON {table_name};")
        op.execute(f"DROP TRIGGER IF EXISTS {prefix}_no_truncate ON {table_name};")
        op.execute(f"DROP FUNCTION IF EXISTS {prefix}_append_only_guard();")

    op.drop_index("uq_claim_intel_discovered_reference_batch", table_name="claim_intelligence_reference_history")
    op.drop_index("uq_claim_intel_original_reference", table_name="claim_intelligence_reference_history")
    op.drop_index("ix_claim_intel_reference_history_claim_observed", table_name="claim_intelligence_reference_history")
    op.drop_table("claim_intelligence_reference_history")
    op.drop_index("ix_intel_guidance_history_decision", table_name="intel_guidance_status_history")
    op.drop_index("ix_intel_guidance_history_fingerprint", table_name="intel_guidance_status_history")
    op.drop_index("ix_intel_guidance_history_case_id", table_name="intel_guidance_status_history")
    op.drop_table("intel_guidance_status_history")
