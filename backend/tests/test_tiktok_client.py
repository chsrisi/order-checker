"""T18.4: the TikTok Shop client (P-273; findings F18, F19)."""

import asyncio
import hashlib
import hmac
import json
import logging
import traceback
from urllib.parse import parse_qs, urlparse

import aiohttp
import pytest

from src.services.tiktok import client as tt
from src.services.tiktok.client import (
    TikTokApiError,
    TikTokCallRefused,
    TikTokClient,
    TikTokConfig,
    TikTokError,
    TikTokNotConfigured,
    sign,
)

SECRET = "app-secret-value"
TOKEN = "access-token-value"
CONFIG = TikTokConfig(
    app_key="key1",
    app_secret=SECRET,
    service_id="svc",
    api_url="https://api.test",
    auth_url="https://auth.test",
)


def ok(data=None):
    return 200, {"code": 0, "message": "Success", "data": data or {}, "request_id": "r0"}


class Response:
    def __init__(self, status, body, headers):
        self.status = status
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.headers = headers

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def read(self):
        return self.body


class Session:
    """Answers in order; each answer is ``(status, body)`` or ``(status, body, headers)``."""

    def __init__(self, *answers, error=None):
        self.answers, self.error, self.sent = list(answers), error, []

    def request(self, method, url, data=None, headers=None, timeout=None):
        self.sent.append({"method": method, "url": url, "data": data, "headers": headers or {}})
        if self.error:
            raise self.error
        status, body, *rest = self.answers.pop(0)
        return Response(status, body, rest[0] if rest else {})


def make(session, sleeps=None):
    async def sleep(seconds):
        (sleeps if sleeps is not None else []).append(seconds)

    return TikTokClient(session, CONFIG, clock=lambda: 1_700_000_000, sleep=sleep)


def query_of(sent):
    return {k: v[0] for k, v in parse_qs(urlparse(sent["url"]).query).items()}


def test_signature_matches_the_documented_example():
    # docs/external/tiktok-shop/sign-your-api-request.md, "Step-by-step breakdown".
    params = {"app_key": "29a39d", "timestamp": 1623812664, "sign": "ignored"}
    assert (
        sign("/authorization/202309/shops", params, "", "e59af819cc")
        == "b596b73e0cc6de07ac26f036364178ab16b0a907af13d43f0a0cd2345f582dc8"
    )


def test_signature_leaves_out_sign_and_access_token_and_covers_the_body():
    params = {"timestamp": 1, "app_key": "k", "shop_cipher": "c", "sign": "x", "access_token": "t"}
    base = "s" + "/p" + "app_keykshop_cipherctimestamp1" + '{"a":1}' + "s"
    expected = hmac.new(b"s", base.encode(), hashlib.sha256).hexdigest()
    assert sign("/p", params, '{"a":1}', "s") == expected


def test_a_signed_call_carries_the_token_in_a_header_and_a_valid_signature():
    session = Session(ok({"orders": [], "next_page_token": ""}))
    asyncio.run(make(session).search_orders(TOKEN, "cipher1", {"update_time_ge": 5}))
    sent = session.sent[0]
    query = query_of(sent)
    assert sent["method"] == "POST" and sent["url"].startswith("https://api.test/order/")
    assert sent["headers"]["x-tts-access-token"] == TOKEN
    assert "access_token" not in query and SECRET not in sent["url"]
    assert query["shop_cipher"] == "cipher1" and query["sort_field"] == "update_time"
    body = sent["data"].decode()
    assert query["sign"] == sign(tt.ORDER_SEARCH, query, body, SECRET)


def test_token_calls_go_unsigned_to_the_auth_host():
    session = Session(ok({"access_token": "a"}))
    asyncio.run(make(session).token_refresh("refresh-1"))
    sent = session.sent[0]
    query = query_of(sent)
    assert sent["method"] == "GET" and sent["url"].startswith("https://auth.test/api/v2/token/")
    assert query["grant_type"] == "refresh_token" and "sign" not in query
    assert "x-tts-access-token" not in sent["headers"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/fulfillment/202309/packages/1/ship"),
        ("GET", "/product/202309/products/1"),
        ("POST", "/order/202309/orders"),  # an allowed path with the wrong method
        ("GET", "/api/v2/token/get/../revoke"),
    ],
)
def test_any_other_call_is_refused_before_it_is_sent(method, path):
    session = Session()
    with pytest.raises(TikTokCallRefused):
        asyncio.run(make(session)._request(method, path, access_token=TOKEN))
    assert session.sent == []


def test_only_five_calls_are_allowed():
    assert len(tt.ALLOWED_CALLS) == 5


