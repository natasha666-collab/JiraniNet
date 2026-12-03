"""Browser sign-in: exchange a master token for a signed session token."""

import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from backend.auth.dependencies import Role, get_current_role, master_token_role
from backend.auth.session_tokens import SessionConfigError, issue_session_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

ROLE_REQUIRED_MESSAGE = {
    "admin": "Administrator access is required.",
    "resident": "Resident access is required.",
}


class SessionRequest(BaseModel):
    token: str = Field(min_length=1, max_length=512)
    role: Literal["admin", "resident"]
    remember: bool = False


class SessionResponse(BaseModel):
    session_token: str
    role: Literal["admin", "resident"]
    expires_at: datetime
    remember: bool


@router.post("/session", response_model=SessionResponse)
def create_session(payload: SessionRequest, response: Response) -> SessionResponse:
    """
    Verify a master token and return a signed, expiring session token.

    Only master tokens are accepted here: a session token cannot be used to
    obtain a new one, so sessions always end at their expiry.
    """
    response.headers["Cache-Control"] = "no-store"

    role = master_token_role(payload.token.strip())
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
        )

    if role != payload.role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ROLE_REQUIRED_MESSAGE[payload.role],
        )

    try:
        token, expires = issue_session_token(role, remember=payload.remember)
    except SessionConfigError as exc:
        logger.error("Browser sign-in is disabled: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Browser sign-in is not configured on the server.",
        ) from None
    return SessionResponse(
        session_token=token,
        role=role,
        expires_at=datetime.fromtimestamp(expires, tz=timezone.utc),
        remember=payload.remember,
    )


@router.get("/me")
def current_session(response: Response, role: Role = Depends(get_current_role)) -> dict:
    """Return the role of the presented token (used to resume a remembered session)."""
    response.headers["Cache-Control"] = "no-store"
    return {"role": role}
