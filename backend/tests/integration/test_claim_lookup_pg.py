"""T12.1 / P-57: a claim the database misses stores the order from Shopee and claims it
(PostgreSQL). Shopee is faked at ``fetch_chunk_details``."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select

from src.exceptions import DomainException
from src.models import MarketplaceOrder, MarketplaceOrderLine
from src.services import queries, shopee_service
from src.services.managers.shopee_cache_manager import ShopeeOrderCacheManager

from .factories import add_user
from .test_sync_pg import _detail

SN = "251203LOOKUP01"


@pytest.fixture
def shopee(monkeypatch):
    """Shopee knows ``SN``; returns the list of chunks each call asked for."""
    monkeypatch.setattr(shopee_service, "cache_mgr", ShopeeOrderCacheManager())
    monkeypatch.setattr(shopee_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(shopee_service.conn_mgr, "send_to_user", AsyncMock())
    asked: list[list[str]] = []

    async def fetch(chunk):
        asked.append(list(chunk))
        await asyncio.sleep(0)
        return ([_detail(sn, status="READY_TO_SHIP") for sn in chunk if sn == SN], {}, set())

    monkeypatch.setattr(shopee_service, "fetch_chunk_details", fetch)
    return asked


def _rows(factory):
    with factory() as db:
        orders = db.execute(select(MarketplaceOrder.order_sn, MarketplaceOrder.owner_user)).all()
        items = db.execute(select(func.count()).select_from(MarketplaceOrderLine)).scalar_one()
        return [tuple(o) for o in orders], items


async def test_an_order_only_shopee_has_is_stored_and_claimed(pg_session_factory, shopee):
    with pg_session_factory() as db:
        add_user(db, "alice")
        db.commit()

    await shopee_service.acquire_order(SN, "alice")

    assert shopee == [[SN]]
    assert _rows(pg_session_factory) == ([(SN, "alice")], 1)
    assert [o.order_sn for o in queries.get_shopee_order_data("alice")] == [SN]


async def test_an_unknown_order_stores_nothing(pg_session_factory, shopee):
    with pytest.raises(DomainException) as exc:
        await shopee_service.acquire_order("251203NOTHERE1", "alice")
    assert exc.value.status_code == 404
    assert _rows(pg_session_factory) == ([], 0)


async def test_a_sync_storing_the_same_order_meanwhile_leaves_one_row(
    pg_session_factory, shopee, monkeypatch
):
    """The sync holds the lock while it stores the order; the lookup re-checks and claims
    without asking Shopee again, so there is no duplicate key."""
    with pg_session_factory() as db:
        add_user(db, "alice")
        db.commit()
    monkeypatch.setenv("MOCK_ORDER_BYPASS", "0")
    monkeypatch.setattr(shopee_service, "MOCK_ORDER_BYPASS", False)
    gate = asyncio.Event()

    async def sns(status, *_a):
        if status != "READY_TO_SHIP":
            return []
        await gate.wait()
        return [SN]

    monkeypatch.setattr(shopee_service, "fetch_sns_for_status", sns)
    sync = asyncio.create_task(shopee_service.sync_shopee_orders(False, None, "admin"))
    for _ in range(5):
        await asyncio.sleep(0)
    claim = asyncio.create_task(shopee_service.acquire_order(SN, "alice"))
    for _ in range(5):
        await asyncio.sleep(0)
    gate.set()
    await asyncio.gather(sync, claim)

    assert shopee == [[SN]]  # the sync's request only
    assert _rows(pg_session_factory) == ([(SN, "alice")], 1)


async def test_two_workers_claiming_the_same_new_order_get_one_holder(pg_session_factory, shopee):
    with pg_session_factory() as db:
        add_user(db, "alice")
        add_user(db, "bob")
        db.commit()

    results = await asyncio.gather(
        shopee_service.acquire_order(SN, "alice"),
        shopee_service.acquire_order(SN, "bob"),
        return_exceptions=True,
    )

    # Either may reach the lock first; exactly one holds the order, the other gets 409.
    winners = [user for user, r in zip(("alice", "bob"), results) if r is None]
    losers = [r for r in results if r is not None]
    assert len(winners) == 1
    assert len(losers) == 1 and isinstance(losers[0], DomainException)
    assert losers[0].status_code == 409
    assert shopee == [[SN]]
    assert _rows(pg_session_factory) == ([(SN, winners[0])], 1)
