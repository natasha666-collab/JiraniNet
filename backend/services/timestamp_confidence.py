"""Timestamp confidence for resident reports.

Rates how reliable a report's occurrence time is, from the delay between
when the resident says the issue happened (occurred_at) and when the server
received the report (submitted_at). It is derived on read from the two stored
timestamps, so nothing extra is persisted.

Confidence is informational only. It never changes a report's correlation
outcome (Corroborated / Unverified / Blind Spot) and does not stop a report
from being correlated.
"""

from datetime import datetime, timedelta, timezone

HIGH_MAX_MINUTES = 15
MEDIUM_MAX_MINUTES = 60

# Allowed clock difference between a resident's device and the server.
FUTURE_TOLERANCE = timedelta(minutes=5)

LEVELS = ("high", "medium", "low", "unknown")


def _to_utc(value) -> datetime | None:
    """Parse an ISO string or datetime into an aware UTC datetime."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None

    return parsed.astimezone(timezone.utc)


def is_too_far_in_future(occurred_at: datetime, now: datetime | None = None) -> bool:
    """True if occurred_at is later than now plus the allowed clock tolerance."""
    occurred = _to_utc(occurred_at)
    reference = _to_utc(now) if now is not None else datetime.now(timezone.utc)

    if occurred is None or reference is None:
        return False

    return occurred > reference + FUTURE_TOLERANCE


def assess_timestamp_confidence(occurred_at, submitted_at) -> dict:
    """Return {"level": high|medium|low|unknown, "delay_minutes": float|None}.

    - high:    delay of 0 to 15 minutes (inclusive)
    - medium:  more than 15 and up to 60 minutes
    - low:     more than 60 minutes
    - unknown: a timestamp is missing or invalid, or the occurrence time is
               later than the submission time by more than the clock tolerance
    Small negative delays within the tolerance count as 0 (device clock skew).
    """
    occurred = _to_utc(occurred_at)
    submitted = _to_utc(submitted_at)

    if occurred is None or submitted is None:
        return {"level": "unknown", "delay_minutes": None}

    delay = submitted - occurred

    if delay < -FUTURE_TOLERANCE:
        return {"level": "unknown", "delay_minutes": None}

    delay_minutes = max(delay.total_seconds(), 0.0) / 60

    if delay_minutes <= HIGH_MAX_MINUTES:
        level = "high"
    elif delay_minutes <= MEDIUM_MAX_MINUTES:
        level = "medium"
    else:
        level = "low"

    return {"level": level, "delay_minutes": round(delay_minutes, 1)}
