"""POST /api/auth/session, GET /api/auth/me and session tokens on real routes."""

from datetime import datetime, timezone

import pytest

from backend import config
from backend.auth import session_tokens as st

ADMIN = "test-admin-token"
RESIDENT = "test-resident-token"


def _login(client, token, role, remember=False):
    return client.post("/api/auth/session", json={"token": token, "role": role, "remember": remember})


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("token, role", [(ADMIN, "admin"), (RESIDENT, "resident")])
def test_master_token_is_exchanged_for_session_token(test_client, token, role):
    response = _login(test_client, token, role)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    body = response.json()
    assert body["role"] == role
    assert body["remember"] is False
    assert body["session_token"].startswith("jns1.")
    assert token not in body["session_token"]

    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    hours = (expires - datetime.now(timezone.utc)).total_seconds() / 3600
    assert config.SESSION_TTL_HOURS - 0.1 < hours <= config.SESSION_TTL_HOURS


def test_remember_me_extends_expiry(test_client):
    body = _login(test_client, ADMIN, "admin", remember=True).json()
    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    days = (expires - datetime.now(timezone.utc)).total_seconds() / 86400
    assert body["remember"] is True
    assert config.REMEMBER_TTL_DAYS - 0.01 < days <= config.REMEMBER_TTL_DAYS


def test_invalid_master_token_is_rejected(test_client):
    response = _login(test_client, "wrong-token", "admin")
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid access token."


@pytest.mark.parametrize("token, role, message", [
    (RESIDENT, "admin", "Administrator access is required."),
    (ADMIN, "resident", "Resident access is required."),
])
def test_role_mismatch_is_forbidden(test_client, token, role, message):
    response = _login(test_client, token, role)
    assert response.status_code == 403
    assert response.json()["detail"] == message


def test_session_token_cannot_be_renewed_with_itself(test_client):
    session = _login(test_client, ADMIN, "admin").json()["session_token"]
    assert _login(test_client, session, "admin").status_code == 401


@pytest.mark.parametrize("payload", [
    {"token": "", "role": "admin"},
    {"token": ADMIN, "role": "root"},
    {"token": "x" * 600, "role": "admin"},
    {"role": "admin"},
])
def test_invalid_request_bodies_are_rejected(test_client, payload):
    assert test_client.post("/api/auth/session", json=payload).status_code == 422


@pytest.mark.parametrize("token, role", [(ADMIN, "admin"), (RESIDENT, "resident")])
def test_me_reports_role_for_session_and_master_tokens(test_client, token, role):
    session = _login(test_client, token, role).json()["session_token"]
    for presented in (session, token):
        response = test_client.get("/api/auth/me", headers=_bearer(presented))
        assert response.status_code == 200
        assert response.json() == {"role": role}


def test_me_rejects_missing_and_invalid_tokens(test_client):
    assert test_client.get("/api/auth/me").status_code == 401
    assert test_client.get("/api/auth/me", headers=_bearer("jns1.bad.token")).status_code == 401


def test_admin_session_token_works_on_admin_routes(test_client):
    session = _login(test_client, ADMIN, "admin").json()["session_token"]
    assert test_client.get("/api/dashboard/overview", headers=_bearer(session)).status_code == 200
    assert test_client.get("/api/reports", headers=_bearer(session)).status_code == 200


def test_resident_session_token_works_on_resident_routes(test_client):
    session = _login(test_client, RESIDENT, "resident").json()["session_token"]
    assert test_client.get("/api/reports/mine", headers=_bearer(session)).status_code == 200


def test_resident_session_token_is_forbidden_on_admin_routes(test_client):
    session = _login(test_client, RESIDENT, "resident").json()["session_token"]
    assert test_client.get("/api/dashboard/overview", headers=_bearer(session)).status_code == 403
    assert test_client.get("/api/reports", headers=_bearer(session)).status_code == 403


