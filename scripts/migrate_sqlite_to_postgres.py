"""Copy a JiraniNet SQLite database into an empty PostgreSQL (Neon) database.

SAFE BY DEFAULT: without --execute this only creates a backup, checks the
target and prints a plan. Nothing is written to PostgreSQL.

What it does with --execute
1. Makes a consistent copy of the SQLite source with the SQLite online-backup
   API (includes WAL contents) under migration_backups/. The source database is
   opened read-only and is never modified or deleted.
2. Requires the PostgreSQL schema to exist already (run `alembic upgrade head`
   first) and every target table to be EMPTY. It refuses to merge into or
   overwrite existing data.
3. Copies all nine tables in foreign-key order inside ONE transaction:
   seed_meta, network_nodes, residents, telemetry_records, alerts,
   resident_reports, correlation_records, ai_conversations, ai_messages.
   IDs and timestamp strings are copied unchanged; 0/1 become booleans.
4. Resets every id sequence to MAX(id).
5. Verifies row counts and foreign-key integrity; on any mismatch the whole
   transaction is rolled back, leaving PostgreSQL empty again.

Interrupted run: because everything happens in a single transaction, a crash
or Ctrl+C before commit leaves the target unchanged. Re-run the command.

Usage
    # dry run (backup + checks + plan only)
    python scripts/migrate_sqlite_to_postgres.py --source jiraninet.db

    # real copy; asks you to type a confirmation naming the target database
    python scripts/migrate_sqlite_to_postgres.py --source jiraninet.db --execute

Target safeguards
- The target URL is read ONLY from TARGET_DATABASE_URL. There is deliberately
  no fallback to DATABASE_URL, so the app's own database is never picked up by
  accident. The URL is never printed.
- Pooled endpoints (Neon "-pooler" hosts, PgBouncer) are rejected. Use the
  direct/unpooled connection string.
- Only a masked host and the database name are displayed.
- --execute requires an interactive terminal and typing the exact phrase
  "MIGRATE <database>" before anything is written.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.exc import ArgumentError  # noqa: E402

from backend.database import normalize_database_url  # noqa: E402

# Dependency order: parents before children.
TABLES: list[tuple[str, list[str], list[str]]] = [
    # (table, columns, boolean columns)
    ("seed_meta", ["id", "seed_version", "seeded_at", "record_counts"], []),
    ("network_nodes", ["id", "name", "zone", "is_active", "created_at"], ["is_active"]),
    ("residents", ["id", "resident_session_id", "display_name", "is_demo", "created_at"], ["is_demo"]),
    ("telemetry_records", ["id", "node_id", "recorded_at", "latency_ms", "packet_loss_pct",
                           "throughput_mbps", "is_up", "scenario"], ["is_up"]),
    ("alerts", ["id", "node_id", "metric", "current_value", "threshold", "reason", "status",
                "first_detected_at", "last_detected_at", "resolved_at"], []),
    ("resident_reports", ["id", "resident_id", "zone", "issue_type", "description",
                          "occurred_at", "submitted_at", "idempotency_key"], []),
    ("correlation_records", ["id", "report_id", "outcome", "rationale", "window_start",
                             "window_end", "timezone", "assessment_type", "assessed_at"], []),
    ("ai_conversations", ["id", "user_id", "role", "created_at", "updated_at"], []),
    ("ai_messages", ["id", "conversation_id", "role", "content", "context_references",
                     "created_at"], []),
]

# (child table, column, parent table)
FOREIGN_KEYS = [
    ("telemetry_records", "node_id", "network_nodes"),
    ("alerts", "node_id", "network_nodes"),
    ("resident_reports", "resident_id", "residents"),
    ("correlation_records", "report_id", "resident_reports"),
    ("ai_messages", "conversation_id", "ai_conversations"),
]

BATCH_SIZE = 2000


def log(message: str) -> None:
    print(message, flush=True)


def backup_sqlite(source: Path) -> Path:
    """Consistent snapshot via the SQLite backup API; source opened read-only."""
    backup_dir = ROOT / "migration_backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = backup_dir / f"{source.stem}-{stamp}.db"

    src = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    check = sqlite3.connect(target)
    try:
        result = check.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        check.close()

    if result != "ok":
        raise SystemExit(f"Backup integrity check failed: {result}")

    return target


def sqlite_counts(conn: sqlite3.Connection) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t, _, _ in TABLES}


def sqlite_orphans(conn: sqlite3.Connection) -> dict[str, int]:
    return {
        f"{child}.{col}": conn.execute(
            f"SELECT COUNT(*) FROM {child} c LEFT JOIN {parent} p ON c.{col} = p.id "
            f"WHERE p.id IS NULL"
        ).fetchone()[0]
        for child, col, parent in FOREIGN_KEYS
    }


class TargetError(SystemExit):
    """Raised when the target database URL is missing or unsafe."""


def mask_host(host: str) -> str:
    """Keep the first 6 characters of the first DNS label and the domain."""
    first, _, rest = host.partition(".")
    shown = first[:6] + "***" if len(first) > 6 else "***"
    return f"{shown}.{rest}" if rest else shown


def is_pooled(url) -> bool:
    host = (url.host or "").lower()
    first_label = host.split(".", 1)[0]
    if "-pooler" in first_label:
        return True
    if url.port == 6432:  # default PgBouncer port
        return True
    query = {k.lower(): str(v).lower() for k, v in url.query.items()}
    return query.get("pgbouncer") in {"true", "1"}


def target_url() -> tuple[str, str, str]:
    """Return (url, masked_host, database) from TARGET_DATABASE_URL only."""
    raw = os.getenv("TARGET_DATABASE_URL", "").strip()
    if not raw:
        raise TargetError(
            "TARGET_DATABASE_URL is not set. Set it explicitly to the DIRECT "
            "(unpooled) PostgreSQL URL of the target. DATABASE_URL is not used."
        )

    url_text = normalize_database_url(raw)
    try:
        url = make_url(url_text)
    except ArgumentError:
        raise TargetError("TARGET_DATABASE_URL could not be parsed (value not shown).") from None

    if not url.drivername.startswith("postgresql"):
        raise TargetError("TARGET_DATABASE_URL must be a PostgreSQL URL (value not shown).")
    if not url.host or not url.database:
        raise TargetError("TARGET_DATABASE_URL must include a host and database name (value not shown).")
    if is_pooled(url):
        raise TargetError(
            "TARGET_DATABASE_URL points at a pooled endpoint. Use the direct/unpooled "
            "connection string (Neon host without '-pooler')."
        )

    return url_text, mask_host(url.host), url.database


def confirmation_phrase(database: str) -> str:
    return f"MIGRATE {database}"


def confirm_execute(masked_host: str, database: str, *, input_fn=None, interactive=None) -> None:
    """Require the operator to type a phrase naming the target database."""
    if input_fn is None:
        input_fn = input
    if interactive is None:
        interactive = sys.stdin.isatty()
    if not interactive:
        raise SystemExit("--execute requires an interactive terminal for confirmation. Aborted.")

    phrase = confirmation_phrase(database)
    log("")
    log("About to WRITE to this PostgreSQL target:")
    log(f"  host:     {masked_host}")
    log(f"  database: {database}")
    try:
        answer = input_fn(f"Type '{phrase}' to continue, anything else aborts: ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip() != phrase:
        raise SystemExit("Confirmation not given. Aborted, nothing was written.")


def check_target(pg) -> dict[str, int]:
    """Schema must exist (Alembic) and every table must be empty."""
    with pg.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if not version:
            raise SystemExit("No Alembic revision found. Run `alembic upgrade head` first.")
        counts = {t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t, _, _ in TABLES}
    return counts


def copy_all(src: sqlite3.Connection, pg, expected: dict[str, int]) -> None:
    with pg.begin() as conn:   # single transaction: commit only if all checks pass
        for table, columns, bools in TABLES:
            column_list = ", ".join(columns)
            params = ", ".join(f":{c}" for c in columns)
            insert = text(f"INSERT INTO {table} ({column_list}) VALUES ({params})")
            cursor = src.execute(f"SELECT {column_list} FROM {table} ORDER BY id")
            copied = 0

            while True:
                rows = cursor.fetchmany(BATCH_SIZE)
                if not rows:
                    break
                batch = []
                for row in rows:
                    record = dict(zip(columns, row))
                    for b in bools:
                        if record[b] is not None:
                            record[b] = bool(record[b])
                    batch.append(record)
                conn.execute(insert, batch)
                copied += len(batch)

            log(f"  copied {table}: {copied}")

        for table, _, _ in TABLES:
            conn.execute(text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 1), "
                f"(SELECT MAX(id) FROM {table}) IS NOT NULL)"
            ))
        log("  sequences reset")

        actual = {t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t, _, _ in TABLES}
        orphans = {
            f"{child}.{col}": conn.execute(text(
                f"SELECT COUNT(*) FROM {child} c LEFT JOIN {parent} p ON c.{col} = p.id "
                f"WHERE p.id IS NULL"
            )).scalar()
            for child, col, parent in FOREIGN_KEYS
        }

        mismatches = {t: (expected[t], actual[t]) for t in expected if expected[t] != actual[t]}
        bad_fks = {k: v for k, v in orphans.items() if v}

        if mismatches or bad_fks:
            raise RuntimeError(f"Verification failed: counts={mismatches} orphans={bad_fks}")

        log("  verification passed: row counts match, no orphaned foreign keys")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", default="jiraninet.db", help="SQLite database file (read-only)")
    parser.add_argument("--execute", action="store_true", help="Actually copy the data")
    args = parser.parse_args()

    source = (ROOT / args.source).resolve() if not Path(args.source).is_absolute() else Path(args.source)
    if not source.exists():
        raise SystemExit(f"Source database not found: {source}")

    # Validate the target before touching anything else (dry run included).
    url, masked_host, database = target_url()
    log(f"Target: host={masked_host} database={database} (direct connection)")

    log(f"Backing up {source.name} ...")
    backup = backup_sqlite(source)
    log(f"  backup: {backup.relative_to(ROOT)} (integrity ok)")

    src = sqlite3.connect(f"file:{backup.as_posix()}?mode=ro", uri=True)
    try:
        expected = sqlite_counts(src)
        orphans = sqlite_orphans(src)
        version = src.execute("SELECT seed_version FROM seed_meta WHERE id = 1").fetchone()
        log(f"Source rows: {expected}")
        log(f"Source seed_version: {version[0] if version else 'MISSING'}")
        if any(orphans.values()):
            raise SystemExit(f"Source has orphaned foreign keys, fix before migrating: {orphans}")

        pg = create_engine(url, pool_pre_ping=True)
        try:
            existing = check_target(pg)
            non_empty = {t: n for t, n in existing.items() if n}
            if non_empty:
                raise SystemExit(f"Target is not empty, refusing to overwrite: {non_empty}")
            log("Target schema present and empty.")

            if not args.execute:
                log("Dry run only. Re-run with --execute to copy the data.")
                return

            confirm_execute(masked_host, database)

            log("Copying (single transaction) ...")
            copy_all(src, pg, expected)
            log("Migration committed.")
        finally:
            pg.dispose()
    finally:
        src.close()


if __name__ == "__main__":
    main()
