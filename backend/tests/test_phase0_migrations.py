"""Static migration guards plus an opt-in disposable PostgreSQL upgrade test."""

import importlib.util
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest


VERSIONS = Path(__file__).parents[1] / "alembic" / "versions"


def _load_revision(filename: str):
    path = VERSIONS / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class _Bind:
    def __init__(self, protected):
        self.protected = protected
        self.statements = []

    def execute(self, statement):
        self.statements.append(str(statement))
        return _Result(self.protected)


def test_phase0_revision_chain_is_0008_to_0009_to_0010_to_0011_to_0012():
    revision_0008 = _load_revision("0008_phase9_reports.py")
    revision_0009 = _load_revision("0009_phase0_lifecycle_safety.py")
    revision_0010 = _load_revision("0010_phase0_lifecycle_hardening.py")
    revision_0011 = _load_revision("0011_claim_staleness.py")
    revision_0012 = _load_revision("0012_operation_idempotency.py")
    assert revision_0009.down_revision == revision_0008.revision
    assert revision_0010.down_revision == revision_0009.revision
    assert revision_0011.down_revision == revision_0010.revision
    assert revision_0012.down_revision == revision_0011.revision


def test_claim_generation_partial_index_matches_metadata_definition():
    from app.models.apci import InvestigationClaim

    index = next(
        item
        for item in InvestigationClaim.__table__.indexes
        if item.name == "uq_investigation_claims_case_generation_key"
    )
    assert index.unique is True
    assert [column.name for column in index.columns] == ["case_id", "generation_key"]
    assert str(index.dialect_options["postgresql"]["where"]) == "generation_key IS NOT NULL"
    migration_source = (VERSIONS / "0009_phase0_lifecycle_safety.py").read_text(encoding="utf-8")
    assert '"uq_investigation_claims_case_generation_key"' in migration_source
    assert 'sa.text("generation_key IS NOT NULL")' in migration_source


@pytest.mark.parametrize(
    "filename",
    [
        "0009_phase0_lifecycle_safety.py",
        "0010_phase0_lifecycle_hardening.py",
        "0011_claim_staleness.py",
        "0012_operation_idempotency.py",
    ],
)
def test_phase0_downgrade_guard_refuses_before_ddl_when_data_exists(monkeypatch, filename):
    migration = _load_revision(filename)
    bind = _Bind(protected=True)
    monkeypatch.setattr(migration.op, "get_bind", lambda: bind)

    def ddl_must_not_run(*args, **kwargs):
        raise AssertionError("destructive migration operation ran despite protected data")

    for operation in ("execute", "drop_table", "drop_column", "drop_index"):
        monkeypatch.setattr(migration.op, operation, ddl_must_not_run)

    with pytest.raises(RuntimeError, match="Refusing to downgrade"):
        migration.downgrade()
    assert len(bind.statements) == 1


@pytest.mark.skipif(
    not os.getenv("AEGIS_PHASE0_MIGRATION_TEST_URL"),
    reason="requires a disposable PostgreSQL database currently at revision 0008",
)
def test_postgres_upgrade_from_0008_to_0011_on_disposable_database(monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from app.core.config import settings
    from app.models.apci import InvestigationClaim
    from app.models.case import InvestigationCase
    from app.models.complaint import Complaint
    from app.models.user import User, UserRole

    database_url = os.environ["AEGIS_PHASE0_MIGRATION_TEST_URL"]
    monkeypatch.setattr(settings, "DATABASE_URL", database_url)
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert current == "0008_phase9_reports"
        suffix = uuid.uuid4().hex
        db = Session(bind=engine, expire_on_commit=False)
        try:
            actor = User(
                full_name="Phase 0 migration test",
                email=f"phase0-{suffix}@example.test",
                password_hash="not-used-by-test",
                role=UserRole.IO,
            )
            db.add(actor)
            db.flush()
            complaint = Complaint(
                reference_number=f"P0-{suffix[:20]}",
                complainant_id=actor.id,
                complainant_name="Migration Test",
                complainant_phone="0000000000",
                complainant_email=f"complainant-{suffix}@example.test",
                address="Synthetic test address",
                district="Test",
                state="Test",
                category="Other Cybercrime",
                incident_datetime=datetime.now(timezone.utc),
                incident_description="Disposable migration guard test",
            )
            db.add(complaint)
            db.flush()
            case = InvestigationCase(
                case_number=f"P0-{suffix[:20]}",
                origin_complaint_id=complaint.id,
                title="Phase 0 migration guard test",
                category="Other Cybercrime",
                district="Test",
                created_by_user_id=actor.id,
            )
            db.add(case)
            db.flush()
            claim_id = uuid.uuid4()
            db.execute(
                text(
                    "INSERT INTO investigation_claims "
                    "(id, case_id, title, proposed_statement, claim_statement, claim_category, claim_type, "
                    "robustness, robustness_explanation, semantic_ceiling_statement, semantic_ceiling_violated, "
                    "alternative_interpretations, intel_refs, computation_metadata, current_version, created_by_user_id) "
                    "VALUES (:id, :case_id, 'Migration guard claim', 'Synthetic test claim.', "
                    "'Synthetic test claim.', 'TEST', 'OBSERVATION', 'FRAGILE', 'Test only.', "
                    "'Synthetic test claim.', FALSE, '[]'::jsonb, "
                    "CAST(:intel_refs AS jsonb), '{}'::jsonb, 1, :actor_id)"
                ),
                {
                    "id": claim_id,
                    "case_id": case.id,
                    "intel_refs": '[{"type":"legacy","id":"00000000-0000-0000-0000-000000000001"}]',
                    "actor_id": actor.id,
                },
            )
            db.commit()
        finally:
            db.close()

        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        command.upgrade(config, "head")
        with engine.connect() as connection:
            current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            dialect = connection.dialect.name
        assert dialect == "postgresql"
        assert current == "0012_operation_idempotency"
        db = Session(bind=engine, expire_on_commit=False)
        try:
            legacy_claim = db.get(InvestigationClaim, claim_id)
            assert legacy_claim is not None
            assert legacy_claim.is_stale is True
            assert legacy_claim.stale_at is not None
            assert "no historical material digest" in legacy_claim.stale_reason
        finally:
            db.close()

        with pytest.raises(RuntimeError, match="Refusing to downgrade 0011"):
            command.downgrade(config, "0010_phase0_lifecycle_hardening")
        with engine.connect() as connection:
            current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert current == "0012_operation_idempotency"
        db = Session(bind=engine, expire_on_commit=False)
        try:
            assert db.get(InvestigationClaim, claim_id) is not None
        finally:
            db.close()
    finally:
        engine.dispose()
