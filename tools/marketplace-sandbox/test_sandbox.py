"""Offline tests for the sandbox probe. No network.

cd tools/marketplace-sandbox && uv run --with pytest python -m pytest -q
"""

import hashlib
import hmac
import json
from pathlib import Path

import compat
from tts_client import redact, sign

FIXTURE = Path(__file__).parent / "fixtures" / "order_synthetic.json"


def test_sign_excludes_sign_and_token_and_sorts_keys():
    params = {
        "timestamp": 1700000000,
        "app_key": "k",
        "shop_cipher": "c",
        "sign": "x",
        "access_token": "t",
    }
    base = (
        "secret"
        + "/order/202309/orders"
        + "app_keykshop_cipherctimestamp1700000000"
        + '{"a":1}'
        + "secret"
    )
    expected = hmac.new(b"secret", base.encode(), hashlib.sha256).hexdigest()
    assert sign("/order/202309/orders", params, '{"a":1}', "secret") == expected


def test_sign_changes_with_body():
    params = {"app_key": "k", "timestamp": 1}
    assert sign("/p", params, "", "s") != sign("/p", params, "{}", "s")


def test_redact_hides_secrets():
    text = "https://x/api?app_key=k&app_secret=S&refresh_token=R&auth_code=C&sign=abc"
    out = redact(text)
    for secret in ("=S", "=R", "=C", "=abc"):
        assert secret not in out
    assert "app_key=k" in out


def test_orders_from_accepts_every_saved_shape():
    payload = json.loads(FIXTURE.read_text())
    one = payload["data"]["orders"][0]
    for shape in (payload, payload["data"], payload["data"]["orders"], one):
        assert [o["id"] for o in compat.orders_from(shape)] == [one["id"]]


def test_map_order_on_the_synthetic_fixture():
    order = compat.orders_from(json.loads(FIXTURE.read_text()))[0]
    m = compat.map_order(order)
    codes = {f.code for f in m.findings}

    assert m.order["status"] == "PROCESSED"
    assert m.order["ship_by"].startswith("2025-12-02")
    assert m.info == [
        {
            "package_number": "1154528977690660930",
            "logistics_status": "TO_FULFILL",
            "tracking_number": "JX1234567890",
            "pickup_code": None,
            "note": None,
        }
    ]
    assert m.recipient == {"name": "Synthetic Buyer", "city": "Jakarta Barat"}
    # One line per unit, folded per SKU.
    assert [(i["item_sku"], i["model_quantity_purchased"]) for i in m.items] == [
        ("SKU-0001", 2),
        (None, 1),
    ]
    # A numeric order id would be read as a Shopee SN by the client.
    assert "id_matches_sn_pattern" in codes
    assert "product_id_overflow" in codes
    assert "no_seller_sku" in codes
    assert "lines_per_unit" in codes


def test_unknown_status_and_missing_tracking():
    m = compat.map_order({"id": "A1", "status": "SOMETHING_NEW", "line_items": []})
    codes = {f.code for f in m.findings}
    assert {"status_unknown", "no_ship_by"} <= codes
    assert "id_matches_sn_pattern" not in codes

    m = compat.map_order({"id": "A2", "status": "IN_TRANSIT", "rts_sla_time": 1, "line_items": []})
    assert "no_tracking" in {f.code for f in m.findings}


def test_report_lists_unread_keys():
    rep = compat.report(compat.orders_from(json.loads(FIXTURE.read_text())))
    assert rep["orders"] == 1
    assert "user_id" in rep["unread_order_keys"]
