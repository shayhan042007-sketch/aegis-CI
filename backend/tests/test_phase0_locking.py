"""PostgreSQL lock checks plus failure-path unit checks; run only in isolated test DB."""

import threading
import time
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select, func

import app.services.intelligence.case_lock as case_lock
from app.db.session import SessionLocal


def test_advisory_lock_connection_survives_commit_and_serializes_contenders():
    case_id = uuid.uuid4()
    order: list[str] = []
    failures: list[BaseException] = []
    first_inside = threading.Event()

    def worker(label: str, wait_for_first: bool) -> None:
        try:
            if wait_for_first:
                assert first_inside.wait(timeout=5)
            original = SessionLocal()
            try:
                with case_lock.case_lifecycle_lock(original, case_id) as protected:
                    pid_before = protected.execute(select(func.pg_backend_pid())).scalar_one()
                    order.append(f"{label}-start")
                    if label == "first":
                        first_inside.set()
                        time.sleep(0.15)
                    protected.commit()
                    pid_after = protected.execute(select(func.pg_backend_pid())).scalar_one()
                    assert pid_after == pid_before
                    order.append(f"{label}-end")
            finally:
                original.close()
        except BaseException as exc:
            failures.append(exc)

    one = threading.Thread(target=worker, args=("first", False))
    two = threading.Thread(target=worker, args=("second", True))
    one.start()
    two.start()
    one.join(timeout=10)
    two.join(timeout=10)
    assert not one.is_alive() and not two.is_alive()
    assert not failures
    assert order == ["first-start", "first-end", "second-start", "second-end"]


def test_postgresql_connection_invalidation_blocks_reconnected_protected_sql():
    case_id = uuid.uuid4()
    original = SessionLocal()
    try:
        with pytest.raises(RuntimeError, match="Could not confirm release"):
            with case_lock.case_lifecycle_lock(original, case_id) as protected:
                protected_connection = protected.connection()
                protected_connection.invalidate()
                with pytest.raises(RuntimeError, match="DBAPI connection changed"):
                    protected.execute(select(func.pg_backend_pid()))
    finally:
        original.close()


def test_lock_guard_leaves_repeatable_read_as_first_analysis_statement():
    driver = object()
    connection = SimpleNamespace(
        info={"aegis_lock_driver_connection": driver, "aegis_lock_backend_pid": 731},
        connection=SimpleNamespace(driver_connection=driver),
    )

    class _Cursor:
        def __init__(self):
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)

        def fetchone(self):
            return (731,)

    cursor = _Cursor()
    case_lock._assert_lock_connection_identity(
        connection, cursor,
        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ", None, None, False,
    )
    assert cursor.statements == []

    case_lock._assert_lock_connection_identity(connection, cursor, "SELECT 1", None, None, False)
    assert cursor.statements == ["SELECT pg_backend_pid()"]


class _FakeConnection:
    def __init__(self, *, fail_unlock: bool = False):
        self.info = {}
        self.connection = SimpleNamespace(driver_connection=object())
        self.invalidated = False
        self.closed = False
        self.fail_unlock = fail_unlock

    def execute(self, statement):
        sql = str(statement)
        if "pg_advisory_unlock" in sql and self.fail_unlock:
            raise OSError("simulated connection loss during unlock")
        value = 731 if "pg_backend_pid" in sql else True
        return SimpleNamespace(scalar_one=lambda: value)

    def commit(self):
        if self.invalidated:
            raise OSError("connection is invalid")

    def invalidate(self):
        self.invalidated = True

    def close(self):
        self.closed = True


class _FakeEngine:
    def __init__(self, connection):
        self.connection = connection

    def connect(self):
        return self.connection


class _FakeSession:
    def __init__(self, bind, **kwargs):
        self.bind = bind

    def execute(self, statement):
        if self.bind.invalidated:
            raise RuntimeError("connection lost; protected statement refused")

    def rollback(self):
        if self.bind.invalidated:
            raise OSError("connection lost")

    def close(self):
        pass


class _CallerSession:
    new = dirty = deleted = ()

    def commit(self):
        pass


def test_connection_loss_refuses_protected_work_and_invalidates(monkeypatch):
    connection = _FakeConnection()
    monkeypatch.setattr(case_lock, "_lock_engine", _FakeEngine(connection))
    monkeypatch.setattr(case_lock, "Session", _FakeSession)
    with pytest.raises(RuntimeError, match="Could not confirm release"):
        with case_lock.case_lifecycle_lock(_CallerSession(), uuid.uuid4()) as protected:
            connection.invalidate()
            with pytest.raises(RuntimeError, match="protected statement refused"):
                protected.execute("UPDATE protected_data")
    assert connection.closed


def test_unlock_failure_invalidates_connection_and_fails_closed(monkeypatch):
    connection = _FakeConnection(fail_unlock=True)
    monkeypatch.setattr(case_lock, "_lock_engine", _FakeEngine(connection))
    monkeypatch.setattr(case_lock, "Session", _FakeSession)
    with pytest.raises(RuntimeError, match="Could not confirm release"):
        with case_lock.case_lifecycle_lock(_CallerSession(), uuid.uuid4()):
            pass
    assert connection.invalidated
    assert connection.closed
