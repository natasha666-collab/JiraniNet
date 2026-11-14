"""
backend/models/seed_meta.py
────────────────────────────
ORM model for the seed_meta table.

Purpose
───────
seed_meta stores a single row (id=1) that acts as a version marker for the
database seed process.  On every application startup, the seeder checks whether
a row with the expected SEED_VERSION already exists.  If it does, seeding is
skipped entirely.  This prevents duplicate nodes and telemetry records regardless
of how many times the application restarts.

If SEED_VERSION is bumped in config.py (e.g. because the seed schema changed),
the seeder detects the mismatch and re-runs the full seed process.

Columns
───────
id              INTEGER  Primary key, always 1 (single-row table).
seed_version    TEXT     The version string from config.SEED_VERSION.
seeded_at       TEXT     ISO 8601 UTC timestamp of when seeding completed.
record_counts   TEXT     JSON object recording how many rows were inserted
                         per table, for auditability.
"""

from sqlalchemy import Column, Integer, String
from backend.database import Base


class SeedMeta(Base):
    __tablename__ = "seed_meta"

    id: int = Column(Integer, primary_key=True, default=1)
    seed_version: str = Column(String, nullable=False)
    seeded_at: str = Column(String, nullable=False)      # ISO 8601 UTC
    record_counts: str = Column(String, nullable=False)  # JSON string
