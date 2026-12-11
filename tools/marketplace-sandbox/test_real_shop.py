"""Offline tests for the real-shop reader: read-only, masked, nothing on disk."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
import real_shop
from real_shop import ReadOnlyClient, Refused
from tts_client import ApiError, Client, Config, Result

CODE, TOKEN, CIPHER = "CODE-secret", "ROW_token_secret", "GCP_cipher_secret"
PRIVATE = {
    "id": "576123456789012345",
    "buyer_message": "Titip ke Pak Budi ya",
    "buyer_email": "budi@example.com",
    "buyer_nickname": "budi_s",
    "user_id": "7212345678901234567",
    "seller_note": "telp 081234567890",
    "tracking_number": "JX9876543210",
    "recipient_address": {
        "name": "Budi Santoso",
        "phone_number": "(+62)81234567890",
        "full_address": "Jl. Melati 5, Bandung",
        "district_info": [{"address_level_name": "City", "address_name": "Bandung"}],
    },
}


def order(**extra) -> dict:
    return {
        **PRIVATE,
        "status": "AWAITING_COLLECTION",
        "commerce_platform": "TOKOPEDIA",
        "shipping_provider": "J&T Express",
        "packages": [{"id": "1153123456789"}],
        "line_items": [
            {"id": "1", "sku_id": "99", "seller_sku": "SKU-RAHASIA", "product_name": "Toples X"}
        ],
        **extra,
    }


def secrets_of(node) -> list[str]:
    if isinstance(node, dict):
        return [s for v in node.values() for s in secrets_of(v)]
    if isinstance(node, list):
        return [s for v in node for s in secrets_of(v)]
    return [str(node)]


HIDDEN = [s for s in secrets_of(PRIVATE) if s != "City"] + [
    "1153123456789",
    "SKU-RAHASIA",
    "Toples X",
]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/fulfillment/202309/packages/1/ship"),
        ("GET", "/order/202309/orders"),
        ("POST", real_shop.PATH_SHOPS),
        ("DELETE", real_shop.PATH_SEARCH),
    ],
)
def test_anything_but_the_two_reads_is_refused_before_it_is_sent(monkeypatch, method, path):
    monkeypatch.setattr(Client, "_send", lambda *a, **k: pytest.fail("a request was sent"))
    client = ReadOnlyClient(Config("k", "s", access_token="t", shop_cipher="c"))
    with pytest.raises(Refused):
        client.call(method, path)


def test_the_report_shows_no_private_value():
    text = real_shop.report([order()])
    assert "TOKOPEDIA: 1 orders" in text
    assert "J&T Express (1)" in text
    assert "id (format): 9x18 (1)" in text
    assert "tracking_number (format): Ax2 9x10 (1)" in text
    for secret in HIDDEN:
        assert secret not in text


def test_private_text_in_a_printed_field_is_still_masked():
    assert "0812" not in real_shop.report([order(status="0812-3456-7890")])
    assert real_shop.safe_value("telp 0812-3456-7890") == "<masked>"
    assert real_shop.safe_value("TT Virtual# JNT express") != "<masked>"  # seen in the sandbox
    assert real_shop.safe_value("a" * 41) == "<masked>"
    assert real_shop.safe_value("budi@example.com") == "<masked>"


def test_an_odd_key_or_type_neither_leaks_nor_crashes():
    text = real_shop.report(
        [order(**{"Budi Santoso 0812": "x", "line_items": [{"seller_sku": 5}]})]
    )
    assert "Budi" not in text
    assert "<key>" in text


def test_platforms_are_compared_and_no_tokopedia_is_loud():
    both = real_shop.report([order(), order(commerce_platform="TIKTOK_SHOP", only_here="x")])
    assert "only_here: 1/1 | 0/1  <-- differs" in both
    assert "!!!" not in both
    assert "!!! NO TOKOPEDIA" in real_shop.report([order(commerce_platform="TIKTOK_SHOP")])
    assert "!!! NO TOKOPEDIA" in real_shop.report([])


def test_tally_is_capped():
    assert "and 5 more" in real_shop._tally(Counter({str(n): 1 for n in range(20)}))


def test_the_pasted_address_must_answer_our_link():
    assert real_shop.auth_code("https://x.id/cb?code=A%2Bb&state=s1", "s1") == "A+b"
    for bad in ("https://x.id/cb?code=A&state=other", "https://x.id/cb?state=s1", "A", ""):
        with pytest.raises(Refused):
            real_shop.auth_code(bad, "s1")


def test_the_grant_must_be_what_is_needed_and_nothing_unexpected():
    good = {"granted_scopes": list(real_shop.NEEDED_SCOPES), "user_type": 0}
    real_shop.check_grant(good)
    # The published app carries these two and they can't be removed.
    extra = ["seller.fulfillment.basic", "seller.logistics"]
    real_shop.check_grant({**good, "granted_scopes": [*real_shop.NEEDED_SCOPES, *extra]})
    for bad in (
        {**good, "granted_scopes": [*real_shop.NEEDED_SCOPES, "seller.product.write"]},
        {**good, "granted_scopes": ["seller.order.info"]},
        {**good, "user_type": 1},
        {},
    ):
        with pytest.raises(Refused):
            real_shop.check_grant(bad)


def env(monkeypatch, tmp_path) -> None:
    file = tmp_path / ".env"
    file.write_text(
        "TTS_APP_KEY=k\nTTS_APP_SECRET=app_secret_x\nTTS_SERVICE_ID=9\n"
        "TTS_ACCESS_TOKEN=sandbox_token\nTTS_SHOP_CIPHER=sandbox_cipher\n"
    )
    monkeypatch.setattr(real_shop, "ENV_FILE", file)


def test_sandbox_tokens_are_never_used(monkeypatch, tmp_path):
    env(monkeypatch, tmp_path)
    monkeypatch.setenv("TTS_ACCESS_TOKEN", "from_environment")
    config = real_shop.app_config()
    assert (config.access_token, config.refresh_token, config.shop_cipher) == ("", "", "")


def whole_run(monkeypatch, tmp_path, send, scopes=tuple(real_shop.NEEDED_SCOPES)) -> int:
    """`main()` with TikTok and the keyboard replaced."""
    env(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(real_shop.secrets, "token_urlsafe", lambda n: "st")
    monkeypatch.setattr(real_shop.getpass, "getpass", lambda p: f"https://x/?code={CODE}&state=st")
    monkeypatch.setattr("builtins.input", lambda p: "q")

    def fake(self, method, path, url, body, headers):
        if "/token/get" in path:
            data = {"access_token": TOKEN, "granted_scopes": list(scopes), "user_type": 0}
            return Result(method, path, "", 200, 1, {"code": 0, "data": data})
        return send(method, path, url, body)

    monkeypatch.setattr(Client, "_send", fake)
    return real_shop.main([])


def test_a_whole_run_pages_prints_masked_and_writes_nothing(monkeypatch, tmp_path, capsys):
    calls = []

    def send(method, path, url, body):
        calls.append((method, path))
        if path == real_shop.PATH_SHOPS:
            data = {"shops": [{"cipher": CIPHER, "name": "Toko Rahasia", "region": "ID"}]}
        elif "page_token" not in url:
            data = {"orders": [order()], "next_page_token": "p2"}
        else:
            data = {"orders": [order(), order(id="576000000000000001")]}
        return Result(method, path, url, 200, 1, {"code": 0, "data": data})

    assert whole_run(monkeypatch, tmp_path, send) == 0
    said = capsys.readouterr()
    assert "2 orders" in said.out  # the repeated order is counted once
    assert set(calls) == real_shop.ALLOWED_CALLS
    for secret in (*HIDDEN, CODE, TOKEN, CIPHER, "Toko Rahasia", "app_secret_x"):
        assert secret not in said.out + said.err
    assert [p.name for p in tmp_path.iterdir()] == [".env"]
    assert "cancel the app" in said.err


def test_unexpected_permissions_stop_the_run_before_any_order_is_read(
    monkeypatch, tmp_path, capsys
):
    def send(*a):
        pytest.fail("the shop was read")

    scopes = (*real_shop.NEEDED_SCOPES, "seller.product.write")
    assert whole_run(monkeypatch, tmp_path, send, scopes) == 1
    assert "seller.product.write" in capsys.readouterr().err


@pytest.mark.parametrize("crash", [True, False])
def test_errors_leak_nothing(monkeypatch, tmp_path, capsys, crash):
    leak = f"bad order 576123456789012345 {TOKEN}_{'x' * 20}"

    def send(method, path, url, body):
        if crash:
            raise ValueError(leak)
        raise ApiError(Result(method, path, url, 401, 1, {"code": 105005, "message": leak}))

    assert whole_run(monkeypatch, tmp_path, send) == (1 if crash else 0)
    said = capsys.readouterr()
    assert TOKEN not in said.out + said.err
    assert "576123456789012345" not in said.out + said.err
    assert ("ValueError" in said.err) if crash else ("20 minutes" in said.err)


def test_the_search_request_is_what_the_docs_say(monkeypatch):
    sent = {}

    def fake(self, method, path, url, body, headers):
        sent.update(json.loads(body))
        return Result(method, path, url, 200, 1, {"code": 0, "data": {"orders": []}})

    monkeypatch.setattr(Client, "_send", fake)
    client = ReadOnlyClient(Config("k", "s", access_token="t", shop_cipher="c"))
    assert real_shop.fetch_orders(client, 30) == []
    assert sent["create_time_lt"] - sent["create_time_ge"] == 30 * 86400


def test_the_tool_imports_no_file_writer():
    source = (Path(real_shop.__file__)).read_text()
    assert "write_text" not in source and "save(" not in source and "open(" not in source


@pytest.mark.parametrize("fail_at", [1, 2])
def test_a_dropped_connection_keeps_what_was_read(monkeypatch, tmp_path, capsys, fail_at):
    pages = 0

    def send(method, path, url, body):
        nonlocal pages
        if path == real_shop.PATH_SHOPS:
            data = {"shops": [{"cipher": CIPHER, "region": "ID"}]}
            return Result(method, path, url, 200, 1, {"code": 0, "data": data})
        pages += 1
        if pages == fail_at:
            raise TimeoutError
        data = {"orders": [order()], "next_page_token": "more"}
        return Result(method, path, url, 200, 1, {"code": 0, "data": data})

    assert whole_run(monkeypatch, tmp_path, send) == 0
    said = capsys.readouterr()
    if fail_at == 1:
        assert "Connection problem (TimeoutError)" in said.err
    else:
        assert "page 1, 1 orders so far" in said.err
        assert "the result is incomplete" in said.out and "TOKOPEDIA: 1 orders" in said.out


def test_the_missing_skus_are_counted_as_listings():
    def line(variant, sku=""):
        return {"sku_id": variant, "seller_sku": sku}

    orders = [
        order(line_items=[line("1")] * 9 + [line("2"), line("3", "SKU")]),
        order(status="CANCELLED", line_items=[line("2")]),
        order(line_items=[line("3", "SKU")]),
    ]
    said = real_shop.listing_summary(orders)
    assert said.startswith("listings sold: 3; without a SKU: 2 (1 of them make 80%")
    assert said.endswith("not cancelled that have one: 1 of 2")
    assert real_shop.listing_summary(orders) in real_shop.report(orders)
    assert "without a SKU: 0 (0 of them" in real_shop.listing_summary([])
