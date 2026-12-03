"""
backend/auth/session_tokens.py
──────────────────────────────
Signed, expiring browser session tokens.

The login pages exchange a master token (JIRANINET_ADMIN_TOKEN or
JIRANINET_RESIDENT_TOKEN) for a session token, so the master token is never
stored in the browser. A session token carries only its role, issue and expiry
times and a random session id, signed with HMAC-SHA256:

    jns1.<base64url(JSON payload)>.<base64url(signature)>

Tokens cannot be renewed with another session token; a new one needs the
master token. Rotating JIRANINET_SESSION_SECRET (or, in development when it is
unset, either master token) invalidates every outstanding session. See
signing_key() for the key rules.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from backend import config

PREFIX = "jns1"
MAX_TOKEN_LENGTH = 1024
VALID_ROLES = ("admin", "resident")


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


class SessionConfigError(RuntimeError):
    """Browser sessions are disabled because no safe signing key is configured."""


PLACEHOLDER_PREFIXES = ("change-me", "changeme", "your-", "replace")


def _is_strong_master_token(token: str) -> bool:
    return (
        len(token) >= config.DERIVED_KEY_MIN_TOKEN_LENGTH
        and not token.lower().startswith(PLACEHOLDER_PREFIXES)
    )


def signing_key() -> bytes:
    """
    Return the HMAC signing key, or raise SessionConfigError.

    1. JIRANINET_SESSION_SECRET, if set, must be at least 32 characters and is
       used as is. A short secret is an error; it never falls back silently.
    2. If the secret is required (JIRANINET_REQUIRE_SESSION_SECRET=1, or on
       Render) and missing, sessions are disabled.
    3. Development fallback: HMAC-SHA256 keyed with a fixed label over BOTH
       master tokens. Allowed only when both are set, at least 16 characters
       and not placeholders, so a missing or weak token never yields a
       predictable key. The derived key is a one-way digest; it reveals neither
       master token.
    """
    secret = config.SESSION_SECRET
    if secret:
        if len(secret) < config.SESSION_SECRET_MIN_LENGTH:
            raise SessionConfigError(
                f"JIRANINET_SESSION_SECRET must be at least "
                f"{config.SESSION_SECRET_MIN_LENGTH} characters."
            )
        return secret.encode("utf-8")

    if config.REQUIRE_SESSION_SECRET:
        raise SessionConfigError("JIRANINET_SESSION_SECRET is required but not set.")

    admin, resident = config.ADMIN_TOKEN, config.RESIDENT_TOKEN
    if not (_is_strong_master_token(admin) and _is_strong_master_token(resident)):
        raise SessionConfigError(
            "JIRANINET_SESSION_SECRET is not set and the master tokens are missing, "
            "too short or placeholders, so no safe signing key can be derived."
        )

    material = f"{admin}\x00{resident}".encode("utf-8")
    return hmac.new(b"jiraninet-session-key-v1", material, hashlib.sha256).digest()


def key_status() -> str:
    """Describe the key source for startup logs. Never includes key material."""
    try:
        signing_key()
    except SessionConfigError as exc:
        return f"DISABLED ({exc})"
    return "dedicated JIRANINET_SESSION_SECRET" if config.SESSION_SECRET else (
        "derived from the master tokens (development only)"
    )


def _sign(message: str, key: bytes) -> str:
    return _b64encode(hmac.new(key, message.encode("ascii"), hashlib.sha256).digest())


def is_session_token(token: str) -> bool:
    return token.startswith(PREFIX + ".")


def issue_session_token(
    role: str,
    *,
    remember: bool = False,
    key: bytes | None = None,
    now: float | None = None,
) -> tuple[str, int]:
    """Create a session token for ``role``. Returns (token, expires_at_epoch)."""
    if role not in VALID_ROLES:
        raise ValueError("Unknown role.")

    issued = int(now if now is not None else time.time())
    ttl = (config.REMEMBER_TTL_DAYS * 86400) if remember else (config.SESSION_TTL_HOURS * 3600)
    expires = issued + ttl

    payload = {
        "v": 1,
        "role": role,
        "iat": issued,
        "exp": expires,
        "sid": secrets.token_hex(8),
        "rm": bool(remember),
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    message = f"{PREFIX}.{body}"
    signature = _sign(message, key if key is not None else signing_key())
    return f"{message}.{signature}", expires


def verify_session_token(
    token: str,
    *,
    key: bytes | None = None,
    now: float | None = None,
) -> dict[str, Any] | None:
    """Return the payload of a valid, unexpired token, otherwise None."""
    if not isinstance(token, str) or len(token) > MAX_TOKEN_LENGTH:
        return None
    # Valid tokens are pure ASCII (base64url). Non-ASCII input would make
    # hmac.compare_digest / str.encode("ascii") raise instead of failing auth.
    if not token.isascii():
        return None

    parts = token.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        return None

    message = f"{parts[0]}.{parts[1]}"
    try:
        expected = _sign(message, key if key is not None else signing_key())
    except SessionConfigError:
        return None

    if not hmac.compare_digest(expected, parts[2]):
        return None

    try:
        payload = json.loads(_b64decode(parts[1]))
    except (ValueError, json.JSONDecodeError):
        return None

    if not isinstance(payload, dict) or payload.get("v") != 1:
        return None
    if payload.get("role") not in VALID_ROLES:
        return None

    exp = payload.get("exp")
    if not isinstance(exp, int):
        return None
    if exp <= int(now if now is not None else time.time()):
        return None

    return payload
