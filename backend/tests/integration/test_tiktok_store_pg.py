"""T18.5: TikTok Shop orders in the shared tables, and the issues (PostgreSQL)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from src.models import (
    ListingBOM,
    ListingBOMPart,
    MarketplaceOrder,
    MarketplaceOrderIssue,
    MarketplaceOrderLine,
    MarketplacePackage,
    MarketplaceRecipient,
    OutboundItem,
)
from src.services import queries
from src.services.order_payload import build_order_responses
from src.services.tiktok import mapping as mp
from src.services.tiktok.mapping import map_order

from .factories import add_item, add_order, add_user

pytestmark = pytest.mark.integration

DEADLINE = int((datetime.now(UTC) + timedelta(days=1)).timestamp())
TT = "579000000000000001"


def tt(status="AWAITING_SHIPMENT", order_id=TT, **extra):
    base = {
        "id": order_id,
        "status": status,
        "commerce_platform": "TOKOPEDIA",
        "rts_sla_time": DEADLINE,
        "shipping_provider": "J&T Express",
        "delivery_option_name": "Instant",
        "buyer_message": "please wrap",
        "packages": [{"id": "PKG1"}],
        "line_items": [
            {
                "sku_id": "1729000000000000001",
                "product_id": "1729000000000000000",
                "seller_sku": "SKU-1",
                "package_id": "PKG1",
                "tracking_number": "JX1" if status != "AWAITING_SHIPMENT" else None,
                "package_status": "PROCESSING",
            }
        ]
        * 2,
        "recipient_address": {
            "name": "Buyer",
            "district_info": [{"address_level_name": "City", "address_name": "Bandung"}],
        },
    }
    return {**base, **extra}


def store(*orders, now=None):
    mapped = [m for m in (map_order(o) for o in orders) if m is not None]
    return queries.store_tiktok_orders(mapped, now)


def issues(db):
    return {
        (i.order_id, i.reason): i.resolved_at is None
        for i in db.execute(select(MarketplaceOrderIssue)).scalars()
    }


def test_a_new_order_is_stored_like_a_shopee_one(pg_session_factory):
    result = store(tt())
    assert (result.inserted, result.updated) == (1, 0)
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert order is not None
        assert (order.source, order.platform, order.status, order.marketplace_status) == (
            "tiktok",
            "tokopedia",
            "READY_TO_SHIP",
            "AWAITING_SHIPMENT",
        )
        assert (order.delivery_option, order.shipping_carrier, order.split_up) == (
            "Instant",
            "J&T Express",
            False,
        )
        line = db.execute(select(MarketplaceOrderLine)).scalar_one()
        assert (line.model_id, line.model_sku, line.model_quantity_purchased) == (
            "1729000000000000001",
            "SKU-1",
            2,
        )
        pkg = db.execute(select(MarketplacePackage)).scalar_one()
        assert (pkg.package_number, pkg.note) == ("PKG1", "please wrap")
        assert db.execute(select(MarketplaceRecipient.city)).scalar_one() == "Bandung"
        assert [o.order_sn for o in db.execute(queries.active_orders_query()).scalars()] == [TT]


def test_a_stored_order_resolves_its_items_through_a_tiktok_listing_bom(pg_session_factory):
    with pg_session_factory() as db:
        add_item(db, "PART")
        db.add(ListingBOM(source="tiktok", listing_id="1729000000000000001"))
        db.flush()
        db.add(
            ListingBOMPart(source="tiktok", listing_id="1729000000000000001", component_sku="PART")
        )
        db.commit()
    store(tt())
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        [response] = build_order_responses(db, [order])
    assert [line.component_sku for line in response.item_list] == ["PART"]


def test_status_changes_update_and_tell_the_owner(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "alice")
        db.commit()
    store(tt())
    with pg_session_factory() as db:
        db.get(MarketplaceOrder, TT).owner_user = "alice"
        db.commit()
    result = store(tt("CANCELLED"))
    assert result.updated == 1 and result.stale_owners == ["alice"]
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert (order.status, order.marketplace_status) == ("CANCELLED", "CANCELLED")
        assert db.execute(select(MarketplaceOrderLine)).scalars().all()  # replaced, not lost


def test_an_order_first_seen_already_gone_or_unpaid_is_not_stored(pg_session_factory):
    result = store(
        tt("COMPLETED"),
        tt("CANCELLED", order_id="579000000000000002"),
        tt("ON_HOLD", order_id="579000000000000003"),
    )
    assert (result.inserted, result.skipped) == (0, 3)
    with pg_session_factory() as db:
        assert db.execute(select(MarketplaceOrder)).scalars().all() == []


def test_no_deadline_is_an_issue_and_no_order(pg_session_factory):
    result = store(tt(rts_sla_time=None))
    assert (result.inserted, result.unstorable, result.issues_opened) == (0, 1, 1)
    with pg_session_factory() as db:
        assert db.get(MarketplaceOrder, TT) is None
        assert issues(db) == {(TT, mp.MISSING_DEADLINE): True}
    # The deadline arrives: stored, and the issue resolves.
    store(tt())
    with pg_session_factory() as db:
        assert db.get(MarketplaceOrder, TT) is not None
        assert issues(db) == {(TT, mp.MISSING_DEADLINE): False}


def test_an_unknown_status_is_stored_not_pickable_and_an_issue(pg_session_factory):
    store(tt("SOMETHING_NEW"))
    with pg_session_factory() as db:
        assert db.get(MarketplaceOrder, TT).status == mp.NEEDS_ATTENTION
        assert db.execute(queries.active_orders_query()).scalars().all() == []
        assert issues(db) == {(TT, mp.UNKNOWN_STATUS): True}
    assert queries.open_tiktok_order_ids() == [TT]
    # The same issue seen again is one row, still open; a known status resolves it.
    store(tt("SOMETHING_NEW"))
    store(tt())
    with pg_session_factory() as db:
        assert issues(db) == {(TT, mp.UNKNOWN_STATUS): False}
        assert len(db.execute(queries.active_orders_query()).scalars().all()) == 1


def test_an_unfamiliar_platform_is_stored_and_pickable(pg_session_factory):
    store(tt(commerce_platform="TIKTOK_SHOP_APP"))
    with pg_session_factory() as db:
        assert db.get(MarketplaceOrder, TT).platform == "TIKTOK_SHOP_APP"
        assert len(db.execute(queries.active_orders_query()).scalars().all()) == 1
        assert issues(db) == {(TT, mp.UNKNOWN_PLATFORM): True}


def test_a_number_shopee_owns_is_an_issue_and_never_overwritten(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, TT, status="PROCESSED")
        db.commit()
    result = store(tt("CANCELLED"))
    assert (result.conflicts, result.updated) == (1, 0)
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert (order.source, order.status) == ("shopee", "PROCESSED")
        assert issues(db) == {(TT, mp.NUMBER_CONFLICT): True}


def test_a_package_the_order_no_longer_lists_is_superseded(pg_session_factory):
    store(tt("AWAITING_COLLECTION"))
    moved = tt("AWAITING_COLLECTION", packages=[{"id": "PKG2"}])
    for line in moved["line_items"]:
        line["package_id"] = "PKG2"
    store(moved)
    with pg_session_factory() as db:
        rows = {
            p.package_number: p.superseded_at is not None
            for p in db.execute(select(MarketplacePackage)).scalars()
        }
    assert rows == {"PKG1": True, "PKG2": False}


def test_a_missing_tracking_number_keeps_the_stored_one(pg_session_factory):
    store(tt("AWAITING_COLLECTION"))
    later = tt("IN_TRANSIT")
    for line in later["line_items"]:
        line["tracking_number"] = None
    store(later)
    with pg_session_factory() as db:
        assert db.execute(select(MarketplacePackage.tracking_number)).scalar_one() == "JX1"


def test_an_open_scan_closes_when_its_order_ships(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "operator")
        db.add(OutboundItem(content="JX1", owner_user="operator", created_at=datetime.now(UTC)))
        db.commit()
    store(tt("AWAITING_COLLECTION"))
    assert queries.close_shipped_outbound()["outbound"] == 0
    store(tt("IN_TRANSIT"))
    closed = queries.close_shipped_outbound()
    assert (closed["outbound"], closed["orders_done"]) == (1, 1)
    with pg_session_factory() as db:
        assert db.get(MarketplaceOrder, TT).done is True


def test_buyer_data_past_retention_is_not_stored_again(pg_session_factory):
    store(tt())
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        order.done, order.done_at = True, datetime.now(UTC) - timedelta(days=400)
        db.execute(select(MarketplaceRecipient)).scalar_one().name = None
        db.commit()
    store(tt(recipient_address={"name": "Again"}, buyer_message="again"))
    with pg_session_factory() as db:
        assert db.execute(select(MarketplaceRecipient.name)).scalar_one() is None
        assert db.execute(select(MarketplacePackage.note)).scalar_one() is None


def test_open_orders_tiktok_no_longer_returns_are_issues_until_read_again(pg_session_factory):
    store(tt())
    assert queries.record_tiktok_not_found([TT]) == 1
    assert queries.record_tiktok_not_found([TT]) == 0  # still open: not opened twice
    with pg_session_factory() as db:
        assert issues(db) == {(TT, mp.NOT_FOUND): True}
    store(tt())
    with pg_session_factory() as db:
        assert issues(db) == {(TT, mp.NOT_FOUND): False}


def test_shopee_orders_are_not_read_again_from_tiktok(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, "261211SHOPEE01")
        db.commit()
    store(tt(), tt("IN_TRANSIT", order_id="579000000000000002"))
    assert queries.open_tiktok_order_ids() == [TT]


async def test_a_scanned_tiktok_order_is_fetched_stored_and_claimed(
    pg_session_factory, monkeypatch
):
    """T18.6: the whole claim path with the real store, TikTok answered by a stub."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from src.services import shopee_service
    from src.services.managers.shopee_cache_manager import ShopeeOrderCacheManager
    from src.services.tiktok import sync as sy
    from src.services.tiktok.tokens import TikTokAuth

    with pg_session_factory() as db:
        add_user(db, "alice")
        db.commit()

    class Tokens:
        async def current(self, client):
            return TikTokAuth("AT", "RT", 2_000_000_000, 2_000_000_000, "7", "c")

    class Client:
        async def get_orders(self, token, cipher, ids):
            return [tt()] if ids == [TT] else []

    monkeypatch.setattr(sy, "sync_mode", lambda: sy.ON)
    monkeypatch.setattr(sy, "_app_sync", lambda: SimpleNamespace(tokens=Tokens(), client=Client()))
    monkeypatch.setattr(sy.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(sy.conn_mgr, "send_to_user", AsyncMock())
    monkeypatch.setattr(shopee_service, "cache_mgr", ShopeeOrderCacheManager())
    monkeypatch.setattr(
        shopee_service, "fetch_chunk_details", AsyncMock(side_effect=AssertionError)
    )

    await shopee_service.acquire_order(TT, "alice")
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert (order.owner_user, order.source, order.platform) == ("alice", "tiktok", "tokopedia")


# --- order times (T19.3, P-290; delta round 5) ------------------------------------------------

CREATE, PAID = 1797063564, 1797063597
HOLD_END = PAID + 502


def test_tiktok_ready_at_is_the_update_that_ended_the_hold_and_stays(pg_session_factory):
    now = datetime(2026, 12, 12, 8, 30, tzinfo=UTC)
    store(tt(create_time=CREATE, paid_time=PAID, update_time=HOLD_END), now=now)
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert order is not None
        assert order.marketplace_created_at == datetime.fromtimestamp(CREATE, UTC)
        assert order.paid_at == datetime.fromtimestamp(PAID, UTC)
        assert order.ready_at == datetime.fromtimestamp(HOLD_END, UTC)
        assert order.first_seen_at == now
    # shipped later: a new update_time, ready_at stays
    store(
        tt("AWAITING_COLLECTION", create_time=CREATE, paid_time=PAID, update_time=HOLD_END + 9000)
    )
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert order is not None
        assert order.ready_at == datetime.fromtimestamp(HOLD_END, UTC)
        assert order.first_seen_at == now


def test_tiktok_cod_and_an_order_first_seen_later(pg_session_factory):
    cod = "579000000000000002"
    late = "579000000000000003"
    store(
        tt(order_id=cod, create_time=CREATE, update_time=CREATE + 507),
        tt(
            "AWAITING_COLLECTION",
            order_id=late,
            create_time=CREATE,
            paid_time=PAID,
            update_time=PAID + 9000,
        ),
    )
    with pg_session_factory() as db:
        cod_row = db.get(MarketplaceOrder, cod)
        late_row = db.get(MarketplaceOrder, late)
        assert cod_row is not None and late_row is not None
        assert cod_row.paid_at is None
        assert cod_row.ready_at == datetime.fromtimestamp(CREATE + 507, UTC)
        assert late_row.ready_at == datetime.fromtimestamp(PAID, UTC)


def test_the_payload_carries_the_times_and_the_cutoff_flag(pg_session_factory):
    # 17:29:59 WIB: after the 17:00 cut-off
    store(tt(create_time=1797071388, paid_time=1797071399, update_time=1797071399 + 502))
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, TT)
        assert order is not None
        [payload] = build_order_responses(db, [order])
    assert payload.ready_at == datetime.fromtimestamp(1797071399 + 502, UTC)
    assert payload.paid_at is not None and payload.first_seen_at is not None
    assert payload.after_cutoff is True
