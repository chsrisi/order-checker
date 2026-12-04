"""T11.1: the server's IP as Shopee last saw it (DEV_SCOPE_DELTA rounds 1-2, P-44 to P-46)."""

import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.models import User, WSMessageType
from src.services import auth_service, shopee_ip, shopee_service

from fake_redis import FakeRedis

REFUSED = "error_ip: your ip 203.0.113.7 is not in the ip whitelist of this partner"


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(shopee_ip, "redis_mgr", fake)
    monkeypatch.setattr(shopee_ip.conn_mgr, "broadcast", AsyncMock())
    return fake


def frames():
    return [c.kwargs["data"][0] for c in shopee_ip.conn_mgr.broadcast.await_args_list]


def test_ip_from_message():
    assert shopee_ip.ip_from_message(REFUSED) == "203.0.113.7"
    assert shopee_ip.ip_from_message("ip 2001:db8:0:0:0:0:0:1 refused") == "2001:db8:0:0:0:0:0:1"
    assert shopee_ip.ip_from_message("no ip here") == "unknown"
    assert shopee_ip.ip_from_message(None) == "unknown"


@pytest.mark.asyncio
async def test_never_refused_is_all_null(redis):
    assert await shopee_ip.status() == {"ip": None, "undeclared_since": None, "last_seen_at": None}


@pytest.mark.asyncio
async def test_an_ip_stored_before_t11_1_still_shows(redis):
    redis.values["shopee:current_ip"] = "198.51.100.1"
    assert (await shopee_ip.status())["ip"] == "198.51.100.1"


@pytest.mark.asyncio
async def test_a_refusal_sets_the_warning_and_tells_admins_once(redis):
    await shopee_ip.note_response("source_ip_undeclared", REFUSED)
    first = await shopee_ip.status()
    assert first["ip"] == "203.0.113.7"
    assert first["undeclared_since"] is not None
    assert redis.values["shopee:current_ip"] == "203.0.113.7"  # the unlocked token view

    await shopee_ip.note_response("source_ip_undeclared", REFUSED)
    second = await shopee_ip.status()
    assert second["undeclared_since"] == first["undeclared_since"]  # same run
    assert second["last_seen_at"] >= first["last_seen_at"]

    assert len(frames()) == 1  # on a change only, never per call
    call = shopee_ip.conn_mgr.broadcast.await_args
    assert call.args == (WSMessageType.SHOPEE_IP,)
    assert call.kwargs["scope"] == "admin"


@pytest.mark.asyncio
async def test_a_new_ip_during_a_run_is_a_change(redis):
    await shopee_ip.note_response("source_ip_undeclared", REFUSED)
    await shopee_ip.note_response("source_ip_undeclared", "your ip 203.0.113.8 is not allowed")
    assert [f["ip"] for f in frames()] == ["203.0.113.7", "203.0.113.8"]


@pytest.mark.parametrize("error", [None, "invalid_access_token", "request_limit_exceeded"])
@pytest.mark.asyncio
async def test_any_other_answer_clears_the_warning(redis, error):
    """P-45: a token or rate-limit error also proves the IP passed."""
    await shopee_ip.note_response("source_ip_undeclared", REFUSED)
    await shopee_ip.note_response(error, None)
    after = await shopee_ip.status()
    assert after["undeclared_since"] is None
    assert after["ip"] == "203.0.113.7"  # kept as "last seen"
    assert frames()[-1]["undeclared_since"] is None
    assert len(frames()) == 2


@pytest.mark.asyncio
async def test_ordinary_answers_do_nothing(redis):
    await shopee_ip.note_response(None, None)
    assert shopee_ip.conn_mgr.broadcast.await_count == 0
    assert "shopee:ip_status" not in redis.values


@pytest.mark.asyncio
async def test_redis_down_never_breaks_the_call(redis):
    redis.broken = True
    await shopee_ip.note_response("source_ip_undeclared", REFUSED)  # no exception


@pytest.mark.asyncio
async def test_a_corrupt_value_reads_as_empty(redis):
    redis.values["shopee:ip_status"] = "{not json"
    assert (await shopee_ip.status())["undeclared_since"] is None


# --- Both places where a Shopee answer is parsed (P-45) ---


class Response:
    def __init__(self, body, status=200):
        self.body, self.status = body, status

    async def json(self):
        return self.body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class Session:
    def __init__(self, *responses):
        self.responses = list(responses)

    def get(self, url, params=None, headers=None):
        return self.responses.pop(0)

    def post(self, url, params=None, json=None, headers=None):
        return self.responses.pop(0)


@pytest.fixture
def shopee(monkeypatch, redis):
    monkeypatch.setattr(shopee_service, "get_config_value", lambda key, default=None: "1")
    monkeypatch.setattr(shopee_service.token_mgr, "get_token", AsyncMock(return_value="AT"))
    monkeypatch.setattr(shopee_service.token_mgr, "set_token", AsyncMock())

    def use(*responses):
        monkeypatch.setattr(shopee_service.shopee_client_session, "session", Session(*responses))

    return use


@pytest.mark.asyncio
async def test_shopee_request_reports_a_refusal_then_a_success(shopee):
    shopee(Response({"error": "source_ip_undeclared", "message": REFUSED, "request_id": "r"}))
    ret = await shopee_service.shopee_request("/api/v2/order/get_order_list", {}, None, "GET")
    assert ret is not None and ret.error == "source_ip_undeclared"
    assert (await shopee_ip.status())["undeclared_since"] is not None

    shopee(Response({"error": "", "message": "", "request_id": "r"}))
    await shopee_service.shopee_request("/api/v2/order/get_order_list", {}, None, "GET")
    assert (await shopee_ip.status())["undeclared_since"] is None


@pytest.mark.asyncio
async def test_a_refusal_without_a_message_still_counts(shopee):
    shopee(Response({"error": "source_ip_undeclared", "request_id": "r"}))
    await shopee_service.shopee_request("/api/v2/order/get_order_list", {}, None, "GET")
    assert (await shopee_ip.status())["ip"] == "unknown"


@pytest.mark.asyncio
async def test_a_gateway_429_says_nothing_either_way(shopee):
    await shopee_ip.note_response("source_ip_undeclared", REFUSED)
    shopee(Response({}, status=429))
    await shopee_service.shopee_request(
        "/api/v2/order/get_order_list", {}, None, "GET", max_429_retries=0
    )
    assert (await shopee_ip.status())["undeclared_since"] is not None


@pytest.mark.asyncio
async def test_the_token_refresh_reports_a_refusal(shopee):
    shopee(Response({"error": "source_ip_undeclared", "message": REFUSED, "request_id": "r"}))
    assert await shopee_service.refresh_shopee_token() == (None, None)
    assert (await shopee_ip.status())["ip"] == "203.0.113.7"


# --- GET /admin/shopee-config/ip ---


@pytest.fixture
def as_scope(redis):
    from src.main import app

    def login(scope):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="u", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_admins_read_the_ip_without_unlocking(as_scope, redis):
    redis.values["shopee:ip_status"] = json.dumps(
        {"ip": "203.0.113.7", "undeclared_since": "2026-12-04T01:00:00Z", "last_seen_at": "x"}
    )
    response = as_scope("admin").get("/admin/shopee-config/ip")
    assert response.status_code == 200
    assert response.json() == {
        "ip": "203.0.113.7",
        "undeclared_since": "2026-12-04T01:00:00Z",
        "last_seen_at": "x",
    }


def test_operators_cannot_read_the_ip(as_scope):
    assert as_scope("client").get("/admin/shopee-config/ip").status_code == 403
