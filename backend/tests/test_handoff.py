"""T24.2: the login handoff to routers, console side (UNIFIED_LOGIN_SPEC F5, P-334, P-336)."""

from __future__ import annotations

import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from fake_redis import FakeRedis
from src.models import User
from src.services import auth_service, handoff_service
from src.services.auth_service import Principal

URL = "https://routers.example"


@pytest.fixture
def redis(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(handoff_service, "redis_mgr", r)
    return r


@pytest.fixture
def settings(monkeypatch):
    values = {"ROUTERS_CONSOLE_URL": URL}
    monkeypatch.setattr(
        handoff_service, "get_config_value", lambda key, default=None: values.get(key, default)
    )
    return values


@pytest.fixture
def as_role(redis, settings):
    from src.main import app

    def login(scope, username="boss", sid="sid-1"):
        user = User(username=username, password_hash="x", scope=scope)
        app.dependency_overrides[auth_service.get_current_principal] = lambda: Principal(
            user=user, sid=sid
        )
        app.dependency_overrides[auth_service.get_current_user] = lambda: user
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_principal, None)
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def _stored(redis, code):
    return json.loads(redis.values["sso_code:" + hashlib.sha256(code.encode()).hexdigest()])


@pytest.mark.parametrize("role", ["admin", "dev"])
def test_admin_and_dev_get_a_code(as_role, redis, role):
    response = as_role(role).post("/auth/handoff")
    assert response.status_code == 200
    body = response.json()
    assert body["expires_in"] == 60
    assert body["url"] == f"{URL}/sso"
    assert len(body["code"]) >= 40
    stored = _stored(redis, body["code"])
    assert stored["username"] == "boss" and stored["sid"] == "sid-1"
    assert stored["aud"] == handoff_service.ROUTERS_AUDIENCE
    key = "sso_code:" + hashlib.sha256(body["code"].encode()).hexdigest()
    assert redis.expiry[key] - redis.now() == pytest.approx(60, abs=1)
    assert body["code"] not in "".join(redis.values)  # stored under its hash only


def test_codes_expire_after_60_seconds(as_role, redis):
    code = as_role("admin").post("/auth/handoff").json()["code"]
    redis.advance(61)
    import asyncio

    key = "sso_code:" + hashlib.sha256(code.encode()).hexdigest()
    assert asyncio.run(redis.get(key)) is None


def test_a_client_is_refused(as_role, redis):
    response = as_role("client").post("/auth/handoff")
    assert response.status_code == 403
    assert response.json()["code"] == "routers_not_allowed"
    assert redis.values == {}
    assert as_role("client").get("/auth/handoff").json() == {"available": False}


def test_available_needs_the_permission_and_the_url(as_role, settings):
    assert as_role("admin").get("/auth/handoff").json() == {"available": True}
    settings["ROUTERS_CONSOLE_URL"] = ""
    assert as_role("admin").get("/auth/handoff").json() == {"available": False}
    response = as_role("admin").post("/auth/handoff")
    assert response.status_code == 503
    assert response.json()["code"] == "handoff_unavailable"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("https://routers.example/", "https://routers.example"),
        ("http://192.0.2.10:8090", "http://192.0.2.10:8090"),
        ("javascript:alert(1)", None),
        ("routers.example", None),
        ("   ", None),
    ],
)
def test_console_url_must_be_http(settings, raw, expected):
    settings["ROUTERS_CONSOLE_URL"] = raw
    assert handoff_service.routers_console_url() == expected


def test_rate_limit_per_user(as_role, redis):
    client = as_role("admin")
    for _ in range(handoff_service.HANDOFF_RATE_LIMIT):
        assert client.post("/auth/handoff").status_code == 200
    response = client.post("/auth/handoff")
    assert response.status_code == 429
    assert response.json()["code"] == "handoff_rate_limited"
    assert as_role("admin", username="other").post("/auth/handoff").status_code == 200
    redis.advance(61)
    assert client.post("/auth/handoff").status_code == 200


def test_redis_down_is_503(as_role, redis):
    redis.broken = True
    response = as_role("admin").post("/auth/handoff")
    assert response.status_code == 503
    assert response.json()["code"] == "handoff_unavailable"


def test_needs_a_login():
    from src.main import app

    assert TestClient(app).post("/auth/handoff").status_code in (401, 403)
    assert TestClient(app).get("/auth/handoff").status_code in (401, 403)
