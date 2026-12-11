"""T18.2: another marketplace's orders share the table without reaching, or becoming, Shopee's
(PostgreSQL)."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine, select

from scripts import reconcile_packages
from src.models import (
    ListingBOM,
    ListingBOMPart,
    MarketplaceOrder,
    MarketplaceOrderLine,
    MarketplacePackage,
)
from src.services import queries, shopee_service
from src.services.order_payload import build_order_responses
from src.services.managers.shopee_cache_manager import ShopeeOrderCacheManager

from .conftest import alembic_config, reset_schemas
from .factories import add_item, add_order, add_user
from .test_sync_pg import _detail

TIKTOK_SN = "576123456789012345"
SHOPEE_SN = "261211SHOPEE01"


@pytest.fixture
def asked(monkeypatch):
    """Every order number that would leave for Shopee."""
    sent: list[str] = []

    async def request(path, params=None, **_):
        sent.extend((params or {}).get("order_sn_list", "").split(","))
        return None

    monkeypatch.setattr(shopee_service, "shopee_request", request)
    monkeypatch.setattr(shopee_service, "cache_mgr", ShopeeOrderCacheManager())
    return sent


@pytest.fixture
def mixed(pg_session_factory):
    """An open order of each marketplace, each with two packages."""
    with pg_session_factory() as db:
        add_user(db, "alice")
        add_order(db, SHOPEE_SN, tracking="T1")
        add_order(db, TIKTOK_SN, tracking="T2", source="tiktok", platform="tokopedia")
        for sn in (SHOPEE_SN, TIKTOK_SN):
            db.add(MarketplacePackage(order_sn=sn, package_number="SECOND"))
        db.commit()
    return pg_session_factory


def test_only_shopee_orders_are_refreshed_from_shopee(mixed):
    assert queries.local_active_order_sns() == [SHOPEE_SN]
    assert queries.multi_package_order_sns() == [SHOPEE_SN]


async def test_reconcile_packages_asks_shopee_for_its_own_orders(mixed, asked, monkeypatch):
    monkeypatch.setattr(reconcile_packages.redis_mgr, "close", AsyncMock())  # shared client
    await reconcile_packages.reconcile(queries.multi_package_order_sns())
    assert asked == [SHOPEE_SN]


async def test_a_number_that_slips_through_is_left_out_of_the_request(asked, caplog):
    with pytest.raises(shopee_service.ShopeeFetchFailed):  # the fake Shopee answers nothing
        await shopee_service.fetch_chunk_details([SHOPEE_SN, TIKTOK_SN])
    assert asked == [SHOPEE_SN]
    assert "shopee_foreign_order_sn" in caplog.text

    asked.clear()
    assert await shopee_service.fetch_chunk_details([TIKTOK_SN]) == ([], {}, set())
    assert asked == []


async def test_claiming_an_unknown_number_of_that_shape_never_asks_shopee(
    pg_session_factory, asked
):
    with pg_session_factory() as db:
        add_user(db, "alice")
        db.commit()
    assert await shopee_service._claim_after_lookup(TIKTOK_SN, "alice") is False
    assert asked == []


def test_shopee_never_overwrites_another_marketplaces_order(mixed, caplog):
    stored = queries.sync_shopee_orders_to_db(
        [([_detail(TIKTOK_SN, status="CANCELLED"), _detail(SHOPEE_SN)], {}, set())]
    )
    assert stored == []
    with mixed() as db:
        order = db.get(MarketplaceOrder, TIKTOK_SN)
        assert (order.status, order.source) == ("READY_TO_SHIP", "tiktok")
        assert db.get(MarketplaceOrder, SHOPEE_SN).status == "PROCESSED"  # the rest goes on
    assert "marketplace_order_conflict" in caplog.text


def test_both_marketplaces_are_worked_on_alike(mixed):
    assert queries.acquire_order(TIKTOK_SN, "alice") is True
    orders = shopee_service.build_shopee_order_responses(queries.get_shopee_order_data("alice"))
    assert [(o.order_sn, o.platform, o.delivery_option) for o in orders] == [
        (TIKTOK_SN, "tokopedia", None)
    ]


def test_a_listing_bom_applies_to_its_own_marketplace_only(pg_session_factory):
    """The same listing id on two marketplaces is two listings, in the payload and in the list of
    parts sold."""
    with pg_session_factory() as db:
        for sku in ("FROM-SHOPEE", "FROM-TIKTOK"):
            add_item(db, sku)
        add_order(db, SHOPEE_SN)
        add_order(db, TIKTOK_SN, source="tiktok", platform="tiktok_shop")
        for source, sku in (("shopee", "FROM-SHOPEE"), ("tiktok", "FROM-TIKTOK")):
            db.add(ListingBOM(source=source, listing_id="7"))
            db.flush()
            db.add(ListingBOMPart(source=source, listing_id="7", component_sku=sku))
        for sn in (SHOPEE_SN, TIKTOK_SN):
            db.add(MarketplaceOrderLine(order_sn=sn, item_id="7"))
        db.commit()
        orders = db.execute(select(MarketplaceOrder)).scalars().all()
        got = {o.order_sn: o.item_list[0].component_sku for o in build_order_responses(db, orders)}
    assert got == {SHOPEE_SN: "FROM-SHOPEE", TIKTOK_SN: "FROM-TIKTOK"}
    assert {p.sku: p.lines for p in queries.location_coverage(90).unrecorded} == {
        "FROM-SHOPEE": 1,
        "FROM-TIKTOK": 1,
    }


def test_migration_marks_stored_orders_as_shopees_and_guards_the_way_back(pg_url):
    from alembic import command
    from sqlalchemy import text

    engine = create_engine(pg_url)

    def run(sql):
        with engine.begin() as conn:
            result = conn.execute(text(sql))
            return [tuple(r) for r in result] if result.returns_rows else None

    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "8c1f5d3e7a92")
        run(
            "INSERT INTO marketplace.orders (order_sn, split_up, ship_by, status, done)"
            " VALUES ('S', false, now(), 'PROCESSED', false)"
        )
        command.upgrade(cfg, "9d2e6f4a8b13")
        assert run("SELECT source, platform FROM marketplace.orders") == [("shopee", "shopee")]
        run(
            "INSERT INTO marketplace.orders"
            " (order_sn, split_up, ship_by, status, done, source, platform)"
            " VALUES ('T', false, now(), 'PROCESSED', false, 'tiktok', 'tokopedia')"
        )
        with pytest.raises(RuntimeError, match="another marketplace"):
            command.downgrade(cfg, "8c1f5d3e7a92")
        run("DELETE FROM marketplace.orders WHERE order_sn = 'T'")
        command.downgrade(cfg, "8c1f5d3e7a92")
        assert run("SELECT order_sn FROM marketplace.orders") == [("S",)]
    finally:
        reset_schemas(engine)
        command.upgrade(alembic_config(pg_url), "head")
        engine.dispose()
