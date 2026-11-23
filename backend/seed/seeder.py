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

import json
import logging
import random
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy.orm import Session

from backend.config import (
    SEED_VERSION,
    SEED_INTERVAL_MINUTES,
    SEED_LOOKBACK_DAYS,
    SEED_RANDOM_SEED,
    NODE_BASELINE_PARAMS,
    ZONE_NODES,
)
from backend.models.correlation_record import CorrelationRecord
from backend.models.resident_report import ResidentReport
from backend.models.resident import Resident
from backend.models.seed_meta import SeedMeta
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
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
    db.flush()
    logger.info(
        "seed_meta prepared: version=%s, counts=%s", SEED_VERSION, record_counts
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


def _generate_historical_telemetry(
    node_id: int,
    node_name: str,
) -> list[TelemetryRecord]:
    """
    Generate deterministic historical telemetry for one node.

    Creates one record every configured interval across the
    configured historical period.
    """
    rng = random.Random(SEED_RANDOM_SEED + node_id)
    baseline = NODE_BASELINE_PARAMS[node_name]

    interval = timedelta(minutes=SEED_INTERVAL_MINUTES)
    total_records = (
        SEED_LOOKBACK_DAYS * 24 * 60 // SEED_INTERVAL_MINUTES
    )

    now = datetime.now(timezone.utc)

    # Align timestamps to the configured interval.
    minute = (
        now.minute // SEED_INTERVAL_MINUTES
    ) * SEED_INTERVAL_MINUTES

    end_time = now.replace(
        minute=minute,
        second=0,
        microsecond=0,
    )

    start_time = end_time - timedelta(days=SEED_LOOKBACK_DAYS)

    records = []

    for index in range(total_records):
        recorded_at = start_time + index * interval

        latency_mean, latency_std = baseline["latency_ms"]
        loss_mean, loss_std = baseline["packet_loss_pct"]
        throughput_mean, throughput_std = baseline["throughput_mbps"]

        latency = max(
            0.1,
            rng.gauss(latency_mean, latency_std),
        )

        packet_loss = min(
            100.0,
            max(0.0, rng.gauss(loss_mean, loss_std)),
        )

        throughput = max(
            0.1,
            rng.gauss(throughput_mean, throughput_std),
        )

        records.append(
            TelemetryRecord(
                node_id=node_id,
                recorded_at=recorded_at.isoformat(),
                latency_ms=round(latency, 3),
                packet_loss_pct=round(packet_loss, 3),
                throughput_mbps=round(throughput, 3),
                is_up=True,
                scenario="historical_seed",
            )
        )

    return records


def run(db: Session) -> None:
    """Seed network nodes and seven days of historical telemetry."""

    if not needs_seeding(db):
        logger.info("Database already seeded with version %s.", SEED_VERSION)
        return

    try:
        # If this is an upgrade, remove only telemetry created by
        # the previous historical seeding process.
        db.query(TelemetryRecord).filter_by(
            scenario="historical_seed"
        ).delete(synchronize_session=False)

        # Map each node name to its zone.
        node_zones = {
            node_name: zone
            for zone, node_names in ZONE_NODES.items()
            for node_name in node_names
        }

        # Create or update the 13 network nodes.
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
            else:
                existing_node.zone = zone
                existing_node.is_active = True

        # Save node changes within the transaction so IDs are available.
        db.flush()

        # Retrieve nodes and generate historical telemetry for each.
        nodes = {
            node.name: node
            for node in db.query(NetworkNode).all()
        }

        telemetry_records = []

        for node_name in NODE_BASELINE_PARAMS:
            node = nodes.get(node_name)

            if node is None:
                raise ValueError(
                    f"Network node could not be created: {node_name}"
                )

            telemetry_records.extend(
                _generate_historical_telemetry(
                    node_id=node.id,
                    node_name=node_name,
                )
            )

        db.add_all(telemetry_records)
        db.flush()

        # Record the counts for the seed metadata.
        record_counts = {
            "network_nodes": db.query(NetworkNode).count(),
            "telemetry_records": db.query(TelemetryRecord)
            .filter_by(scenario="historical_seed")
            .count(),
        }

        _write_seed_meta(db, record_counts)

        # Commit all seed changes together.
        db.commit()

        logger.info(
            "Seeding completed: version=%s, counts=%s",
            SEED_VERSION,
            record_counts,
        )

    except Exception:
        db.rollback()
        logger.exception("Database seeding failed.")
        raise


def reset(db: Session) -> None:
    """
    Reset all development seed data and reseed the database.

    This also removes existing telemetry records, so use it only
    when you intentionally want a clean development database.
    """

    try:
        # Delete report-related records in foreign-key order.
        db.query(CorrelationRecord).delete(synchronize_session=False)
        db.query(ResidentReport).delete(synchronize_session=False)
        db.query(Resident).delete(synchronize_session=False)
        # Delete telemetry first because it references network nodes.
        db.query(TelemetryRecord).delete(synchronize_session=False)

        # Delete network nodes and seed metadata.
        db.query(NetworkNode).delete(synchronize_session=False)
        db.query(SeedMeta).delete(synchronize_session=False)

        db.commit()

        logger.info("Development seed data reset.")

        # Recreate nodes and historical telemetry.
        run(db)

    except Exception:
        db.rollback()
        logger.exception("Database reset failed.")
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
