"""T13.6 (P-87, P-88): GET /v2/layout with its ETag, the map flag, POST /v2/events."""

import json
import logging
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src import config
from src.models import User
from src.services import auth_service, layout_service
from src.services.auth_service import Principal

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "warehouse-layout"
V2 = {"X-Client-Version": "1"}


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    for name in (layout_service.LAYOUT_FILE, layout_service.CLUSTERS_FILE):
        shutil.copy(TOOLS / name, tmp_path / name)
    monkeypatch.setattr(config, "WAREHOUSE_DATA_DIR", str(tmp_path))
    layout_service.reset_cache()
    yield tmp_path
    layout_service.reset_cache()


@pytest.fixture
def client(monkeypatch):
    from src.main import app

    monkeypatch.setattr(config, "CLIENT_RELEASES_DIR", "/nonexistent")  # no minimum version

    def login(scope="client"):
        user = User(username="eko", password_hash="x", scope=scope)
        app.dependency_overrides[auth_service.get_current_principal] = lambda: Principal(
            user, "sid-1"
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_principal, None)


def test_the_layout_is_served_merged_with_an_etag(data_dir, client):
    r = client().get("/v2/layout")  # no X-Client-Version needed
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == 2
    regions = {g["id"]: g for f in body["floors"] for g in f["regions"]}
    assert regions["L1-rak"]["locations"] == ["101"]
    assert regions["L2-203"]["label"] == "L2 Cluster 1"
    etag = r.headers["ETag"]
    assert etag.startswith('"') and r.headers["Cache-Control"] == "no-cache"

    again = client().get("/v2/layout", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.headers["ETag"] == etag and again.content == b""
    assert client("admin").get("/v2/layout", headers={"If-None-Match": '"old"'}).status_code == 200


def test_a_changed_file_gives_a_new_etag(data_dir, client):
    first = client().get("/v2/layout").headers["ETag"]
    path = data_dir / layout_service.CLUSTERS_FILE
    clusters = json.loads(path.read_text())
    clusters["clusters"]["L2-203"]["label"] = "L2 Rak depan"
    path.write_text(json.dumps(clusters))
    r = client().get("/v2/layout", headers={"If-None-Match": first})
    assert r.status_code == 200 and r.headers["ETag"] != first
    regions = {g["id"]: g for f in r.json()["floors"] for g in f["regions"]}
    assert regions["L2-203"]["label"] == "L2 Rak depan"


def test_an_invalid_pair_is_never_served(data_dir, client, caplog):
    assert client().get("/v2/layout").status_code == 200
    path = data_dir / layout_service.CLUSTERS_FILE
    clusters = json.loads(path.read_text())
    clusters["clusters"]["L2-204"]["locations"] = ["203"]
    path.write_text(json.dumps(clusters, indent=1))
    with caplog.at_level(logging.ERROR):
        r = client().get("/v2/layout")
    assert r.status_code == 503 and r.json()["code"] == "layout_invalid"
    assert "location '203' also in" in caplog.text

    path.write_text("{not json")
    assert client().get("/v2/layout").status_code == 503


def test_no_layout_is_404(tmp_path, monkeypatch, client):
    monkeypatch.setattr(config, "WAREHOUSE_DATA_DIR", str(tmp_path))
    layout_service.reset_cache()
    r = client().get("/v2/layout")
    assert r.status_code == 404 and r.json()["code"] == "layout_missing"


def test_the_layout_needs_a_login():
    from src.main import app

    assert TestClient(app).get("/v2/layout").status_code in (401, 403)


def test_the_map_flag_is_in_meta(monkeypatch):
    from src.main import app

    monkeypatch.delenv("WAREHOUSE_MAP", raising=False)
    assert TestClient(app).get("/meta").json()["features"]["warehouse_map"] is False
    monkeypatch.setenv("WAREHOUSE_MAP", "true")
    assert TestClient(app).get("/v2/meta").json()["features"]["warehouse_map"] is True


def test_events_are_logged_and_checked(client, caplog):
    with caplog.at_level(logging.INFO, logger="backend.routers.v2.layout"):
        r = client().post(
            "/v2/events",
            json={"name": "finder_tray_opened", "props": {"on_map": True, "sku": "SKU-1"}},
            headers=V2,
        )
    assert r.status_code == 200 and r.json() == {"recorded": True}
    line = next(m for m in caplog.messages if m.startswith("client_event "))
    assert json.loads(line.removeprefix("client_event ")) == {
        "name": "finder_tray_opened",
        "props": {"on_map": True, "sku": "SKU-1"},
        "sid": "sid-1",
        "user": "eko",
    }
    bad = [
        {"name": "anything_else"},
        {"name": "bin_lookup", "props": {f"k{i}": i for i in range(9)}},
        {"name": "bin_lookup", "props": {"nested": {"a": 1}}},
        {"name": "bin_lookup", "props": {"long": "x" * 101}},
    ]
    for body in bad:
        assert client().post("/v2/events", json=body, headers=V2).status_code == 422, body
    assert client().post("/v2/events", json={"name": "bin_lookup"}).status_code == 400  # gated
