"""T12.4 (P-64–P-68): takeover, release and reassign move an order with its order picks
(PostgreSQL). Stock never changes; task picks never move."""

import threading
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from src.exceptions import DomainException
from src.models import AuditLog, PickItemEntry, MarketplaceOrder, Stock
from src.services import queries, shopee_service
from src.services.queries import tasks
from src.services.queries.pick_items import PickQuantityError

from .factories import add_item, add_order, add_stock, add_user

SKU = "A01_001"
OTHER_SKU = "A01_002"
ORDER = "260101TAKE01"


@pytest.fixture(params=["multi", "single"])
def mode(request, monkeypatch):
    monkeypatch.setenv("STOCK_LOCATION_MODE", request.param)
    monkeypatch.setenv("STOCK_STRICT", "0")
    return request.param


@pytest.fixture
def frames(monkeypatch):
    sent = AsyncMock()
    monkeypatch.setattr(shopee_service.conn_mgr, "send_to_user", sent)
    monkeypatch.setattr(shopee_service.conn_mgr, "broadcast", AsyncMock())
    return sent


def _seed(factory, owner="alice", done=False):
    with factory() as db:
        for name in ("alice", "bob", "carol"):
            add_user(db, name)
        add_user(db, "boss", scope="admin")
        add_item(db, SKU, name="Flour")
        add_item(db, OTHER_SKU, name="Sugar")
        add_stock(db, SKU, 20, "R1")
        add_stock(db, OTHER_SKU, 20, "R2")
        add_order(db, ORDER, owner=owner, done=done)
        db.commit()


def _owner(factory):
    with factory() as db:
        return db.get(MarketplaceOrder, ORDER).owner_user


def _picks(factory):
    """{(order_sn or 'task', sku): owner}."""
    with factory() as db:
        rows = db.execute(select(PickItemEntry).order_by(PickItemEntry.id)).scalars()
        return [(e.order_sn or "task", e.sku, e.qty, e.owner_user) for e in rows]


def _stock(factory):
    with factory() as db:
        return sorted((s.sku, s.stock) for s in db.execute(select(Stock)).scalars())


def _audit(factory):
    with factory() as db:
        return [
            (a.actor, a.action, a.target, a.inputs)
            for a in db.execute(select(AuditLog).order_by(AuditLog.id)).scalars()
        ]


async def test_a_takeover_moves_the_order_and_only_its_order_picks(
    pg_session_factory, mode, frames
):
    _seed(pg_session_factory)
    queries.pick_for_order(ORDER, SKU, 3, "alice")
    task = tasks.create_pick_task([(OTHER_SKU, 1)], "alice", "boss")
    tasks.pick_for_task(task.id, "alice", OTHER_SKU, 1)
    stock_before = _stock(pg_session_factory)

    result = await shopee_service.take_over_order(ORDER, "bob")

    assert result == {"order_sn": ORDER, "owner_user": "bob", "previous_owner": "alice"}
    assert _owner(pg_session_factory) == "bob"
    assert _picks(pg_session_factory) == [(ORDER, SKU, 3, "bob"), ("task", OTHER_SKU, 1, "alice")]
    assert _stock(pg_session_factory) == stock_before
    assert _audit(pg_session_factory) == [
        ("bob", "order.take_over", ORDER, {"order_sn": ORDER, "from": "alice", "to": "bob"})
    ]
    told = {c.kwargs["username"] for c in frames.await_args_list}
    assert told == {"alice", "bob"}


async def test_the_new_holder_works_on_the_earlier_picks(pg_session_factory, mode, frames):
    _seed(pg_session_factory)
    queries.pick_for_order(ORDER, SKU, 3, "alice")
    await shopee_service.take_over_order(ORDER, "bob")

    queries.pick_for_order(ORDER, SKU, 2, "bob")  # adds to the moved entry, no second one
    assert _picks(pg_session_factory) == [(ORDER, SKU, 5, "bob")]
    queries.unassign_from_order(ORDER, SKU, 5, "bob")
    assert _picks(pg_session_factory) == []

    # The old holder can no longer touch it.
    for call in (queries.pick_for_order, queries.unassign_from_order):
        with pytest.raises(LookupError) as exc:
            call(ORDER, SKU, 1, "alice")
        assert exc.value.code == "order_not_claimed"


