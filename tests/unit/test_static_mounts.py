"""Static file mounts: the app must start without the optional frontend/assets.

Git does not track empty directories, so a fresh clone (as on Render) has no
frontend/assets. The lifespan (database, seeding, simulation) is not started:
TestClient is used without a context manager.
"""
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as main

REAL_FRONTEND = Path(main.__file__).resolve().parent.parent / "frontend"


@pytest.fixture
def frontend_copy(tmp_path, monkeypatch):
    """A copy of the committed frontend layout (pages, css, js) without assets/."""
    target = tmp_path / "frontend"
    shutil.copytree(REAL_FRONTEND / "css", target / "css")
    shutil.copytree(REAL_FRONTEND / "js", target / "js")
    for page in REAL_FRONTEND.glob("*.html"):
        shutil.copy2(page, target / page.name)
    shutil.copy2(REAL_FRONTEND / "sw.js", target / "sw.js")
    assert not (target / "assets").exists()
    monkeypatch.setattr(main, "FRONTEND_DIR", target)
    return target


def _mount_paths(app):
    return {getattr(route, "path", None) for route in app.routes}


def test_app_starts_without_assets_directory(frontend_copy):
    app = main.create_app()   # used to raise RuntimeError: Directory ... does not exist
    paths = _mount_paths(app)

    assert "/css" in paths and "/js" in paths
    assert "/assets" not in paths

    client = TestClient(app)
    assert client.get("/css/style.css").status_code == 200
    assert client.get("/js/auth.js").status_code == 200
    assert client.get("/sw.js").status_code == 200
    assert client.get("/").status_code == 200
    assert client.get("/assets/logo.png").status_code == 404


def test_assets_mounted_when_directory_exists(frontend_copy):
    (frontend_copy / "assets").mkdir()
    (frontend_copy / "assets" / "logo.svg").write_text("<svg/>", encoding="utf-8")

    app = main.create_app()
    assert "/assets" in _mount_paths(app)

    client = TestClient(app)
    response = client.get("/assets/logo.svg")
    assert response.status_code == 200
    assert response.text == "<svg/>"
    assert client.get("/css/style.css").status_code == 200
