"""Alembic environment for JiraniNet.

Only PostgreSQL is managed by Alembic. The URL comes from the environment
(ALEMBIC_DATABASE_URL, else DATABASE_URL, also loaded from .env) and is never
stored in alembic.ini. Running against SQLite is refused unless
ALEMBIC_ALLOW_SQLITE=1, because local SQLite databases are created by
backend.database.init_db() and already contain the tables.
"""

import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool

load_dotenv()

from backend.database import normalize_database_url  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Migrations are written explicitly; autogenerate is not used.
target_metadata = None


def _database_url() -> str:
    url = os.getenv("ALEMBIC_DATABASE_URL") or os.getenv("DATABASE_URL") or ""
    if not url:
        raise RuntimeError("Set DATABASE_URL (or ALEMBIC_DATABASE_URL) to the PostgreSQL URL.")

    url = normalize_database_url(url)

    if url.startswith("sqlite") and os.getenv("ALEMBIC_ALLOW_SQLITE") != "1":
        raise RuntimeError(
            "Alembic manages the PostgreSQL schema only. SQLite databases are "
            "created by backend.database.init_db(). Set ALEMBIC_ALLOW_SQLITE=1 "
            "to override for a throwaway SQLite file."
        )

    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(_database_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
