"""Server-side resident identity utilities."""

import hashlib
import hmac

from sqlalchemy.orm import Session

from backend.config import RESIDENT_TOKEN
from backend.models.resident import Resident


def get_resident_session_id() -> str:
    """
    Derive a stable pseudonymous resident ID from the configured token.

    The raw authentication token is never stored or returned.
    """

    if not RESIDENT_TOKEN:
        raise RuntimeError(
            "Resident authentication token is not configured."
        )

    digest = hmac.new(
        RESIDENT_TOKEN.encode("utf-8"),
        b"jiraninet-resident-session",
        hashlib.sha256,
    ).hexdigest()

    return f"resident_{digest}"


def get_or_create_live_resident(db: Session) -> Resident:
    """Retrieve or create the resident associated with the demo login."""

    session_id = get_resident_session_id()

    resident = (
        db.query(Resident)
        .filter(Resident.resident_session_id == session_id)
        .first()
    )

    if resident is not None:
        return resident

    resident = Resident(
        resident_session_id=session_id,
        display_name="Live Demo Resident",
        is_demo=True,
    )

    db.add(resident)
    db.flush()

    return resident
