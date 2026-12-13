"""T11.4: Shopee tokens are dev-only; the authorization-code exchange (DEV_SCOPE_DELTA DQ5-DQ6)."""

import hashlib
import hmac
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from src.exceptions import DomainException
from src.models import User
from src.services import auth_service, shopee_auth

CONFIG = {
    "SHOPEE_URL": "https://shopee.test/",
    "PARTNER_ID": "1001",
    "PARTNER_KEY": "key",
    "SHOP_ID": "77",
}
TOKENS = {
    "access_token": "AT-new",
    "refresh_token": "RT-new",
    "expire_in": 14400,
    "request_id": "r",
}


@pytest.fixture
def shopee(monkeypatch):
    monkeypatch.setattr(shopee_auth, "get_config_value", lambda k, d=None: CONFIG.get(k, d))
    monkeypatch.setattr(shopee_auth.token_mgr, "set_token", AsyncMock())
    for name in ("note_issued", "forget_issued", "drop_shop_info"):
        monkeypatch.setattr(shopee_auth.token_mgr, name, AsyncMock())
    monkeypatch.setattr(shopee_auth.shopee_ip, "note_response", AsyncMock())
    fatal = []
    monkeypatch.setattr(shopee_auth.cache_mgr, "set_token_fatal", lambda v=True: fatal.append(v))
    monkeypatch.setattr(shopee_auth.cache_mgr, "invalidate", lambda: fatal.append("invalidated"))
    return fatal


class Session:
    def __init__(self, body=None, error=None):
        self.body, self.error, self.calls = body, error, []

    def post(self, url, json=None, headers=None):
        self.calls.append((url, json))
        if self.error:
            raise self.error
        body = self.body

        class Response:
            async def json(self):
                return body

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

        return Response()


def legacy_sign(partner_id, path, timest, key):
    """``docs/archive/legacy/shopee_get_token.py``'s formula."""
    return hmac.new(
        key.encode(), f"{partner_id}{path}{timest}".encode(), hashlib.sha256
    ).hexdigest()


def test_sign_matches_the_legacy_script():
    assert shopee_auth.sign("key", 1001, "/api/v2/auth/token/get", 1700000000) == legacy_sign(
        1001, "/api/v2/auth/token/get", 1700000000, "key"
    )


def test_auth_link_is_signed_for_auth_partner(shopee):
    url = urlparse(shopee_auth.auth_link("https://ops.example/console/dev/shopee", now=1700000000))
    assert (url.scheme, url.netloc, url.path) == (
        "https",
        "shopee.test",
        "/api/v2/shop/auth_partner",
    )
    query = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert query == {
        "partner_id": "1001",
        "timestamp": "1700000000",
        "sign": legacy_sign(1001, "/api/v2/shop/auth_partner", 1700000000, "key"),
        "redirect": "https://ops.example/console/dev/shopee",
    }


@pytest.mark.asyncio
async def test_a_good_code_stores_the_pair_and_clears_a_stopped_sync(shopee):
    session = Session(TOKENS)
    await shopee_auth.exchange_code("CODE1", session=session)
    url, body = session.calls[0]
    assert url.startswith("https://shopee.test/api/v2/auth/token/get?partner_id=1001&timestamp=")
    assert body == {"code": "CODE1", "shop_id": 77, "partner_id": 1001}
    calls = [c.args for c in shopee_auth.token_mgr.set_token.await_args_list]
    assert calls == [("ACCESS_TOKEN", "AT-new"), ("REFRESH_TOKEN", "RT-new")]
    # Dev → Marketplaces: when the pair was issued; the shop is read again (new authorization)
    assert shopee_auth.token_mgr.note_issued.await_args.args[0] == 14400
    shopee_auth.token_mgr.drop_shop_info.assert_awaited_once()
    assert shopee == [False, "invalidated"]
    shopee_auth.shopee_ip.note_response.assert_awaited_once_with(None, None)


@pytest.mark.asyncio
async def test_another_shop_id_can_be_given(shopee):
    session = Session(TOKENS)
    await shopee_auth.exchange_code("CODE1", shop_id=88, session=session)
    assert session.calls[0][1]["shop_id"] == 88


@pytest.mark.asyncio
async def test_a_refused_code_stores_nothing(shopee):
    session = Session({"error": "error_auth", "message": "invalid code", "request_id": "r"})
    with pytest.raises(DomainException) as exc:
        await shopee_auth.exchange_code("BAD", session=session)
    assert (exc.value.status_code, exc.value.code, exc.value.params) == (
        400,
        "shopee_code_rejected",
        {"error": "error_auth"},
    )
    shopee_auth.token_mgr.set_token.assert_not_awaited()
    assert shopee == []


@pytest.mark.asyncio
async def test_shopee_unreachable_and_not_configured(shopee, monkeypatch):
    with pytest.raises(DomainException) as exc:
        await shopee_auth.exchange_code("C", session=Session(error=OSError("down")))
    assert (exc.value.status_code, exc.value.code) == (502, "shopee_unreachable")

    monkeypatch.setattr(shopee_auth, "get_config_value", lambda k, d=None: None)
    with pytest.raises(DomainException) as exc:
        await shopee_auth.exchange_code("C", session=Session(TOKENS))
    assert (exc.value.status_code, exc.value.code) == (503, "shopee_not_configured")


