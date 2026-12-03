"""Target safeguards of scripts/migrate_sqlite_to_postgres.py.

No PostgreSQL connection is made: every database touchpoint is stubbed.
"""
import hashlib
import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "migrate_sqlite_to_postgres.py"

DIRECT = "postgresql://user:not-a-real-password@ep-sample-endpoint-123456.eu-central-1.aws.neon.tech/proddb?sslmode=require"
POOLED = "postgresql://user:not-a-real-password@ep-sample-endpoint-123456-pooler.eu-central-1.aws.neon.tech/proddb?sslmode=require"


@pytest.fixture(scope="module")
def mig():
    spec = importlib.util.spec_from_file_location("migrate_sqlite_to_postgres", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("TARGET_DATABASE_URL", raising=False)


@pytest.fixture
def source_db(tmp_path, mig):
    """Minimal SQLite source with every table the script reads."""
    path = tmp_path / "source.db"
    conn = sqlite3.connect(path)
    for table, columns, _ in mig.TABLES:
        conn.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
    conn.execute("INSERT INTO seed_meta (id, seed_version) VALUES (1, '1.2')")
    conn.commit()
    conn.close()
    return path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_main(mig, monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["migrate", *argv])
    mig.main()


# --- missing target URL ------------------------------------------------------

def test_missing_target_url_is_rejected(mig):
    with pytest.raises(SystemExit, match="TARGET_DATABASE_URL is not set"):
        mig.target_url()


def test_database_url_is_not_used_as_fallback(mig, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DIRECT)
    with pytest.raises(SystemExit, match="DATABASE_URL is not used"):
        mig.target_url()


def test_blank_target_url_is_rejected(mig, monkeypatch):
    monkeypatch.setenv("TARGET_DATABASE_URL", "   ")
    with pytest.raises(SystemExit, match="not set"):
        mig.target_url()


def test_dry_run_without_target_stops_before_backup(mig, monkeypatch, source_db):
    def no_backup(_):
        raise AssertionError("backup must not run without a valid target")

    monkeypatch.setattr(mig, "backup_sqlite", no_backup)
    with pytest.raises(SystemExit, match="TARGET_DATABASE_URL is not set"):
        run_main(mig, monkeypatch, "--source", str(source_db))


def test_non_postgres_target_is_rejected(mig, monkeypatch):
    monkeypatch.setenv("TARGET_DATABASE_URL", "sqlite:///./other.db")
    with pytest.raises(SystemExit, match="must be a PostgreSQL URL"):
        mig.target_url()


# --- pooled endpoint rejection -----------------------------------------------

@pytest.mark.parametrize("url", [
    POOLED,
    "postgres://user:pw@ep-x-pooler.us-east-2.aws.neon.tech/db",
    "postgresql://user:pw@db.example.com:6432/db",
    "postgresql://user:pw@db.example.com/db?pgbouncer=true",
])
def test_pooled_target_is_rejected(mig, monkeypatch, url):
    monkeypatch.setenv("TARGET_DATABASE_URL", url)
    with pytest.raises(SystemExit, match="pooled endpoint") as exc:
        mig.target_url()
    assert "s3cretpw" not in str(exc.value) and "pw@" not in str(exc.value)


def test_direct_target_is_accepted_and_masked(mig, monkeypatch):
    monkeypatch.setenv("TARGET_DATABASE_URL", DIRECT)
    url, masked_host, database = mig.target_url()
    assert url.startswith("postgresql+psycopg://")
    assert database == "proddb"
    assert masked_host == "ep-sam***.eu-central-1.aws.neon.tech"
    assert "s3cretpw" not in masked_host and "123456" not in masked_host


def test_error_messages_never_contain_the_url(mig, monkeypatch):
    monkeypatch.setenv("TARGET_DATABASE_URL", "postgresql://user:not-a-real-password@/nohost")
    with pytest.raises(SystemExit) as exc:
        mig.target_url()
    assert "s3cretpw" not in str(exc.value)


# --- confirmation ------------------------------------------------------------

def test_confirmation_wrong_answer_cancels(mig):
    with pytest.raises(SystemExit, match="Confirmation not given"):
        mig.confirm_execute("ep-sam***.neon.tech", "proddb",
                            input_fn=lambda _: "yes", interactive=True)


def test_confirmation_must_name_the_database(mig):
    with pytest.raises(SystemExit, match="Confirmation not given"):
        mig.confirm_execute("ep-sam***.neon.tech", "proddb",
                            input_fn=lambda _: "MIGRATE neondb", interactive=True)


def test_confirmation_eof_cancels(mig):
    def eof(_):
        raise EOFError

    with pytest.raises(SystemExit, match="Confirmation not given"):
        mig.confirm_execute("ep-sam***.neon.tech", "proddb", input_fn=eof, interactive=True)


def test_confirmation_requires_interactive_terminal(mig):
    with pytest.raises(SystemExit, match="interactive terminal"):
        mig.confirm_execute("ep-sam***.neon.tech", "proddb",
                            input_fn=lambda _: "MIGRATE proddb", interactive=False)


def test_confirmation_prompt_shows_target(mig, capsys):
    prompts = []
    mig.confirm_execute("ep-sam***.neon.tech", "proddb",
                        input_fn=lambda p: prompts.append(p) or "MIGRATE proddb",
                        interactive=True)
    out = capsys.readouterr().out
    assert "ep-sam***.neon.tech" in out and "proddb" in out
    assert "MIGRATE proddb" in prompts[0]


def test_execute_cancelled_writes_nothing_and_keeps_source(mig, monkeypatch, source_db, tmp_path):
    monkeypatch.setenv("TARGET_DATABASE_URL", DIRECT)
    backup = tmp_path / "backup.db"
    backup.write_bytes(source_db.read_bytes())
    monkeypatch.setattr(mig, "ROOT", tmp_path)
    monkeypatch.setattr(mig, "backup_sqlite", lambda _: backup)
    monkeypatch.setattr(mig, "check_target", lambda _: {t: 0 for t, _, _ in mig.TABLES})
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda _: "no")

    def no_copy(*_):
        raise AssertionError("copy must not run after a cancelled confirmation")

    monkeypatch.setattr(mig, "copy_all", no_copy)
    before = digest(source_db)
    with pytest.raises(SystemExit, match="Confirmation not given"):
        run_main(mig, monkeypatch, "--source", str(source_db), "--execute")
    assert digest(source_db) == before


