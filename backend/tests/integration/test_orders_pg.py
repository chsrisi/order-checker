from datetime import UTC, datetime, timedelta

from src.services import queries

from .factories import add_order, add_user


def test_active_orders_keep_late_orders(pg_session_factory):
    """V2_ORDERS_DELTA F4: a late order (ship-by passed) stays active until its Shopee status
    leaves READY_TO_SHIP / PROCESSED / RETRY_SHIP or it is closed; the sync refreshes open
    orders of any age (F-M2), so the old ship-by cutoff only hid late work."""
    now = datetime.now(UTC)
    with pg_session_factory() as db:
        add_order(db, "260101LATE", ship_by=now - timedelta(days=3))
        add_order(db, "260101FUTURE", ship_by=now + timedelta(hours=1))
        add_order(db, "260101DONE", ship_by=now + timedelta(hours=1), done=True)
        add_order(db, "260101SHIPPED", ship_by=now - timedelta(days=3), status="SHIPPED")
        db.commit()

    sns = {o.order_sn for o in queries.get_all_shopee_order_data()}
    assert sns == {"260101LATE", "260101FUTURE"}


def _owner(factory, order_sn):
    from src.models import MarketplaceOrder

    with factory() as db:
        return db.get(MarketplaceOrder, order_sn).owner_user


def test_claim_unowned_and_reclaim_own_order(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "alice")
        add_order(db, "260101CLAIM")
        db.commit()
    assert queries.acquire_order("260101CLAIM", "alice") is True
    assert queries.acquire_order("260101CLAIM", "alice") is True  # idempotent for owner
    assert _owner(pg_session_factory, "260101CLAIM") == "alice"


def test_claim_missing_order_returns_false(pg_session_factory):
    assert queries.acquire_order("NOPE", "alice") is False


def test_claim_owned_or_done_order_is_rejected(pg_session_factory):
    import pytest

    with pg_session_factory() as db:
        add_user(db, "alice")
        add_user(db, "bob")
        add_order(db, "260101OWNED", owner="bob")
        add_order(db, "260101DONE", done=True)
        db.commit()
    with pytest.raises(ValueError, match="another operator") as held:
        queries.acquire_order("260101OWNED", "alice")
    assert (held.value.code, held.value.params) == (
        "order_claimed_by_other",
        {"owner": "bob", "order_sn": "260101OWNED"},
    )
    with pytest.raises(ValueError, match="already completed"):
        queries.acquire_order("260101DONE", "alice")
    assert _owner(pg_session_factory, "260101OWNED") == "bob"
    assert _owner(pg_session_factory, "260101DONE") is None


def test_concurrent_claims_have_exactly_one_winner(pg_session_factory):
    """Two sessions race: the conditional UPDATE serialises on the row lock."""
    import threading

    with pg_session_factory() as db:
        for i in range(8):
            add_user(db, f"op{i}")
        add_order(db, "260101RACE")
        db.commit()

    barrier = threading.Barrier(8)
    results: dict[str, object] = {}

    def claim(user):
        barrier.wait()
        try:
            results[user] = queries.acquire_order("260101RACE", user)
        except ValueError as exc:
            results[user] = exc

    threads = [threading.Thread(target=claim, args=(f"op{i}",)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    winners = [u for u, r in results.items() if r is True]
    assert len(winners) == 1
    assert _owner(pg_session_factory, "260101RACE") == winners[0]
    assert all(isinstance(r, ValueError) for u, r in results.items() if u not in winners)


async def test_http_orders_are_scoped_to_the_operator(pg_session_factory, monkeypatch):
    """T2.8 / A-9: operators get only their own claimed orders over HTTP, admins get all."""
    from src.services import shopee_service

    with pg_session_factory() as db:
        add_user(db, "alice")
        add_user(db, "bob")
        add_order(db, "260101ALICE", owner="alice")
        add_order(db, "260101BOB", owner="bob")
        add_order(db, "260101FREE")
        db.commit()
    monkeypatch.setattr(shopee_service.cache_mgr, "is_valid", lambda: True)

    alice = await shopee_service.sync_shopee_orders(False, "alice", "client")
    admin = await shopee_service.sync_shopee_orders(False, "boss", "admin")
    assert [o.order_sn for o in alice] == ["260101ALICE"]
    assert {o.order_sn for o in admin} == {"260101ALICE", "260101BOB", "260101FREE"}


def test_a_tracking_number_names_its_order(pg_session_factory):
    """2026-12-19: a TikTok Shop / Tokopedia regular label holds only the courier's tracking
    number. An open order wins over a done one; the same number on two open orders names none."""
    with pg_session_factory() as db:
        add_order(db, "579000000000000001", tracking="JX111")
        add_order(db, "579000000000000002", tracking="JX222", done=True)
        add_order(db, "579000000000000003", tracking="JX222")
        add_order(db, "579000000000000004", tracking="JX333")
        add_order(db, "579000000000000005", tracking="JX333")
        add_order(db, "579000000000000006", tracking="JX444", done=True)
        db.commit()
    assert queries.order_for_tracking("JX111") == "579000000000000001"
    assert queries.order_for_tracking("JX222") == "579000000000000003"
    assert queries.order_for_tracking("JX333") is None
    assert queries.order_for_tracking("JX444") == "579000000000000006"  # its claim says "completed"
    assert queries.order_for_tracking("JX999") is None
    assert queries.order_for_tracking("jx111") is None  # exact, as scanned


async def test_a_claim_by_tracking_number_claims_the_order_and_names_it(pg_session_factory):
    from unittest.mock import AsyncMock

    import pytest

    from src.exceptions import DomainException
    from src.services import shopee_service

    with pg_session_factory() as db:
        add_user(db, "alice")
        add_user(db, "bob")
        add_order(db, "579000000000000001", tracking="JX111")
        add_order(db, "579000000000000002", tracking="JX222", owner="bob")
        db.commit()
    shopee_service.conn_mgr.send_to_user = AsyncMock()
    shopee_service.conn_mgr.broadcast = AsyncMock()
    assert await shopee_service.acquire_order("JX111", "alice") == "579000000000000001"
    assert _owner(pg_session_factory, "579000000000000001") == "alice"
    with pytest.raises(DomainException) as held:
        await shopee_service.acquire_order("JX222", "alice")
    assert held.value.code == "order_claimed_by_other"
    assert held.value.params == {"owner": "bob", "order_sn": "579000000000000002"}