# --- the endpoints (dev only) ---


@pytest.fixture
def as_role(monkeypatch, shopee):
    from src.main import app
    from src.routers import admin_shopee

    audits = []
    monkeypatch.setattr(admin_shopee.queries, "record_audit", lambda *a, **k: audits.append((a, k)))
    monkeypatch.setattr(admin_shopee.redis_mgr, "get", AsyncMock(return_value="u"))

    def login(scope):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="u", password_hash="x", scope=scope
        )
        return TestClient(app), audits

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_admins_lost_the_tokens_but_keep_the_ip(as_role):
    client, _ = as_role("admin")
    headers = {"X-Config-Token": "t"}
    assert client.post("/admin/shopee-config/unlock", json={"password": "x"}).status_code == 403
    assert client.get("/admin/shopee-config", headers=headers).status_code == 403
    assert (
        client.post(
            "/admin/shopee-config/exchange", json={"code": "C"}, headers=headers
        ).status_code
        == 403
    )
    assert client.get("/admin/dev/shopee/auth-link?redirect=https://x.test/").status_code == 403
    assert client.get("/admin/shopee-config/ip").status_code != 403


def test_dev_exchanges_a_code_and_it_is_audited_without_the_code(as_role, monkeypatch):
    from src.routers import admin_shopee

    exchange = AsyncMock()
    monkeypatch.setattr(admin_shopee.shopee_auth, "exchange_code", exchange)
    client, audits = as_role("dev")
    response = client.post(
        "/admin/shopee-config/exchange",
        json={"code": "SECRETCODE", "shop_id": 88},
        headers={"X-Config-Token": "t"},
    )
    assert response.status_code == 200
    assert exchange.await_args.args[:2] == ("SECRETCODE", 88)
    assert audits == [(("u", "shopee.code_exchange"), {"inputs": {"shop_id": 88}})]
    assert "SECRETCODE" not in repr(audits)


def test_a_refused_exchange_is_audited_and_coded(as_role, monkeypatch):
    from src.routers import admin_shopee

    refused = DomainException(
        status_code=400, detail="no", code="shopee_code_rejected", params={"error": "e"}
    )
    monkeypatch.setattr(admin_shopee.shopee_auth, "exchange_code", AsyncMock(side_effect=refused))
    client, audits = as_role("dev")
    response = client.post(
        "/admin/shopee-config/exchange", json={"code": "C"}, headers={"X-Config-Token": "t"}
    )
    assert (response.status_code, response.json()["code"]) == (400, "shopee_code_rejected")
    assert audits[0][1] == {"inputs": None, "ok": False, "result": "shopee_code_rejected"}


def test_the_exchange_needs_the_unlock(as_role, monkeypatch):
    from src.routers import admin_shopee

    monkeypatch.setattr(admin_shopee.redis_mgr, "get", AsyncMock(return_value=None))
    client, audits = as_role("dev")
    assert (
        client.post(
            "/admin/shopee-config/exchange", json={"code": "C"}, headers={"X-Config-Token": "t"}
        ).status_code
        == 401
    )
    assert audits == []


def test_dev_gets_the_auth_link(as_role):
    client, _ = as_role("dev")
    response = client.get(
        "/admin/dev/shopee/auth-link?redirect=https://ops.example/console/dev/shopee"
    )
    assert response.status_code == 200
    assert response.json()["url"].startswith("https://shopee.test/api/v2/shop/auth_partner?")
    assert client.get("/admin/dev/shopee/auth-link?redirect=javascript:alert(1)").status_code == 422


def test_saving_tokens_is_audited(as_role, monkeypatch):
    from src.routers import admin_shopee

    monkeypatch.setattr(admin_shopee.token_mgr, "set_token", AsyncMock())
    client, audits = as_role("dev")
    response = client.post(
        "/admin/shopee-config",
        json={"access_token": "A", "refresh_token": "R"},
        headers={"X-Config-Token": "t"},
    )
    assert response.status_code == 200
    assert audits == [(("u", "shopee.tokens.save"), {})]
    # tokens by hand: their age is unknown, and the shop is read again
    admin_shopee.token_mgr.forget_issued.assert_awaited_once()
    admin_shopee.token_mgr.drop_shop_info.assert_awaited_once()


# --- scripts.shopee_get_token ---


def test_cli_exchanges_and_audits(monkeypatch):
    from scripts import shopee_get_token as cli

    audits = []
    monkeypatch.setattr(cli.redis_mgr, "initialize", lambda: None)
    monkeypatch.setattr(cli.queries, "record_audit", lambda *a, **k: audits.append((a, k)))
    monkeypatch.setattr(cli.shopee_auth, "exchange_code", AsyncMock())
    assert cli.main(["THECODE"]) == "Shopee tokens saved"
    assert audits == [(("cli", "shopee.code_exchange"), {"inputs": None})]

    refused = DomainException(
        status_code=400, detail="Shopee refused the code", code="shopee_code_rejected"
    )
    monkeypatch.setattr(cli.shopee_auth, "exchange_code", AsyncMock(side_effect=refused))
    with pytest.raises(SystemExit, match="refused"):
        cli.main(["BAD", "--shop-id", "9"])
    assert audits[-1] == (
        ("cli", "shopee.code_exchange"),
        {"inputs": {"shop_id": 9}, "ok": False, "result": "shopee_code_rejected"},
    )
