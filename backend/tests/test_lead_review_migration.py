import importlib.util
from pathlib import Path

import pytest


MIGRATION_PATH = Path(__file__).parents[1] / "alembic" / "versions" / "0013_lead_review_history.py"


def _migration():
    spec = importlib.util.spec_from_file_location(MIGRATION_PATH.stem, MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Result:
    def scalar_one(self):
        return True


class _Bind:
    def execute(self, statement):
        return _Result()


def test_migration_follows_0012_and_declares_append_only_constraints():
    migration = _migration()
    assert migration.revision == "0013_lead_review_history"
    assert migration.down_revision == "0012_operation_idempotency"
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "intel_lead_review_history is append-only" in source
    assert "REVOKE UPDATE, DELETE, TRUNCATE" in source
    for disposition in ("investigating", "useful", "not_actionable", "deferred"):
        assert disposition in source
    assert "model_artifact_sha256" in source
    assert "explanation_snapshot" in source


def test_upgrade_creates_history_table_indexes_and_append_only_guards(monkeypatch):
    migration = _migration()
    created_tables = []
    indexes = []
    statements = []
    monkeypatch.setattr(migration.op, "create_table", lambda name, *args, **kwargs: created_tables.append(name))
    monkeypatch.setattr(
        migration.op,
        "create_index",
        lambda name, table, columns, **kwargs: indexes.append((name, table, columns, kwargs)),
    )
    monkeypatch.setattr(migration.op, "execute", lambda statement: statements.append(str(statement)))
    migration.upgrade()
    assert created_tables == ["intel_lead_review_history"]
    assert {item[0] for item in indexes} == {
        "ix_intel_lead_review_case_decision",
        "ix_intel_lead_review_fingerprint_decision",
        "uq_intel_lead_review_request_key",
    }
    assert any("BEFORE UPDATE OR DELETE" in statement for statement in statements)
    assert any("BEFORE TRUNCATE" in statement for statement in statements)


def test_downgrade_refuses_to_delete_disposition_history(monkeypatch):
    migration = _migration()
    monkeypatch.setattr(migration.op, "get_bind", lambda: _Bind())

    def ddl_must_not_run(*args, **kwargs):
        raise AssertionError("downgrade DDL ran despite protected disposition history")

    monkeypatch.setattr(migration.op, "execute", ddl_must_not_run)
    monkeypatch.setattr(migration.op, "drop_index", ddl_must_not_run)
    monkeypatch.setattr(migration.op, "drop_table", ddl_must_not_run)
    with pytest.raises(RuntimeError, match="Refusing to downgrade 0013"):
        migration.downgrade()


def test_downgrade_of_empty_history_drops_table(monkeypatch):
    migration = _migration()
    bind = _Bind()
    monkeypatch.setattr(migration.op, "get_bind", lambda: bind)
    # The fake bind's protected result is changed to false for the empty case.
    bind.execute = lambda statement: type("Empty", (), {"scalar_one": lambda self: False})()
    dropped = []
    monkeypatch.setattr(migration.op, "execute", lambda statement: None)
    monkeypatch.setattr(migration.op, "drop_index", lambda name, **kwargs: dropped.append(name))
    monkeypatch.setattr(migration.op, "drop_table", lambda name: dropped.append(name))
    migration.downgrade()
    assert dropped[-1] == "intel_lead_review_history"
