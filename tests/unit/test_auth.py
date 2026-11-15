"""Permanent tests for JiraniNet demo authentication."""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.auth.dependencies import (
    Role,
    get_current_role,
    require_admin,
    require_resident,
)


@pytest.fixture
def auth_client():
    """Create a small FastAPI app for testing authentication."""
    app = FastAPI()

    @app.get("/whoami")
    def who_am_i(role: Role = Depends(get_current_role)):
        return {"role": role}

    @app.get("/admin")
    def admin_route(role: Role = Depends(require_admin)):
        return {"message": "Admin access granted"}

    @app.get("/resident")
    def resident_route(role: Role = Depends(require_resident)):
        return {"message": "Resident access granted"}

    return TestClient(app)


def test_admin_token_identifies_admin(auth_client):
    response = auth_client.get(
        "/whoami",
        headers={"Authorization": "Bearer test-admin-token"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


def test_resident_token_identifies_resident(auth_client):
    response = auth_client.get(
        "/whoami",
        headers={"Authorization": "Bearer test-resident-token"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "resident"


def test_admin_can_access_admin_route(auth_client):
    response = auth_client.get(
        "/admin",
        headers={"Authorization": "Bearer test-admin-token"},
    )

    assert response.status_code == 200


def test_resident_cannot_access_admin_route(auth_client):
    response = auth_client.get(
        "/admin",
        headers={"Authorization": "Bearer test-resident-token"},
    )

    assert response.status_code == 403


def test_resident_can_access_resident_route(auth_client):
    response = auth_client.get(
        "/resident",
        headers={"Authorization": "Bearer test-resident-token"},
    )

    assert response.status_code == 200


def test_admin_cannot_access_resident_route(auth_client):
    response = auth_client.get(
        "/resident",
        headers={"Authorization": "Bearer test-admin-token"},
    )

    assert response.status_code == 403


def test_invalid_token_is_rejected(auth_client):
    response = auth_client.get(
        "/whoami",
        headers={"Authorization": "Bearer wrong-token"},
    )

    assert response.status_code == 401


def test_missing_token_is_rejected(auth_client):
    response = auth_client.get("/whoami")

    assert response.status_code == 401


@pytest.mark.parametrize(
    "authorization",
    [
        "Basic some-token",
        "InvalidFormat",
        "Bearer",
    ],
)
def test_malformed_authorization_header_is_rejected(
    auth_client, authorization
):
    response = auth_client.get(
        "/whoami",
        headers={"Authorization": authorization},
    )

    assert response.status_code == 401
