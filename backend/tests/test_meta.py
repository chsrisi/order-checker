"""T4.7: GET /meta is public and carries only non-sensitive fields."""

from fastapi.testclient import TestClient

from src import config
from src.main import app


def test_meta_is_public_and_minimal(monkeypatch):
    monkeypatch.setenv("STOCK_LOCATION_MODE", "single")
    body = TestClient(app).get("/meta").json()  # no Authorization header
    assert set(body) == {
        "server_version",
        "api_version",
        "client_contract",
        "app_env",
        "stock_location_mode",
        "features",
        "order_day_cutoff",
    }
    assert body["server_version"] == config.SERVER_VERSION == config.PROJECT_VERSION
    assert body["api_version"] == body["server_version"]  # permanent alias (V1_CLEANUP_DELTA Q8)
    assert body["client_contract"] == {"min": 2, "max": 2}
    assert body["app_env"] == "development"
    assert body["stock_location_mode"] == "single"
    assert all(isinstance(v, bool) for v in body["features"].values())
    assert body["order_day_cutoff"] == "17:00"  # T19.3: the default cut-off


def test_meta_leaks_no_configuration_values():
    text = TestClient(app).get("/meta").text.lower()
    for needle in ("postgres", "redis", "password", "secret", "token", "http://", "https://"):
        assert needle not in text
