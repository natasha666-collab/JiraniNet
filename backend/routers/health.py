"""
backend/routers/health.py
──────────────────────────
Health-check endpoint.

GET /api/health
───────────────
Returns application status.  No authentication required — judges and load
balancers need to reach this without a session token.

Response
────────
{
    "status": "ok",
    "version": "1.0.0",
    "database": "ok" | "error: <message>"
}

The database check performs a minimal SELECT 1 to verify connectivity.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text

from backend.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])

APP_VERSION = "1.0.0"


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
    """
    Returns application health status.

    - status: "ok" if the application is running.
    - database: "ok" if the database connection succeeds, otherwise an error string.
    """
    db_status: str
    try:
        db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as exc:
        logger.error("Health check — database error: %s", exc)
        db_status = f"error: {exc}"

    return {
        "status": "ok",
        "version": APP_VERSION,
        "database": db_status,
    }
