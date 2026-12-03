"""
backend/auth/dependencies.py
─────────────────────────────
Demo authentication dependencies for JiraniNet.

⚠️  DEMO-ONLY SECURITY NOTICE ⚠️
────────────────────────────────
This module implements token-based authentication using two hardcoded demo
session tokens (admin and resident).  It is NOT suitable for production use.

In production, replace get_current_role() with a real authentication system
(e.g. JWT verification, OAuth2) without changing any route handler code.
The FastAPI Depends() pattern isolates auth from business logic so this
replacement can be made cleanly.

Tokens are compared using hmac.compare_digest() to prevent timing attacks,
even in a demo context.

Token flow
──────────
Client sends:   Authorization: Bearer <token>
The token is either a signed session token (``jns1.…``, issued by
POST /api/auth/session; see backend/auth/session_tokens.py) or a master token
(compared against ADMIN_TOKEN and RESIDENT_TOKEN).
Returns "admin" or "resident" or raises HTTP 401.
"""

import hmac
import logging
from typing import Literal

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
bearer_scheme = HTTPBearer(auto_error=False)

from backend.config import ADMIN_TOKEN, RESIDENT_TOKEN
from backend.auth.session_tokens import is_session_token, verify_session_token

logger = logging.getLogger(__name__)

Role = Literal["admin", "resident"]


def _extract_bearer_token(authorization: str) -> str:
    """
    Strip 'Bearer ' prefix from the Authorization header value.
    Raises HTTP 401 if the header is missing or malformed.
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header is required.",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header must be in the format: Bearer <token>.",
        )
    return parts[1]


def get_current_role(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Role:
    """
    FastAPI dependency: validates the Bearer token and returns the role.

    Returns "admin" or "resident".
    Raises HTTP 401 if the token is absent or does not match either demo token.

    Usage:
        @router.get("/example")
        def example(role: Role = Depends(get_current_role)):
            ...
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header is required.",
        )

    token = _extract_bearer_token(
        f"{credentials.scheme} {credentials.credentials}"
    )

    # Signed browser session token (issued by POST /api/auth/session).
    if is_session_token(token):
        payload = verify_session_token(token)
        if payload is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired or invalid. Please sign in again.",
            )
        return payload["role"]

    role = master_token_role(token)
    if role is not None:
        return role

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or unrecognised token.",
    )


def master_token_role(token: str) -> Role | None:
    """
    Return the role of a master token, or None.

    Uses constant-time comparison to prevent timing side-channels; both
    comparisons always run regardless of which token matches first.
    Non-ASCII input is rejected first: hmac.compare_digest raises TypeError
    for non-ASCII strings, and no master token can contain such characters.
    """
    if not isinstance(token, str) or not token.isascii():
        return None

    is_admin = hmac.compare_digest(token, ADMIN_TOKEN) if ADMIN_TOKEN else False
    is_resident = hmac.compare_digest(token, RESIDENT_TOKEN) if RESIDENT_TOKEN else False

    if is_admin:
        return "admin"
    if is_resident:
        return "resident"
    return None


def require_admin(role: Role = Depends(get_current_role)) -> Role:  # type: ignore[assignment]
    """
    FastAPI dependency: ensures the caller has the admin role.
    Raises HTTP 403 if the role is not 'admin'.

    Chains get_current_role via Depends so token validation always runs first.

    Usage (applied at router level):
        router = APIRouter(dependencies=[Depends(require_admin)])

    Or per-route:
        @router.post("/admin/action")
        def action(role: Role = Depends(require_admin)):
            ...
    """
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return role


def require_resident(role: Role = Depends(get_current_role)) -> Role:  # type: ignore[assignment]
    """
    FastAPI dependency: ensures the caller has the resident role.
    Raises HTTP 403 if the role is not 'resident'.
    """
    if role != "resident":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Resident access required.",
        )
    return role
