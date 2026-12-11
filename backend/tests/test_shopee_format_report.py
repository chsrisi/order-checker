"""scripts/shopee_format_report.py: read-only, masked, never renews the Shopee token."""

from collections import Counter
from pathlib import Path

import pytest

from scripts import shopee_format_report as report

BODY = {
    "order_sn": "251203ABCDEFGH",
    "order_status": "SHIPPED",
    "create_time": 1764720000,  # 2025-12-03 in WIB
    "split_up": False,
    "shipping_carrier": "SPX Hemat",
    "message_to_seller": "Titip ke Pak Budi",
    "buyer_username": "budi_s",
    "recipient_address": {"name": "Budi Santoso", "full_address": "Jl. Melati 5"},
    "item_list": [{"item_id": 22334455667, "item_name": "Toples X", "model_sku": "SKU-RAHASIA"}],
    "package_list": [{"package_number": "OFG123456789012345", "shipping_carrier": "SPX Hemat"}],
}
HIDDEN = [
    "251203ABCDEFGH",
    "Budi",
    "budi_s",
    "Melati",
    "22334455667",
    "Toples",
    "RAHASIA",
    "OFG123456789012345",
    "SPXID012345678901",
]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("251203ABCDEFGH", "9x6 mixed x8"),
        ("251203AB1CD2EF", "9x6 mixed x8"),  # every order number gives the same format
        ("576123456789012345", "9x18"),
        ("JX1234567890", "Ax2 9x10"),
        ("GK-11-123456789", "Ax2-9x2-9x9"),
        ("A1B2C3", "mixed x6"),
        ("Jl. Melati", "Ax2.?Ax6"),
        (" JX12 ", "has spaces around it: Ax2 9x2"),
        ("a\nb", "several lines"),
        ("https://x.id/budi", "a web address"),
        ("x" * 41, "over 40 characters"),
    ],
)
def test_shape(value, expected):
    assert report.shape(value) == expected


def test_a_prefix_is_shown_only_when_many_share_it():
    many = [f"JX{n:010d}" for n in range(report.PREFIX_MIN)]
    assert report.shapes(many) == {"JX 9x10": report.PREFIX_MIN}
    assert report.shapes([*many[1:], many[1]]) == {"Ax2 9x10": report.PREFIX_MIN - 1}
    assert report.shapes([f"GK-11-{n:09d}" for n in range(5)]) == {"GK-9x2-9x9": 5}


def test_ambiguous_finds_the_other_marketplaces_formats():
    text = "\n".join(report.ambiguous(["576123456789012345", "100123456789", "251203ABCDEFGH"]))
    assert "order id (18 digits): 1" in text and "J&T Cargo tracking (12 digits): 1" in text
    assert "nothing seen" in report.ambiguous(["251203ABCDEFGH"])[0]


def test_the_shopee_part_prints_no_private_value():
    tracking = {"OFG123456789012345": {"tracking_number": "SPXID012345678901"}}
    text = "\n".join(report.api_report([BODY], tracking, Counter({"no 12345 yet": 1})))
    assert "shipping_carrier: SPX Hemat (1)" in text
    assert "order_sn (format): 9x6 mixed x8 (1)" in text
    assert "SPX Hemat / tracking_number: Ax5 9x12 (1)" in text
    assert "starts with the day it was created: 1 of 1" in text
    for secret in HIDDEN:
        assert secret not in text


def test_no_buyer_field_is_asked_for():
    for field in ("recipient", "buyer", "phone", "note", "invoice"):
        assert field not in report.DETAIL_FIELDS


class FakeResponse:
    def __init__(self, body):
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def json(self):
        return self.body


class FakeSession:
    def __init__(self, *bodies):
        self.bodies, self.sent = list(bodies), []

    def request(self, method, url, params=None, json=None):
        self.sent.append((method, url, params, json))
        return FakeResponse(self.bodies.pop(0))


@pytest.fixture
def config(monkeypatch):
    values = {"SHOPEE_URL": "https://shopee", "PARTNER_ID": "1", "PARTNER_KEY": "k", "SHOP_ID": "2"}
    monkeypatch.setattr(report, "get_config_value", values.get)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/v2/logistics/ship_order"),
        ("POST", "/api/v2/auth/access_token/get"),
        ("POST", report.DETAIL_PATH),
    ],
)
async def test_any_other_call_is_refused_before_it_is_sent(config, method, path):
    session = FakeSession()
    with pytest.raises(report.Stop):
        await report.Shopee(session, "t", pause=0).call(method, path)
    assert session.sent == []


async def test_an_expired_token_stops_without_renewing(config):
    session = FakeSession({"error": "invalid_acceess_token", "message": "x"})
    with pytest.raises(report.Stop, match="never renews"):
        await report.Shopee(session, "t", pause=0).order_sns(1, 10)
    assert len(session.sent) == 1


async def test_orders_are_read_in_pages_and_windows_shopee_accepts(config):
    page = {"response": {"order_list": [{"order_sn": "A"}], "more": True, "next_cursor": "c"}}
    rest = {"response": {"order_list": [{"order_sn": "B"}], "more": False}}
    session = FakeSession(page, rest, rest)
    sns = await report.Shopee(session, "t", pause=0).order_sns(30, 100)
    assert sns == ["A", "B"]
    assert session.sent[1][2]["cursor"] == "c"
    for _, _, params, _ in session.sent:
        assert params["time_to"] - params["time_from"] <= 15 * 86400


async def test_tracking_is_asked_only_for_orders_that_have_one(config):
    ready = {"order_status": "READY_TO_SHIP", "package_list": [{"package_number": "P0"}]}
    done = {"order_status": "SHIPPED", "package_list": [{"package_number": "P1"}]}
    ok = {"success_list": [{"package_number": "P1", "tracking_number": "T"}]}
    session = FakeSession({"response": ok})
    got, failed = await report.Shopee(session, "t", pause=0).tracking([ready, done])
    assert session.sent[0][3] == {"package_list": [{"package_number": "P1"}]}
    assert got["P1"]["tracking_number"] == "T" and not failed


def test_an_unexpected_error_prints_no_detail(monkeypatch, capsys):
    def broken():
        raise ValueError("https://shopee/x?access_token=SECRET Budi")

    monkeypatch.setattr(report, "get_db", broken)
    assert report.main([]) == 1
    said = capsys.readouterr()
    assert "ValueError" in said.err and "SECRET" not in said.err + said.out


def test_it_never_touches_the_refresh_token_or_writes():
    source = Path(report.__file__).read_text()
    for word in ("refresh_shopee_token", "REFRESH_TOKEN", "set_token", "redis_mgr.set", ".commit("):
        assert word not in source
