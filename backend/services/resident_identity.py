"""Server-side resident identity utilities.

The live demo resident has one stable, server-side identity key,
``live_demo_resident``. It is deliberately NOT derived from the resident
access token, so rotating JIRANINET_RESIDENT_TOKEN (or signing in with a
session token) never changes which reports a resident owns. The identity is
never supplied by the browser.

Two helpers:

* find_live_resident(db): read-only lookup; returns None if the resident has
  not been created yet. Use it in every read-only endpoint.
* get_or_create_live_resident(db): creates the resident on first use. Use it
  only in operations that write anyway (report submission, AI conversations),
  so the new row is committed together with that write.
"""

from sqlalchemy.orm import Session

from backend.models.resident import Resident

LIVE_RESIDENT_SESSION_ID = "live_demo_resident"
LIVE_RESIDENT_DISPLAY_NAME = "Live Demo Resident"


def get_resident_session_id() -> str:
    """Return the stable identity key of the live demo resident."""
    return LIVE_RESIDENT_SESSION_ID


def find_live_resident(db: Session) -> Resident | None:
    """Return the live demo resident, or None. Never writes to the database."""
    return (
        db.query(Resident)
        .filter(Resident.resident_session_id == LIVE_RESIDENT_SESSION_ID)
        .first()
    )


def get_or_create_live_resident(db: Session) -> Resident:
    """Return the live demo resident, creating it if needed (write paths only)."""
    resident = find_live_resident(db)

    if resident is not None:
        return resident

    resident = Resident(
        resident_session_id=LIVE_RESIDENT_SESSION_ID,
        display_name=LIVE_RESIDENT_DISPLAY_NAME,
        is_demo=True,
    )

    db.add(resident)
    db.flush()

    return resident