async def test_a_takeover_of_an_unclaimed_or_own_order(pg_session_factory, frames):
    _seed(pg_session_factory, owner=None)
    assert (await shopee_service.take_over_order(ORDER, "bob"))["previous_owner"] is None
    assert _owner(pg_session_factory) == "bob"
    frames.reset_mock()
    again = await shopee_service.take_over_order(ORDER, "bob")
    assert again == {"order_sn": ORDER, "owner_user": "bob", "previous_owner": "bob"}
    frames.assert_not_awaited()  # nothing changed, nobody is told
    assert [a[1] for a in _audit(pg_session_factory)] == ["order.take_over"]


@pytest.mark.parametrize(
    "call",
    [
        lambda: shopee_service.take_over_order(ORDER, "bob"),
        lambda: shopee_service.release_order(ORDER, "boss"),
        lambda: shopee_service.reassign_order(ORDER, "bob", "boss"),
    ],
)
async def test_a_completed_order_is_409_and_an_unknown_one_404(pg_session_factory, frames, call):
    _seed(pg_session_factory, done=True)
    with pytest.raises(DomainException) as exc:
        await call()
    assert (exc.value.status_code, exc.value.code) == (409, "order_completed")
    assert _owner(pg_session_factory) == "alice"

    with pg_session_factory() as db:
        db.delete(db.get(MarketplaceOrder, ORDER))
        db.commit()
    with pytest.raises(DomainException) as exc:
        await call()
    assert (exc.value.status_code, exc.value.code) == (404, "order_not_found")


def test_two_takeovers_at_once_leave_one_holder(pg_session_factory, mode):
    _seed(pg_session_factory)
    queries.pick_for_order(ORDER, SKU, 2, "alice")
    barrier = threading.Barrier(2)

    def take(user):
        barrier.wait()
        queries.transfer_order(ORDER, user)

    threads = [threading.Thread(target=take, args=(u,)) for u in ("bob", "carol")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    holder = _owner(pg_session_factory)
    assert holder in {"bob", "carol"}
    assert _picks(pg_session_factory) == [(ORDER, SKU, 2, holder)]


async def test_release_is_refused_while_the_order_has_picks(pg_session_factory, mode, frames):
    _seed(pg_session_factory)
    queries.pick_for_order(ORDER, SKU, 1, "alice")
    with pytest.raises(DomainException) as exc:
        await shopee_service.release_order(ORDER, "boss")
    assert (exc.value.status_code, exc.value.code, exc.value.params) == (
        409,
        "order_has_picks",
        {"count": 1},
    )
    assert _owner(pg_session_factory) == "alice"

    queries.unassign_from_order(ORDER, SKU, 1, "alice")  # an emptied entry is deleted
    result = await shopee_service.release_order(ORDER, "boss")
    assert result == {"order_sn": ORDER, "owner_user": None, "previous_owner": "alice"}
    assert _owner(pg_session_factory) is None
    assert _audit(pg_session_factory)[-1][:2] == ("boss", "order.release")


async def test_reassign_moves_the_picks_to_a_worker_only(pg_session_factory, mode, frames):
    _seed(pg_session_factory)
    queries.pick_for_order(ORDER, SKU, 2, "alice")
    result = await shopee_service.reassign_order(ORDER, "carol", "boss")
    assert result["owner_user"] == "carol"
    assert _picks(pg_session_factory) == [(ORDER, SKU, 2, "carol")]
    assert _audit(pg_session_factory)[-1] == (
        "boss",
        "order.reassign",
        ORDER,
        {"order_sn": ORDER, "from": "alice", "to": "carol"},
    )

    for who in ("boss", "nobody"):
        with pytest.raises(DomainException) as exc:
            await shopee_service.reassign_order(ORDER, who, "boss")
        assert (exc.value.status_code, exc.value.code) == (404, "worker_not_found")
    assert _owner(pg_session_factory) == "carol"


def test_an_over_unassign_after_a_takeover_is_still_refused(pg_session_factory, mode):
    _seed(pg_session_factory)
    queries.pick_for_order(ORDER, SKU, 1, "alice")
    queries.transfer_order(ORDER, "bob")
    with pytest.raises(PickQuantityError):
        queries.unassign_from_order(ORDER, SKU, 2, "bob")
