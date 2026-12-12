"""T18.8: GET /admin/order-issues on PostgreSQL: who sees what, unmapped lines, resolving."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from fake_redis import FakeRedis
from src.models import (
    ListingBOM,
    ListingBOMPart,
    MarketplaceOrderLine,
    User,
)
from src.routers import admin_order_issues
from src.services import auth_service, queries
from src.services.tiktok import sync as sy
from src.services.tiktok.mapping import map_order

from .factories import add_item, add_order

pytestmark = pytest.mark.integration

TT = "579000000000000001"
DEADLINE = int((datetime.now(UTC) + timedelta(days=1)).timestamp())


def tiktok(order_id=TT, **extra):
    return {
        "id": order_id,
        "status": "AWAITING_SHIPMENT",
        "commerce_platform": "TOKOPEDIA",
        "rts_sla_time": DEADLINE,
        "line_items": [
            {"sku_id": "1729000000000000001", "seller_sku": None, "product_name": "Kue"}
        ],
        **extra,
    }


def store(*orders):
    queries.store_tiktok_orders([m for m in (map_order(o) for o in orders) if m])


@pytest.fixture
def as_role(pg_session_factory, monkeypatch):
    from src.main import app

    kv = FakeRedis()
    monkeypatch.setattr(admin_order_issues, "redis_mgr", kv)
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.ON)

    def login(scope):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="someone", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def get(client):
    response = client.get("/admin/order-issues")
    assert response.status_code == 200, response.text
    return response.json()


def test_operators_may_not_look(as_role):
    assert as_role("client").get("/admin/order-issues").status_code == 403


def test_admins_see_issues_and_unmapped_lines_devs_also_the_technical_ones(as_role):
    store(
        tiktok(status="SOMETHING_NEW"),
        tiktok("579000000000000002", commerce_platform="TIKTOK_SHOP_APP"),
        tiktok("579000000000000003", rts_sla_time=None),
    )
    admin = get(as_role("admin"))
    assert sorted((i["order_sn"], i["reason"], i["stored"]) for i in admin["issues"]) == [
        (TT, "unknown_status", True),
        ("579000000000000003", "missing_deadline", False),
    ]
    assert admin["warnings"] == []
    dev = get(as_role("dev"))
    assert ("579000000000000002", "unknown_platform") in {
        (i["order_sn"], i["reason"]) for i in dev["issues"]
    }
    # Not connected, sync on: the dev hears about it; the admin never does.
    assert [w["code"] for w in dev["warnings"]] == ["tiktok_not_connected"]


def test_unmapped_lines_of_open_orders_from_every_marketplace(as_role, pg_session_factory):
    with pg_session_factory() as db:
        add_item(db, "JAR")
        add_item(db, "PART")
        db.add(ListingBOM(source="tiktok", listing_id="1729000000000000009"))
        db.flush()
        db.add(
            ListingBOMPart(source="tiktok", listing_id="1729000000000000009", component_sku="PART")
        )
        add_order(db, "261212SHOPEE01")
        add_order(db, "261212SHOPEE02", done=True)
        for sn, sku, item in (
            ("261212SHOPEE01", "NOPE", "111"),
            ("261212SHOPEE01", "JAR", "112"),
            ("261212SHOPEE02", "NOPE", "113"),
        ):
            db.add(MarketplaceOrderLine(order_sn=sn, item_sku=sku, item_id=item, item_name="X"))
        db.commit()
    store(
        tiktok(
            line_items=[
                {"sku_id": "1729000000000000001", "product_name": "Kue", "sku_name": "Big"},
                {"sku_id": "1729000000000000009", "product_name": "Set"},
                {"sku_id": "1729000000000000010", "seller_sku": "JAR"},
            ]
        )
    )
    lines = get(as_role("admin"))["unmapped"]
    got = sorted(
        (x["order_sn"], x["platform"], x["listing_id"], x["sku"], x["name"]) for x in lines
    )
    assert got == [
        ("261212SHOPEE01", "shopee", "111", "NOPE", "X"),
        (TT, "tokopedia", "1729000000000000001", None, "Kue · Big"),
    ]
    # 19-digit ids arrive as strings, not as JavaScript-mangled numbers.
    assert all(isinstance(x["listing_id"], str) for x in lines)


def test_an_issue_leaves_the_list_when_its_order_reads_again(as_role):
    store(tiktok())
    queries.record_tiktok_not_found([TT])
    assert [i["reason"] for i in get(as_role("admin"))["issues"]] == ["not_found"]
    store(tiktok())
    assert get(as_role("admin"))["issues"] == []


def test_the_tokopedia_alarm_is_quiet_while_the_sync_is_off(as_role, monkeypatch):
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.OFF)
    assert get(as_role("dev"))["warnings"] == []


def test_a_listing_bom_without_parts_still_matches_no_item(as_role, pg_session_factory):
    with pg_session_factory() as db:
        db.add(ListingBOM(source="tiktok", listing_id="1729000000000000001"))
        db.commit()
    store(tiktok())
    assert [x["listing_id"] for x in get(as_role("admin"))["unmapped"]] == ["1729000000000000001"]
