"""scripts/shopee_order_probe.py (CLAIM DELTA CQ8): read-only, prints no buyer data."""

from types import SimpleNamespace

from scripts import shopee_order_probe as probe_mod
from src.services import shopee_service

REAL_ORDER = {
    "order_sn": "251203ABCDEFGH",
    "order_status": "READY_TO_SHIP",
    "recipient_address": {"name": "Buyer Name", "phone": "0812", "full_address": "Jl. X"},
    "note": "please hurry",
}


def test_summary_keeps_only_order_number_and_status():
    body = {
        "error": "",
        "message": "",
        "request_id": "r1",
        "response": {"order_list": [REAL_ORDER]},
    }
    out = probe_mod.summarize(body)
    assert out["order_list"] == [{"order_sn": "251203ABCDEFGH", "order_status": "READY_TO_SHIP"}]
    assert "Buyer Name" not in repr(out) and "please hurry" not in repr(out)


def test_summary_shows_the_error_envelope():
    body = {"error": "error_param", "message": "order_sn not found", "request_id": "r2"}
    assert probe_mod.summarize(body) == {
        "error": "error_param",
        "message": "order_sn not found",
        "request_id": "r2",
        "response": None,
    }


def test_verdict_matches_fetch_chunk_details():
    assert "no usable answer" in probe_mod.verdict(None)
    assert "502" in probe_mod.verdict(SimpleNamespace(error="error_param", response=None))
    ok = SimpleNamespace(error="", response=SimpleNamespace(order_list=[]))
    assert probe_mod.verdict(ok) == "ok, 0 order(s)"


async def test_probe_records_the_raw_body_and_restores_the_model(monkeypatch):
    original = shopee_service.ShopeeResponse
    raw = {"error": "error_param", "message": "no such order", "request_id": "r3"}
    seen = {}

    async def fake_request(path, params=None, **_):
        seen.update(path=path, params=params)
        return shopee_service.ShopeeResponse.model_validate(raw)  # as shopee_request does

    async def no_close():
        return None

    monkeypatch.setattr(shopee_service, "shopee_request", fake_request)
    monkeypatch.setattr(probe_mod.redis_mgr, "close", no_close)

    result = await probe_mod.probe(["991231ZZZZZZZZ"])

    assert seen["path"] == "/api/v2/order/get_order_detail"
    assert seen["params"]["order_sn_list"] == "991231ZZZZZZZZ"
    assert result["bodies"] == [probe_mod.summarize(raw)]
    assert result["would_be"].startswith("502")
    assert shopee_service.ShopeeResponse is original
