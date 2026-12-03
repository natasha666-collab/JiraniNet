"""Database URL normalisation and dialect-specific engine settings."""

from backend.database import build_engine, is_sqlite_url, normalize_database_url


def test_postgres_scheme_is_rewritten_to_psycopg():
    assert normalize_database_url("postgres://u:p@h:5432/db?sslmode=require") == \
        "postgresql+psycopg://u:p@h:5432/db?sslmode=require"
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_explicit_driver_and_sqlite_are_unchanged():
    assert normalize_database_url("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("sqlite:///./jiraninet.db") == "sqlite:///./jiraninet.db"
    assert is_sqlite_url("sqlite:///:memory:")
    assert not is_sqlite_url("postgresql+psycopg://u:p@h/db")


def test_sqlite_engine_applies_foreign_keys_pragma():
    engine = build_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()


def test_postgres_engine_uses_pool_settings_without_connecting():
    engine = build_engine("postgres://u:p@localhost:5432/db")
    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "psycopg"
    assert engine.pool._pre_ping is True
    assert engine.pool._recycle == 300
    assert engine.pool.size() == 5
    engine.dispose()