def test_dry_run_never_asks_or_copies(mig, monkeypatch, source_db, tmp_path):
    monkeypatch.setenv("TARGET_DATABASE_URL", DIRECT)
    backup = tmp_path / "backup.db"
    backup.write_bytes(source_db.read_bytes())
    monkeypatch.setattr(mig, "ROOT", tmp_path)
    monkeypatch.setattr(mig, "backup_sqlite", lambda _: backup)
    monkeypatch.setattr(mig, "check_target", lambda _: {t: 0 for t, _, _ in mig.TABLES})

    def fail(*_, **__):
        raise AssertionError("dry run must not confirm or copy")

    monkeypatch.setattr(mig, "confirm_execute", fail)
    monkeypatch.setattr(mig, "copy_all", fail)
    before = digest(source_db)
    run_main(mig, monkeypatch, "--source", str(source_db))
    assert digest(source_db) == before


def test_non_empty_target_is_still_refused(mig, monkeypatch, source_db, tmp_path):
    monkeypatch.setenv("TARGET_DATABASE_URL", DIRECT)
    backup = tmp_path / "backup.db"
    backup.write_bytes(source_db.read_bytes())
    monkeypatch.setattr(mig, "ROOT", tmp_path)
    monkeypatch.setattr(mig, "backup_sqlite", lambda _: backup)
    counts = {t: 0 for t, _, _ in mig.TABLES}
    counts["alerts"] = 3
    monkeypatch.setattr(mig, "check_target", lambda _: counts)
    with pytest.raises(SystemExit, match="not empty"):
        run_main(mig, monkeypatch, "--source", str(source_db), "--execute")
