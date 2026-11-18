"""
backend/seed/seeder.py
───────────────────────
Idempotent database seeder for JiraniNet.

Milestone 1 scope
─────────────────
This milestone implements:
  - The seed_meta version-marker mechanism (TD-05).
  - Idempotency: repeated application startups never duplicate seed data.
  - A stub run() that is safe to call and produces the seed_meta row.

Milestone 2 will extend run() to:
  - Insert the 13 NetworkNode records.
  - Generate and insert 26,208 historical TelemetryRecords
    (13 nodes × 2,016 records per node at 5-minute intervals over 7 days).

CLI reset (development only)
─────────────────────────────
  python -m backend.seed.seeder --reset

  This drops all seed data and the seed_meta row, then re-runs seeding from
  scratch.  DESTRUCTIVE — do not use in production.
"""

from dotenv import load_dotenv

load_dotenv()

import json
import logging
import sys
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.config import SEED_VERSION, NODE_BASELINE_PARAMS, ZONE_NODES
from backend.models.seed_meta import SeedMeta
from backend.models.network_node import NetworkNode
logger = logging.getLogger(__name__)


def _get_seed_meta(db: Session) -> SeedMeta | None:
    """Return the current seed_meta row, or None if it does not exist."""
    return db.get(SeedMeta, 1)


def _write_seed_meta(db: Session, record_counts: dict) -> None:
    """Write or update the seed_meta row to record a completed seed pass."""
    now_utc = datetime.now(timezone.utc).isoformat()
    existing = _get_seed_meta(db)
    if existing:
        existing.seed_version = SEED_VERSION
        existing.seeded_at = now_utc
        existing.record_counts = json.dumps(record_counts)
    else:
        row = SeedMeta(
            id=1,
            seed_version=SEED_VERSION,
            seeded_at=now_utc,
            record_counts=json.dumps(record_counts),
        )
        db.add(row)
    db.commit()
    logger.info(
        "seed_meta written: version=%s, counts=%s", SEED_VERSION, record_counts
    )


def needs_seeding(db: Session) -> bool:
    """
    Return True if seeding should run.

    Seeding is needed when:
    - No seed_meta row exists (fresh database), OR
    - The stored seed_version differs from the current SEED_VERSION in config
      (schema change requires a fresh seed pass).
    """
    meta = _get_seed_meta(db)
    if meta is None:
        logger.info("seed_meta not found — seeding required.")
        return True
    if meta.seed_version != SEED_VERSION:
        logger.info(
            "seed_meta version mismatch: stored=%s, expected=%s — reseeding.",
            meta.seed_version,
            SEED_VERSION,
        )
        return True
    logger.info(
        "seed_meta up to date (version=%s) — skipping seed.", SEED_VERSION
    )
    return False



def run(db: Session) -> None:
    """
    Seed configured network nodes and record the completed seed version.

    Existing nodes are reused rather than duplicated.
    """
    if not needs_seeding(db):
        return

    logger.info("Starting seed process (version=%s)", SEED_VERSION)

    try:
        # Build a mapping from each node name to its zone.
        node_zones = {
            node_name: zone
            for zone, node_names in ZONE_NODES.items()
            for node_name in node_names
        }

        node_count = 0

        for node_name in NODE_BASELINE_PARAMS:
            zone = node_zones.get(node_name)

            if zone is None:
                raise ValueError(
                    f"No zone configured for network node: {node_name}"
                )

            existing_node = (
                db.query(NetworkNode)
                .filter_by(name=node_name)
                .first()
            )

            if existing_node is None:
                db.add(
                    NetworkNode(
                        name=node_name,
                        zone=zone,
                        is_active=True,
                    )
                )
                node_count += 1
            else:
                # Keep existing nodes aligned with the configuration.
                existing_node.zone = zone
                existing_node.is_active = True

        # Ensure node inserts succeed before recording seed completion.
        db.flush()

        record_counts = {
            "network_nodes": db.query(NetworkNode).count(),
            "telemetry_records": 0,
        }

        _write_seed_meta(db, record_counts)

        logger.info(
            "Seed process complete. New nodes inserted: %s",
            node_count,
        )

    except Exception:
        db.rollback()
        logger.exception("Seed process failed.")
        raise



def reset(db: Session) -> None:
    """
    Delete network node seed data and the seed marker, then reseed.

    FOR DEVELOPMENT USE ONLY. This is destructive.
    """
    logger.warning("Resetting seed data - this is destructive!")

    try:
        db.query(NetworkNode).delete(synchronize_session=False)
        db.query(SeedMeta).delete(synchronize_session=False)
        db.commit()

        logger.info("Seed data cleared.")
        run(db)

    except Exception:
        db.rollback()
        logger.exception("Seed reset failed.")
        raise



# ── CLI entry point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    from backend.database import SessionLocal, init_db
    init_db()

    with SessionLocal() as db:
        if "--reset" in sys.argv:
            reset(db)
        else:
            run(db)
