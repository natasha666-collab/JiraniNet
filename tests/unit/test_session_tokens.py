"""Signed, expiring session tokens (backend/auth/session_tokens.py)."""

import base64
import json

import pytest

from backend import config
from backend.auth import session_tokens as st

KEY = b"unit-test-session-key"
NOW = 1_800_000_000


def _parts(token):
    prefix, body, sig = token.split(".")
    return prefix, body, sig


def _decode(body):
    return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))


def _encode(payload):
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.mark.parametrize("role", ["admin", "resident"])
def test_round_trip(role):
    token, expires = st.issue_session_token(role, key=KEY, now=NOW)
    assert token.startswith("jns1.")
    payload = st.verify_session_token(token, key=KEY, now=NOW + 1)
    assert payload["role"] == role
    assert payload["exp"] == expires
    assert payload["rm"] is False


def test_lifetimes_follow_remember_flag():
    _, normal = st.issue_session_token("admin", key=KEY, now=NOW)
    _, remembered = st.issue_session_token("admin", remember=True, key=KEY, now=NOW)
    assert normal - NOW == config.SESSION_TTL_HOURS * 3600
    assert remembered - NOW == config.REMEMBER_TTL_DAYS * 86400


def test_session_ids_are_unique():
    a, _ = st.issue_session_token("admin", key=KEY, now=NOW)
    b, _ = st.issue_session_token("admin", key=KEY, now=NOW)
    assert a != b


def test_expired_token_is_rejected():
    token, expires = st.issue_session_token("admin", key=KEY, now=NOW)
    assert st.verify_session_token(token, key=KEY, now=expires - 1) is not None
    assert st.verify_session_token(token, key=KEY, now=expires) is None


def test_wrong_key_is_rejected():
    token, _ = st.issue_session_token("admin", key=KEY, now=NOW)
    assert st.verify_session_token(token, key=b"another-key", now=NOW) is None


def test_role_escalation_by_editing_payload_is_rejected():
    token, _ = st.issue_session_token("resident", key=KEY, now=NOW)
    prefix, body, sig = _parts(token)
    payload = _decode(body)
    payload["role"] = "admin"
    forged = f"{prefix}.{_encode(payload)}.{sig}"
    assert st.verify_session_token(forged, key=KEY, now=NOW) is None


def test_extended_expiry_by_editing_payload_is_rejected():
    token, _ = st.issue_session_token("admin", key=KEY, now=NOW)
    prefix, body, sig = _parts(token)
    payload = _decode(body)
    payload["exp"] += 10 * 365 * 86400
    forged = f"{prefix}.{_encode(payload)}.{sig}"
    assert st.verify_session_token(forged, key=KEY, now=NOW) is None


@pytest.mark.parametrize("bad", [
    "", "jns1", "jns1..", "jns1.a.b.c", "jns2.abc.def", "not-a-token",
    "jns1.!!!.???", "jns1." + "a" * 2000 + ".b",
])
def test_malformed_tokens_are_rejected(bad):
    assert st.verify_session_token(bad, key=KEY, now=NOW) is None


def test_correctly_signed_but_invalid_payload_is_rejected():
    for payload in ({"v": 1, "role": "root", "exp": NOW + 60},
                    {"v": 2, "role": "admin", "exp": NOW + 60},
                    {"v": 1, "role": "admin", "exp": "never"},
                    ["not", "a", "dict"]):
        body = _encode(payload)
        message = f"jns1.{body}"
        token = f"{message}.{st._sign(message, KEY)}"
        assert st.verify_session_token(token, key=KEY, now=NOW) is None


@pytest.mark.parametrize("bad", [
    "jns1.x.é",                    # non-ASCII signature
    "jns1.é.sig",                  # non-ASCII payload
    "jns1.eyJ2IjoxfQ.sïg",
    "jns1.\u20ac\u20ac.\u20ac",     # euro signs
    "jns1.a.b\u00a0",               # non-breaking space
])
def test_non_ascii_session_tokens_fail_without_raising(bad):
    assert st.verify_session_token(bad, key=KEY, now=NOW) is None
    assert st.verify_session_token(bad) is None          # configured key path


def test_valid_token_with_non_ascii_appended_is_rejected():
    token, _ = st.issue_session_token("admin", key=KEY, now=NOW)
    assert st.verify_session_token(token, key=KEY, now=NOW) is not None
    assert st.verify_session_token(token + "é", key=KEY, now=NOW) is None


def test_unknown_role_cannot_be_issued():
    with pytest.raises(ValueError):
        st.issue_session_token("root", key=KEY, now=NOW)


STRONG_SECRET = "s" * 40
STRONG_ADMIN = "admin-master-token-aaaaaaaa"
STRONG_RESIDENT = "resident-master-token-bbbbbbbb"


