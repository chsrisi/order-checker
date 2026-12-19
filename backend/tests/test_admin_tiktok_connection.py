"""Dev → Marketplaces, TikTok Shop / Tokopedia: the console's connect (scripts.tiktok_connect's
flow): our link with a one-time state, the redirect's code and state back, exchange, audit."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.models import TikTokConnectRequest, User
from src.services import auth_service
from src.services.tiktok.client import TikTokConfig, TikTokError, TikTokNotConfigured
from src.services.tiktok.tokens import DAY

HEADERS = {"X-Config-Token": "t"}
NOW = 1_800_000_000.0


class FakeRedis:
    def __init__(self):
        self.data: dict[str, str] = {"cfg_token:t": "u"}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value

    async def delete(self, key):
        self.data.pop(key, None)


class FakeTokens:
    def __init__(self):
        self.auth = None
        self.connected_with = None
        self.error = None

    async def load(self):
        return self.auth

    async def connect(self, client, code, shop_id=None):
        if self.error:
            raise self.error
        self.connected_with = (code, shop_id)
        self.auth = SimpleNamespace(
            shop_id="7000",
            shop_name="Toko",
            shop_region="ID",
            access_expires_at=NOW + 7 * DAY,
            authorization_days_left=lambda now: 90.0,
        )
        return self.auth


@pytest.fixture
def env(monkeypatch):
    from src.main import app
    from src.routers import admin_tiktok

    redis, tokens, audits = FakeRedis(), FakeTokens(), []
    monkeypatch.setattr(admin_tiktok, "redis_mgr", redis)
    monkeypatch.setattr(admin_tiktok.tiktok_sync, "app_tokens", lambda: tokens)
    monkeypatch.setattr(admin_tiktok.tiktok_sync, "app_client", lambda: object())
    monkeypatch.setattr(admin_tiktok.time, "time", lambda: NOW)
    monkeypatch.setattr(
        admin_tiktok.TikTokConfig,
        "load",
        classmethod(lambda cls: TikTokConfig(app_key="k", app_secret="s", service_id="svc")),
    )
    monkeypatch.setattr(admin_tiktok.queries, "record_audit", lambda *a, **k: audits.append((a, k)))

    def login(scope="dev"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="u", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield SimpleNamespace(login=login, redis=redis, tokens=tokens, audits=audits, mod=admin_tiktok)
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def _link(client) -> str:
    response = client.post("/admin/tiktok-connection/auth-link", headers=HEADERS)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["expires_in"] == 1800
    assert "service_id=svc" in body["url"]
    return body["url"].split("state=")[1]


def test_admins_cannot_see_or_connect(env):
    client = env.login("admin")
    assert client.get("/admin/tiktok-connection").status_code == 403
    assert client.post("/admin/tiktok-connection/auth-link", headers=HEADERS).status_code == 403
    assert (
        client.post(
            "/admin/tiktok-connection/connect", json={"code": "c"}, headers=HEADERS
        ).status_code
        == 403
    )


def test_status_without_a_connection_and_without_secrets(env):
    body = env.login().get("/admin/tiktok-connection").json()
    assert body == {
        "configured": True,
        "service_id_set": True,
        "connected": False,
        "shop_id": None,
        "shop_name": None,
        "shop_region": None,
        "access_days_left": None,
        "authorization_days_left": None,
    }


def test_the_whole_flow_with_a_pasted_address(env):
    client = env.login()
    state = _link(client)
    address = f"https://partner.example/redirect?code=SECRETCODE&state={state}"
    response = client.post(
        "/admin/tiktok-connection/connect", json={"address": address}, headers=HEADERS
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["connected"], body["shop_name"], body["authorization_days_left"]) == (
        True,
        "Toko",
        90.0,
    )
    assert body["access_days_left"] == 7.0
    assert env.tokens.connected_with == ("SECRETCODE", None)
    assert env.audits == [(("u", "tiktok.connect"), {"inputs": {"shop_id": "7000"}})]
    assert "SECRETCODE" not in repr(env.audits) and "token" not in response.text.lower()
    # the state is used once
    again = client.post(
        "/admin/tiktok-connection/connect", json={"address": address}, headers=HEADERS
    )
    assert (again.status_code, again.json()["code"]) == (400, "tiktok_state_mismatch")


def test_code_and_state_as_fields_too_the_page_reads_them_from_its_address(env):
    client = env.login()
    state = _link(client)
    response = client.post(
        "/admin/tiktok-connection/connect",
        json={"code": "C2", "state": state, "shop_id": "7000"},
        headers=HEADERS,
    )
    assert response.status_code == 200
    assert env.tokens.connected_with == ("C2", "7000")


def test_a_state_from_another_account_or_none_is_refused(env):
    client = env.login()
    env.redis.data["tiktok_auth_state:theirs"] = "someone-else"
    for body in (
        {"code": "c", "state": "theirs"},
        {"code": "c"},
        {"code": "c", "state": "unknown"},
    ):
        response = client.post("/admin/tiktok-connection/connect", json=body, headers=HEADERS)
        assert (response.status_code, response.json()["code"]) == (400, "tiktok_state_mismatch")
    assert env.tokens.connected_with is None


def test_a_development_shop_skips_the_state(env):
    response = env.login().post(
        "/admin/tiktok-connection/connect", json={"code": "c", "dev_shop": True}, headers=HEADERS
    )
    assert response.status_code == 200


def test_no_code_in_the_address(env):
    response = env.login().post(
        "/admin/tiktok-connection/connect",
        json={"address": "https://x.example/?state=s"},
        headers=HEADERS,
    )
    assert (response.status_code, response.json()["code"]) == (400, "tiktok_code_missing")


def test_a_refused_connect_is_audited_and_coded(env):
    client = env.login()
    state = _link(client)
    env.tokens.error = TikTokError("the code is used", code=36004004)
    response = client.post(
        "/admin/tiktok-connection/connect", json={"code": "c", "state": state}, headers=HEADERS
    )
    assert (response.status_code, response.json()["code"]) == (400, "tiktok_connect_failed")
    assert env.audits[0][1] == {"inputs": None, "ok": False, "result": "36004004"}


def test_everything_but_the_status_needs_the_unlock(env):
    client = env.login()
    env.redis.data.pop("cfg_token:t")
    assert client.post("/admin/tiktok-connection/auth-link", headers=HEADERS).status_code == 401
    assert (
        client.post(
            "/admin/tiktok-connection/connect", json={"code": "c"}, headers=HEADERS
        ).status_code
        == 401
    )
    assert client.get("/admin/tiktok-connection").status_code == 200


def test_not_configured_and_no_service_id(env, monkeypatch):
    client = env.login()

    def missing(cls):
        raise TikTokNotConfigured("missing")

    monkeypatch.setattr(env.mod.TikTokConfig, "load", classmethod(missing))
    response = client.post("/admin/tiktok-connection/auth-link", headers=HEADERS)
    assert (response.status_code, response.json()["code"]) == (503, "tiktok_not_configured")
    assert client.get("/admin/tiktok-connection").json()["configured"] is False

    monkeypatch.setattr(
        env.mod.TikTokConfig,
        "load",
        classmethod(lambda cls: TikTokConfig(app_key="k", app_secret="s")),
    )
    response = client.post("/admin/tiktok-connection/auth-link", headers=HEADERS)
    assert (response.status_code, response.json()["code"]) == (409, "tiktok_service_id_missing")


def test_code_and_state_parsing():
    from src.routers.admin_tiktok import code_and_state

    assert code_and_state(TikTokConnectRequest(address=" https://a/?code=X&state=Y ")) == ("X", "Y")
    assert code_and_state(TikTokConnectRequest(code=" X ", state="")) == ("X", None)