def test_admin_session_token_is_forbidden_on_resident_routes(test_client):
    session = _login(test_client, ADMIN, "admin").json()["session_token"]
    assert test_client.get("/api/reports/mine", headers=_bearer(session)).status_code == 403


def test_expired_session_token_is_rejected(test_client):
    token, _ = st.issue_session_token("admin", now=1_000_000)   # expired long ago
    response = test_client.get("/api/dashboard/overview", headers=_bearer(token))
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


def test_tampered_session_token_is_rejected(test_client):
    session = _login(test_client, RESIDENT, "resident").json()["session_token"]
    tampered = session[:-2] + ("AA" if not session.endswith("AA") else "BB")
    assert test_client.get("/api/reports/mine", headers=_bearer(tampered)).status_code == 401


def test_rotating_the_session_secret_ends_sessions(test_client, monkeypatch):
    session = _login(test_client, ADMIN, "admin").json()["session_token"]
    monkeypatch.setattr(config, "SESSION_SECRET", "a-brand-new-secret-" + "z" * 30)
    assert test_client.get("/api/auth/me", headers=_bearer(session)).status_code == 401


def test_sign_in_returns_503_when_no_safe_key_is_configured(test_client, monkeypatch):
    monkeypatch.setattr(config, "SESSION_SECRET", "")
    monkeypatch.setattr(config, "REQUIRE_SESSION_SECRET", True)    # e.g. on Render
    response = _login(test_client, ADMIN, "admin")
    assert response.status_code == 503
    assert response.json()["detail"] == "Browser sign-in is not configured on the server."
    assert ADMIN not in response.text


def test_disabled_sessions_reject_session_tokens_but_keep_master_tokens(test_client, monkeypatch):
    session = _login(test_client, ADMIN, "admin").json()["session_token"]
    monkeypatch.setattr(config, "SESSION_SECRET", "short")
    assert test_client.get("/api/auth/me", headers=_bearer(session)).status_code == 401
    assert test_client.get("/api/auth/me", headers=_bearer(ADMIN)).status_code == 200


def test_session_secret_from_test_environment_is_dedicated():
    assert st.key_status() == "dedicated JIRANINET_SESSION_SECRET"


@pytest.mark.parametrize("value", [
    "test-admin-tokén",            # one accented character
    "“test-admin-token”",          # smart quotes from a pasted token
    "\u20ac" * 20,
    ADMIN + "\u200b",              # trailing zero-width space (not removed by strip())
])
def test_non_ascii_master_token_on_sign_in_returns_401(test_client, value):
    response = _login(test_client, value, "admin")
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid access token."


@pytest.mark.parametrize("raw", [
    "Bearer jns1.x.\u00e9",            # non-ASCII session token
    "Bearer test-admin-tok\u00e9n",    # non-ASCII master token
    "Bearer \u00ff\u00fe\u00fd",
])
def test_non_ascii_bearer_tokens_return_401_not_500(test_client, raw):
    # HTTP header bytes are decoded as Latin-1 by the server.
    headers = {"Authorization": raw.encode("latin-1")}
    for path in ("/api/auth/me", "/api/dashboard/overview", "/api/reports/mine"):
        response = test_client.get(path, headers=headers)
        assert response.status_code == 401, (path, response.status_code)


def test_master_token_role_rejects_non_ascii_without_raising():
    from backend.auth.dependencies import master_token_role

    assert master_token_role("tést") is None
    assert master_token_role(ADMIN + "é") is None
    assert master_token_role(ADMIN) == "admin"
    assert master_token_role(RESIDENT) == "resident"
    assert master_token_role("wrong-token") is None


def test_master_tokens_still_work_directly(test_client):
    assert test_client.get("/api/dashboard/overview", headers=_bearer(ADMIN)).status_code == 200
    assert test_client.get("/api/reports/mine", headers=_bearer(RESIDENT)).status_code == 200