@pytest.fixture
def dev_fallback(monkeypatch):
    """No dedicated secret, not required, two strong master tokens."""
    monkeypatch.setattr(config, "SESSION_SECRET", "")
    monkeypatch.setattr(config, "REQUIRE_SESSION_SECRET", False)
    monkeypatch.setattr(config, "ADMIN_TOKEN", STRONG_ADMIN)
    monkeypatch.setattr(config, "RESIDENT_TOKEN", STRONG_RESIDENT)


def test_signing_key_prefers_configured_secret(monkeypatch):
    monkeypatch.setattr(config, "SESSION_SECRET", STRONG_SECRET)
    assert st.signing_key() == STRONG_SECRET.encode()


def test_dedicated_secret_is_used_even_when_required(monkeypatch):
    monkeypatch.setattr(config, "SESSION_SECRET", STRONG_SECRET)
    monkeypatch.setattr(config, "REQUIRE_SESSION_SECRET", True)
    assert st.signing_key() == STRONG_SECRET.encode()
    assert st.key_status() == "dedicated JIRANINET_SESSION_SECRET"


@pytest.mark.parametrize("short", ["x", "too-short-secret", "y" * 31])
def test_short_dedicated_secret_disables_sessions(monkeypatch, short):
    monkeypatch.setattr(config, "SESSION_SECRET", short)
    monkeypatch.setattr(config, "ADMIN_TOKEN", STRONG_ADMIN)        # no silent fallback
    monkeypatch.setattr(config, "RESIDENT_TOKEN", STRONG_RESIDENT)
    with pytest.raises(st.SessionConfigError, match="at least 32"):
        st.signing_key()
    assert st.verify_session_token("jns1.e30.sig") is None
    with pytest.raises(st.SessionConfigError):
        st.issue_session_token("admin")


def test_required_secret_missing_disables_sessions_even_with_strong_tokens(monkeypatch):
    monkeypatch.setattr(config, "SESSION_SECRET", "")
    monkeypatch.setattr(config, "REQUIRE_SESSION_SECRET", True)
    monkeypatch.setattr(config, "ADMIN_TOKEN", STRONG_ADMIN)
    monkeypatch.setattr(config, "RESIDENT_TOKEN", STRONG_RESIDENT)
    with pytest.raises(st.SessionConfigError, match="required"):
        st.signing_key()
    assert st.key_status().startswith("DISABLED")


@pytest.mark.parametrize("admin, resident", [
    ("", STRONG_RESIDENT),                       # missing admin token
    (STRONG_ADMIN, ""),                          # missing resident token
    ("", ""),                                    # both missing
    ("short", STRONG_RESIDENT),                  # too short
    (STRONG_ADMIN, "x" * 15),                    # one under the minimum
    ("change-me-admin-token", STRONG_RESIDENT),  # .env.example placeholder
    (STRONG_ADMIN, "change-me-resident-token"),
    ("your-admin-token-here-xxxx", STRONG_RESIDENT),
])
def test_missing_or_weak_master_tokens_never_produce_a_key(monkeypatch, admin, resident):
    monkeypatch.setattr(config, "SESSION_SECRET", "")
    monkeypatch.setattr(config, "REQUIRE_SESSION_SECRET", False)
    monkeypatch.setattr(config, "ADMIN_TOKEN", admin)
    monkeypatch.setattr(config, "RESIDENT_TOKEN", resident)
    with pytest.raises(st.SessionConfigError):
        st.signing_key()
    assert st.key_status().startswith("DISABLED")


def test_derived_key_used_only_in_development_with_strong_tokens(dev_fallback):
    key = st.signing_key()
    assert len(key) == 32                        # HMAC-SHA256 digest
    assert st.key_status() == "derived from the master tokens (development only)"
    token, _ = st.issue_session_token("admin")
    assert st.verify_session_token(token)["role"] == "admin"


def test_derived_key_changes_when_a_master_token_rotates(dev_fallback, monkeypatch):
    first = st.signing_key()
    token, _ = st.issue_session_token("admin")

    monkeypatch.setattr(config, "RESIDENT_TOKEN", STRONG_RESIDENT + "-rotated")
    assert st.signing_key() != first
    assert st.verify_session_token(token) is None


def test_derived_key_is_not_a_master_token(dev_fallback):
    key = st.signing_key()
    assert STRONG_ADMIN.encode() not in key and STRONG_RESIDENT.encode() not in key


def test_key_status_never_contains_key_material(monkeypatch):
    monkeypatch.setattr(config, "SESSION_SECRET", STRONG_SECRET)
    assert STRONG_SECRET not in st.key_status()


def test_payload_contains_no_master_token():
    token, _ = st.issue_session_token("admin")
    _, body, _ = _parts(token)
    text = json.dumps(_decode(body))
    assert config.ADMIN_TOKEN not in text
    assert config.RESIDENT_TOKEN not in text
