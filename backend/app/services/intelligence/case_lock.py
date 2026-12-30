"""Case-scoped PostgreSQL advisory locks pinned to protected work sessions."""

import hashlib
import uuid
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, select, func, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import settings


# NullPool makes each protected lifecycle operation own one physical PostgreSQL
# connection. The yielded Session is bound to that exact Connection, so Session
# commits may end transactions but cannot check the lock-owning connection back
# into the application pool or silently obtain a replacement connection.
_lock_engine = create_engine(
    settings.DATABASE_URL,
    poolclass=NullPool,
    pool_pre_ping=True,
    future=True,
)


@event.listens_for(_lock_engine, "before_cursor_execute")
def _assert_lock_connection_identity(connection, cursor, statement, parameters, context, executemany):
    """Fail before protected SQL if SQLAlchemy reconnected or a proxy changed PG backends."""
    expected_driver = connection.info.get("aegis_lock_driver_connection")
    if expected_driver is None:
        return
    if connection.connection.driver_connection is not expected_driver:
        raise RuntimeError("Advisory-lock DBAPI connection changed; refusing protected SQL.")
    # This must be the first SQL command in a new analysis transaction. A PID
    # probe here would start that transaction before SET TRANSACTION runs.
    # The backend is still checked before the next protected statement.
    normalized_statement = statement.lstrip().upper()
    if normalized_statement.startswith("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"):
        return
    cursor.execute("SELECT pg_backend_pid()")
    row = cursor.fetchone()
    if row is None or row[0] != connection.info.get("aegis_lock_backend_pid"):
        raise RuntimeError("PostgreSQL backend changed while advisory lock was held.")


def _lock_key(case_id: uuid.UUID) -> int:
    digest = hashlib.sha256(b"aegis-case-lock-v1:" + case_id.bytes).digest()[:8]
    return int.from_bytes(digest, byteorder="big", signed=True)


@contextmanager
def case_lifecycle_lock(db: Session, case_id: uuid.UUID) -> Iterator[Session]:
    """Yield a Session whose protected work shares the advisory-lock connection.

    PostgreSQL session-level advisory locks survive COMMIT and ROLLBACK for the
    same backend session. All protected queries must use the yielded Session;
    using the caller's original Session would bypass this serialization.
    """
    if db.new or db.dirty or db.deleted:
        raise RuntimeError("Acquire the case lifecycle lock before making database changes.")
    # Finish any caller-side authorization/read transaction before acquiring
    # the dedicated connection. This avoids holding an unrelated pool slot.
    db.commit()
    connection = _lock_engine.connect()
    key = _lock_key(case_id)
    lock_acquired = False
    protected = Session(bind=connection, expire_on_commit=False, join_transaction_mode="control_fully")
    try:
        connection.execute(select(func.pg_advisory_lock(key)))
        backend_pid = connection.execute(select(func.pg_backend_pid())).scalar_one()
        connection.info["aegis_lock_driver_connection"] = connection.connection.driver_connection
        connection.info["aegis_lock_backend_pid"] = backend_pid
        connection.commit()
        lock_acquired = True
        yield protected
    except BaseException:
        try:
            protected.rollback()
        except Exception:
            connection.invalidate()
        raise
    finally:
        # End any read transaction opened after the last application commit,
        # while keeping the externally owned Connection open for unlock.
        try:
            protected.rollback()
        except Exception:
            connection.invalidate()
        release_error: Exception | None = None
        if lock_acquired:
            try:
                if connection.invalidated or connection.closed:
                    raise RuntimeError("Advisory lock ownership is uncertain after connection loss.")
                released = connection.execute(select(func.pg_advisory_unlock(key))).scalar_one()
                connection.commit()
                if not released:
                    raise RuntimeError("Case lifecycle advisory lock was not held at release.")
            except Exception as exc:
                # Never return an uncertain lock connection to any pool. With
                # NullPool it is discarded; the operation fails closed.
                connection.invalidate()
                release_error = RuntimeError(
                    "Could not confirm release of case lifecycle advisory lock."
                )
                release_error.__cause__ = exc
        try:
            protected.close()
        finally:
            connection.close()
        if release_error is not None:
            raise release_error
