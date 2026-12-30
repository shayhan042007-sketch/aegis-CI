from collections.abc import Generator
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and ensure cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def repeatable_read_only_session() -> Generator[Session, None, None]:
    """Yield an isolated, read-only REPEATABLE READ session for multi-query views."""
    connection = engine.connect().execution_options(isolation_level="REPEATABLE READ")
    transaction = connection.begin()
    db = Session(bind=connection, expire_on_commit=False, join_transaction_mode="rollback_only")
    try:
        # Must be the first SQL statement in this fresh transaction.
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        yield db
    finally:
        try:
            db.close()
        finally:
            try:
                if transaction.is_active:
                    transaction.rollback()
            finally:
                connection.close()
