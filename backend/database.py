"""
backend/database.py
───────────────────
SQLAlchemy engine, session factory and dependency injection helper.

Key design decisions:
- SQLite requires PRAGMA foreign_keys = ON per connection — applied via event listener.
- WAL mode is enabled to reduce lock contention between the simulation thread and
  web request handlers running concurrently.
- check_same_thread=False is required because the simulation thread shares the engine
  with the FastAPI async workers.
- get_db() yields a session and always closes it, suitable for use as a FastAPI
  dependency via Depends(get_db).
"""

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase, Session
from typing import Generator

from backend.config import DATABASE_URL


# ── Engine ────────────────────────────────────────────────────────────────────
connect_args: dict = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False,          # Set True during development to log SQL statements
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, connection_record) -> None:
    """Enable foreign key enforcement and WAL mode for every new SQLite connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.close()


# ── Session factory ───────────────────────────────────────────────────────────
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# ── Declarative base ──────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    """All ORM models inherit from this base."""
    pass


# ── FastAPI dependency ────────────────────────────────────────────────────────
def get_db() -> Generator[Session, None, None]:
    """
    Yield a database session for use in FastAPI route dependencies.
    The session is always closed in the finally block, even on exception.

    Usage in a route:
        @router.get("/example")
        def example(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """
    Create all tables that are registered on the Base metadata.
    Safe to call multiple times — SQLAlchemy uses CREATE TABLE IF NOT EXISTS.
    Import all models before calling this so their tables are registered.
    """
    # Import models here to ensure they are registered on Base.metadata
    # before create_all is called.  New models must be added here as they
    # are created in later milestones.
    from backend.models import seed_meta  # noqa: F401

    Base.metadata.create_all(bind=engine)