@pytest.mark.parametrize(
    ("status", "code"),
    [(200, 36004005), (200, 98001004), (401, 105005), (200, None), (500, 0)],
)
def test_success_is_code_zero_with_http_200_only(status, code):
    body = {"code": code, "message": "nope", "request_id": "r1"}
    if code is None:
        body.pop("code")
    session = Session((status, body))
    with pytest.raises(TikTokApiError) as err:
        asyncio.run(make(session).get_shops(TOKEN))
    assert err.value.status == status and err.value.request_id == "r1"


def test_a_response_that_is_not_json_is_an_error():
    session = Session((200, b"<html>gateway</html>"))
    with pytest.raises(TikTokApiError):
        asyncio.run(make(session).get_shops(TOKEN))


def test_rate_limit_waits_for_retry_after_then_succeeds():
    sleeps: list[float] = []
    session = Session(
        (429, {"code": 36009002, "message": "slow down"}, {"Retry-After": "3"}),
        ok({"shops": [{"id": "1"}]}),
    )
    shops = asyncio.run(make(session, sleeps).get_shops(TOKEN))
    assert shops == [{"id": "1"}] and sleeps == [3.0] and len(session.sent) == 2
    # the retry is signed afresh, not a replay of the first URL's signature
    assert "sign=" in session.sent[1]["url"]


def test_rate_limit_gives_up_after_the_last_attempt_and_caps_the_wait():
    sleeps: list[float] = []
    limited = (200, {"code": 36009002, "message": "slow"}, {"Retry-After": "999"})
    session = Session(*[limited] * tt.MAX_ATTEMPTS)
    with pytest.raises(TikTokApiError) as err:
        asyncio.run(make(session, sleeps).get_shops(TOKEN))
    assert err.value.code == 36009002
    assert sleeps == [tt.MAX_RETRY_WAIT] * (tt.MAX_ATTEMPTS - 1)


def test_order_detail_drops_id_less_stubs_and_ids_not_asked_for():
    ids = ["579000000000000001", "579000000000000002"]
    orders = [
        {"id": ids[0], "status": "AWAITING_SHIPMENT"},
        {"has_updated_recipient_address": False, "packages": []},  # F18 stub
        {"id": "999", "status": "COMPLETED"},
    ]
    session = Session(ok({"orders": orders}))
    got = asyncio.run(make(session).get_orders(TOKEN, "c", ids))
    assert got == [orders[0]]
    assert query_of(session.sent[0])["ids"] == ",".join(ids)


@pytest.mark.parametrize(
    "ids", [["1"] * (tt.DETAIL_MAX_IDS + 1), ["2512110ABCDEFG"], ["579000000000000001 "]]
)
def test_order_detail_refuses_too_many_or_non_tiktok_ids(ids):
    session = Session()
    with pytest.raises(ValueError):
        asyncio.run(make(session).get_orders(TOKEN, "c", ids))
    assert session.sent == []


def test_a_signed_call_without_a_token_is_not_sent():
    session = Session()
    with pytest.raises(TikTokError):
        asyncio.run(make(session).get_shops(""))
    assert session.sent == []


def test_missing_settings_are_reported(monkeypatch):
    monkeypatch.setattr(tt, "get_config_value", lambda k, d=None: {"TIKTOK_APP_KEY": "k"}.get(k))
    with pytest.raises(TikTokNotConfigured):
        TikTokConfig.load()


def test_settings_fall_back_to_the_default_hosts(monkeypatch):
    values = {"TIKTOK_APP_KEY": "k", "TIKTOK_APP_SECRET": "the-secret"}
    monkeypatch.setattr(tt, "get_config_value", lambda k, d=None: values.get(k))
    cfg = TikTokConfig.load()
    assert (cfg.api_url, cfg.auth_url) == (tt.DEFAULT_API_URL, tt.DEFAULT_AUTH_URL)
    assert "the-secret" not in repr(cfg)


def test_nothing_secret_reaches_logs_or_errors(caplog):
    caplog.set_level(logging.DEBUG)
    bad = {"code": 36004005, "message": f"bad refresh_token={TOKEN}", "request_id": "r"}
    errors = []
    for session, call in [
        (Session((200, bad)), lambda c: c.token_refresh("refresh-secret")),
        (Session((200, bad)), lambda c: c.token_get("auth-code-secret")),
        (Session((401, bad)), lambda c: c.get_shops(TOKEN)),
        (
            Session(error=aiohttp.ClientConnectionError(f"https://auth.test/?app_secret={SECRET}")),
            lambda c: c.token_get("auth-code-secret"),
        ),
    ]:
        with pytest.raises(TikTokError) as err:
            asyncio.run(call(make(session)))
        errors.append("".join(traceback.format_exception(err.value)))
    text = caplog.text + " ".join(errors) + repr(CONFIG)
    for secret in (SECRET, TOKEN, "refresh-secret", "auth-code-secret"):
        assert secret not in text
