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


# ── URL handling ──────────────────────────────────────────────────────────────
def normalize_database_url(url: str) -> str:
    """Return a SQLAlchemy URL, using Psycopg 3 for PostgreSQL.

    Neon, Render and others issue ``postgres://`` or ``postgresql://`` URLs.
    SQLAlchemy 2 rejects ``postgres://`` and would pick psycopg2 for a bare
    ``postgresql://``, so both are rewritten to ``postgresql+psycopg://``.
    SQLite and URLs that already name a driver are returned unchanged.
    """
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite")


def build_engine(url: str):
    """Create an engine with dialect-appropriate settings."""
    url = normalize_database_url(url)

    if is_sqlite_url(url):
        new_engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            echo=False,      # Set True during development to log SQL statements
        )

        @event.listens_for(new_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, connection_record) -> None:
            """Enable foreign keys and WAL mode for every new SQLite connection."""
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.close()

        return new_engine

    # PostgreSQL (e.g. Neon): managed servers drop idle connections, so check
    # connections before use and recycle them. One process runs one simulation
    # thread plus request handlers, so a small pool is enough.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
        echo=False,
    )


# ── Engine ────────────────────────────────────────────────────────────────────
engine = build_engine(DATABASE_URL)
IS_SQLITE = is_sqlite_url(normalize_database_url(DATABASE_URL))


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
    SQLite: create all tables registered on the Base metadata (safe to repeat).

    PostgreSQL: the schema is managed only by Alembic
    (``alembic upgrade head``), never by create_all, so this does nothing.
    """
    import backend.models  # noqa: F401

    if IS_SQLITE:
        Base.metadata.create_all(bind=engine)