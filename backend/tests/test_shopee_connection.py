"""Dev → Marketplaces, Shopee: the connection status beside TikTok's. GetShopInfo gives the shop
and when the authorization ends; the server notes when each token pair was issued (access 4 h,
refresh 30 days). A status read never refreshes a token; never a token in the answer."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from fake_redis import FakeRedis
from src.exceptions import CodedHTTPException
from src.models import ShopeeShopInfo, User
from src.services import auth_service, shopee_service, shopee_shop
from src.services.managers import token_mgr

NOW = 1_800_000_000.0
DAY = 86400
CONFIG = {
    "SHOPEE_URL": "https://shopee.test",
    "PARTNER_ID": "1",
    "PARTNER_KEY": "k",
    "SHOP_ID": "77",
}
INFO = {
    "error": "",
    "message": "",
    "request_id": "r",
    "auth_time": int(NOW - 10 * DAY),
    "expire_time": int(NOW + 300 * DAY),
    "shop_name": "Toko Shopee",
    "region": "ID",
    "status": "NORMAL",
}


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(token_mgr, "redis", fake)
    return fake


# --- the token manager notes when a pair was issued ---


@pytest.mark.asyncio
async def test_issued_times_are_noted_and_forgotten(redis):
    assert await token_mgr.issued() == (None, None)
    await token_mgr.note_issued(14400, NOW)
    assert await token_mgr.issued() == (NOW + 14400, NOW)
    await token_mgr.note_issued(None, NOW + 5)  # no expire_in: the access expiry is unknown
    assert await token_mgr.issued() == (None, NOW + 5)
    await token_mgr.forget_issued()
    assert await token_mgr.issued() == (None, None)


@pytest.mark.asyncio
async def test_a_refresh_notes_the_new_pair(redis, monkeypatch):
    from test_shopee_ip import Response, Session

    monkeypatch.setattr(shopee_service, "get_config_value", lambda key, default=None: "1")
    monkeypatch.setattr(shopee_service.token_mgr, "set_token", AsyncMock())
    monkeypatch.setattr(shopee_service.token_mgr, "get_token", AsyncMock(return_value="RT"))
    monkeypatch.setattr(shopee_service.shopee_ip, "note_response", AsyncMock())
    monkeypatch.setattr(shopee_service.time, "time", lambda: NOW)
    monkeypatch.setattr(
        shopee_service.shopee_client_session,
        "session",
        Session(
            Response(
                {"access_token": "A", "refresh_token": "R", "expire_in": 14400, "request_id": "r"}
            )
        ),
    )
    assert await shopee_service.refresh_shopee_token() == ("A", "R")
    assert await token_mgr.issued() == (NOW + 14400, NOW)


# --- GetShopInfo, read-only and cached ---


@pytest.mark.asyncio
async def test_shop_info_is_read_once_then_cached(redis, monkeypatch):
    request = AsyncMock(return_value=ShopeeShopInfo.model_validate(INFO))
    monkeypatch.setattr(shopee_shop.shopee_service, "shopee_request", request)
    first = await shopee_shop.shop_info()
    second = await shopee_shop.shop_info()
    assert (
        first
        and second
        and second.shop_name == "Toko Shopee"
        and second.expire_time == INFO["expire_time"]
    )
    request.assert_awaited_once()
    # read-only: no refresh on an expired token, no waiting on rate limits
    assert request.await_args.kwargs == {
        "model": ShopeeShopInfo,
        "retry_on_expiry": False,
        "max_429_retries": 0,
    }
    await token_mgr.drop_shop_info()
    await shopee_shop.shop_info()
    assert request.await_count == 2


@pytest.mark.parametrize(
    "outcome",
    [
        None,
        ShopeeShopInfo(error="invalid_access_token", request_id="r"),
        CodedHTTPException(status_code=503, detail="x", code="shopee_reauth_required"),
    ],
)
@pytest.mark.asyncio
async def test_shop_info_unknown_when_shopee_cannot_answer(redis, monkeypatch, outcome):
    request = (
        AsyncMock(side_effect=outcome)
        if isinstance(outcome, Exception)
        else AsyncMock(return_value=outcome)
    )
    monkeypatch.setattr(shopee_shop.shopee_service, "shopee_request", request)
    assert await shopee_shop.shop_info() is None
    assert token_mgr.SHOP_INFO_KEY not in redis.values  # nothing cached: asked again next time


# --- GET /admin/shopee-connection ---


@pytest.fixture
def env(redis, monkeypatch):
    from src.main import app
    from src.routers import admin_shopee

    tokens = {"ACCESS_TOKEN": "AT", "REFRESH_TOKEN": "RT"}
    fatal = SimpleNamespace(value=False)
    monkeypatch.setattr(
        admin_shopee.shopee_auth, "get_config_value", lambda k, d=None: CONFIG.get(k, d)
    )
    monkeypatch.setattr(admin_shopee, "get_config_value", lambda k, d=None: CONFIG.get(k, d))
    monkeypatch.setattr(token_mgr, "get_token", AsyncMock(side_effect=lambda key: tokens.get(key)))
    monkeypatch.setattr(admin_shopee.cache_mgr, "is_token_fatal", lambda: fatal.value)
    monkeypatch.setattr(admin_shopee.time, "time", lambda: NOW)
    info = AsyncMock(return_value=ShopeeShopInfo.model_validate(INFO))
    monkeypatch.setattr(admin_shopee.shopee_shop, "shop_info", info)

    def login(scope="dev"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="u", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield SimpleNamespace(login=login, tokens=tokens, fatal=fatal, info=info)
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_connected_shows_the_shop_and_what_is_left_never_a_token(env):
    import asyncio

    asyncio.run(token_mgr.note_issued(14400, NOW - 3600))  # issued an hour ago
    body = env.login().get("/admin/shopee-connection").json()
    assert body == {
        "configured": True,
        "connected": True,
        "reauth_required": False,
        "shop_id": "77",
        "shop_name": "Toko Shopee",
        "shop_region": "ID",
        "authorization_days_left": 300.0,
        "refresh_days_left": round((30 * DAY - 3600) / DAY, 2),
        "access_days_left": round(3 * 3600 / DAY, 2),
    }
    assert "AT" not in str(body) and "RT" not in str(body)


def test_tokens_saved_by_hand_have_no_known_age(env):
    body = env.login().get("/admin/shopee-connection").json()
    assert body["connected"] is True
    assert body["refresh_days_left"] is None and body["access_days_left"] is None
    assert body["shop_name"] == "Toko Shopee"


def test_not_connected_and_reauth_ask_shopee_nothing(env):
    env.tokens.clear()
    body = env.login().get("/admin/shopee-connection").json()
    assert body["connected"] is False and body["shop_name"] is None
    env.tokens.update({"ACCESS_TOKEN": "AT", "REFRESH_TOKEN": "RT"})
    env.fatal.value = True
    body = env.login().get("/admin/shopee-connection").json()
    assert body["reauth_required"] is True and body["shop_name"] is None
    env.info.assert_not_awaited()


def test_the_status_is_for_devs_only(env):
    assert env.login("admin").get("/admin/shopee-connection").status_code == 403
    assert env.login("dev").get("/admin/shopee-connection").status_code == 200
