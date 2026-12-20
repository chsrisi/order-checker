"""scripts/tiktok_order_probe.py (IMPLEMENTATION_PLAN T19.2): read-only, prints no buyer data."""

from types import SimpleNamespace

import pytest

from scripts import tiktok_order_probe as probe_mod

ORDER = {
    "id": "579000000000000001",
    "status": "AWAITING_SHIPMENT",
    "commerce_platform": "TOKOPEDIA",
    "is_cod": True,
    "delivery_option_name": "Reguler",
    "create_time": 1765530000,  # 16:00 WIB
    "paid_time": 1765530000,
    "update_time": 1765533600,
    "rts_sla_time": 1765789200,
    "recipient_address": {"name": "Buyer Name", "phone_number": "0812", "full_address": "Jl. X"},
    "buyer_message": "please hurry",
    "buyer_email": "b@example.com",
    "line_items": [{"product_name": "Thing"}],
}


def test_order_line_has_status_and_times_and_no_buyer_data():
    line = probe_mod.order_line(ORDER)
    assert line["status"] == "AWAITING_SHIPMENT" and line["commerce_platform"] == "TOKOPEDIA"
    assert line["is_cod"] is True
    assert line["paid_time_at"] == "2025-12-12T16:00:00+07:00"
    assert line["rts_sla_time"] == 1765789200
    assert "rts_time" not in line  # not sent yet: not invented
    text = repr(line)
    for secret in ("Buyer Name", "0812", "Jl. X", "please hurry", "b@example.com", "Thing"):
        assert secret not in text


def test_clock_leaves_zero_and_non_numbers_alone():
    assert probe_mod.clock(0) == 0
    assert probe_mod.clock(None) is None
    assert probe_mod.clock("x") == "x"


def test_it_needs_ids_or_awaiting():
    with pytest.raises(SystemExit):
        probe_mod.main([])


class FakeClient:
    def __init__(self, session, config):
        self.searched: list = []

    async def search_orders(self, token, cipher, filters, *, page_size, **_):
        FakeClient.last_search = (token, cipher, filters, page_size)
        return {"orders": [{"id": "579000000000000002"}]}

    async def get_orders(self, token, cipher, ids):
        FakeClient.last_ids = ids
        return [o for o in (ORDER, {**ORDER, "id": "579000000000000002"}) if o["id"] in ids]


class FakeTokens:
    def __init__(self, kv):
        pass

    async def current(self, client):
        return SimpleNamespace(access_token="tok", shop_cipher="cip")


@pytest.fixture
def fakes(monkeypatch):
    async def no_close():
        return None

    monkeypatch.setattr(probe_mod, "TikTokClient", FakeClient)
    monkeypatch.setattr(probe_mod, "TikTokTokens", FakeTokens)
    monkeypatch.setattr(probe_mod.TikTokConfig, "load", classmethod(lambda cls: object()))
    monkeypatch.setattr(probe_mod.redis_mgr, "initialize", lambda: None)
    monkeypatch.setattr(probe_mod.redis_mgr, "close", no_close)


async def test_probe_reads_the_ids_and_the_awaiting_orders(fakes):
    result = await probe_mod.probe(["579000000000000001", "579000000000000009"], awaiting=5)
    assert FakeClient.last_search[2:] == ({"order_status": "AWAITING_SHIPMENT"}, 5)
    assert FakeClient.last_ids == ["579000000000000001", "579000000000000009", "579000000000000002"]
    assert result["not_found"] == ["579000000000000009"]
    assert [o["id"] for o in result["orders"]] == ["579000000000000001", "579000000000000002"]
    assert "Buyer Name" not in repr(result)


def test_main_prints_json_and_reports_a_failure(fakes, monkeypatch, capsys):
    assert probe_mod.main(["579000000000000001"]) == 0
    assert '"status": "AWAITING_SHIPMENT"' in capsys.readouterr().out

    async def refused(ids, awaiting):
        raise probe_mod.TikTokError("not connected")

    monkeypatch.setattr(probe_mod, "probe", refused)
    assert probe_mod.main(["579000000000000001"]) == 1
    assert "not connected" in capsys.readouterr().err
