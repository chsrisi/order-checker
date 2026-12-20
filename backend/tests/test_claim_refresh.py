"""T12.1 (SHOPEE_CLAIM_DELTA CQ1, P-56, P-57): a refresh that waits on a running sync still
fetches, and a claim the database misses asks Shopee for that one order."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from src.exceptions import CodedHTTPException, DomainException, with_code
from src.services import shopee_service
from src.services.managers.shopee_cache_manager import ShopeeOrderCacheManager

NO_CLOSE = {"outbound": 0, "orders_done": 0, "owners": []}


@pytest.fixture
def cache(monkeypatch):
    """A fresh cache manager, so no other test's sync counts."""
    fresh = ShopeeOrderCacheManager()
    monkeypatch.setattr(shopee_service, "cache_mgr", fresh)
    return fresh


@pytest.fixture
def frames(monkeypatch):
    sent = AsyncMock()
    monkeypatch.setattr(shopee_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(shopee_service.conn_mgr, "send_to_user", sent)
    return sent


def _wire_lists(monkeypatch, shopee_has, slow_first=None):
    """Shopee lists ``shopee_has`` (read when the list is fetched). Returns the lists each sync
    fetched. With ``slow_first``, the first sync waits on that event after reading its list."""
    monkeypatch.setenv("MOCK_ORDER_BYPASS", "0")
    monkeypatch.setattr(shopee_service, "MOCK_ORDER_BYPASS", False)
    monkeypatch.setattr(shopee_service.queries, "local_active_order_sns", lambda exclude: [])
    monkeypatch.setattr(shopee_service, "_orders_visible_to", lambda *_: [])
    seen: list[list[str]] = []

    async def fake_sns(status, *_a):
        if status != "READY_TO_SHIP":
            return []
        snapshot = sorted(shopee_has)
        first = not seen
        seen.append(snapshot)
        if first and slow_first is not None:
            await slow_first.wait()
        return snapshot

    monkeypatch.setattr(shopee_service, "fetch_sns_for_status", fake_sns)
    monkeypatch.setattr(
        shopee_service, "fetch_chunk_details", AsyncMock(return_value=([], {}, set()))
    )
    monkeypatch.setattr(shopee_service.queries, "sync_shopee_orders_to_db", lambda c: [])
    monkeypatch.setattr(shopee_service.queries, "close_shipped_outbound", lambda: NO_CLOSE)
    return seen


async def _settle():
    for _ in range(5):
        await asyncio.sleep(0)


# --- P-56: refresh=true behind a running sync -------------------------------------------------


async def test_a_refresh_waiting_on_a_running_sync_fetches_again(monkeypatch, cache, frames):
    shopee_has = {"OLD"}
    gate = asyncio.Event()
    seen = _wire_lists(monkeypatch, shopee_has, slow_first=gate)

    auto = asyncio.create_task(shopee_service.sync_shopee_orders(False, None, "admin"))
    await _settle()  # the auto-sync has read its list: only OLD
    shopee_has.add("NEW")  # the worker's order appears on Shopee
    user = asyncio.create_task(shopee_service.sync_shopee_orders(True, "op", "client"))
    await _settle()
    gate.set()
    await asyncio.gather(auto, user)

    assert seen == [["OLD"], ["NEW", "OLD"]]


async def test_a_sync_that_started_after_the_refresh_still_counts(monkeypatch, cache, frames):
    seen = _wire_lists(monkeypatch, {"A"})
    async with cache.lock:  # something else holds the lock, no sync has run
        first = asyncio.create_task(shopee_service.sync_shopee_orders(True, "op1", "client"))
        second = asyncio.create_task(shopee_service.sync_shopee_orders(True, "op2", "client"))
        await _settle()
    await asyncio.gather(first, second)

    assert len(seen) == 1  # the second refresh was asked before the first's sync started


async def test_a_failed_sync_never_counts_for_a_waiting_refresh(monkeypatch, cache, frames):
    seen = _wire_lists(monkeypatch, {"A"})
    failure = CodedHTTPException(502, "Failed", code="shopee_fetch_failed")
    calls = {"n": 0}

    async def chunk(sns):
        calls["n"] += 1
        if calls["n"] == 1:
            raise failure
        return ([], {}, set())

    monkeypatch.setattr(shopee_service, "fetch_chunk_details", chunk)
    async with cache.lock:
        first = asyncio.create_task(shopee_service.sync_shopee_orders(True, "op1", "client"))
        second = asyncio.create_task(shopee_service.sync_shopee_orders(True, "op2", "client"))
        await _settle()
    results = await asyncio.gather(first, second, return_exceptions=True)

    assert results[0] is failure
    assert results[1] == []
    assert len(seen) == 2


async def test_without_refresh_a_fresh_cache_still_short_cuts(monkeypatch, cache, frames):
    seen = _wire_lists(monkeypatch, {"A"})
    await shopee_service.sync_shopee_orders(False, "op", "client")
    await shopee_service.sync_shopee_orders(False, "op", "client")
    assert len(seen) == 1
    await shopee_service.sync_shopee_orders(True, "op", "client")
    assert len(seen) == 2


# --- P-57: one-order lookup on a missed claim --------------------------------------------------

SN = "251203ABCDEFGH"


class FakeDb:
    """The claim and upsert queries over a dict ``sn -> owner``."""

    def __init__(self, stored_by_sync=False, holder=None):
        self.rows: dict[str, str | None] = {}
        self.stored: list = []
        self.stored_by_sync = stored_by_sync
        self.holder = holder

    def acquire(self, order_sn, username):
        if self.stored_by_sync and order_sn not in self.rows and len(self.claims) == 1:
            self.rows[order_sn] = self.holder  # a sync stored it while the claim waited
        self.claims.append(order_sn)
        if order_sn not in self.rows:
            return False
        if self.rows[order_sn] not in (None, username):
            raise with_code(
                ValueError("Order is already assigned to another operator"),
                "order_claimed_by_other",
            )
        self.rows[order_sn] = username
        return True

    def store(self, chunks):
        self.stored.append(chunks)
        for details, _, _ in chunks:
            for d in details:
                self.rows.setdefault(d.order_sn, None)
        return ["old-holder"]

    claims: list


def _detail(sn=SN, status="READY_TO_SHIP"):
    from types import SimpleNamespace

    return SimpleNamespace(order_sn=sn, order_status=status)


@pytest.fixture
def db(monkeypatch, cache, frames):
    fake = FakeDb()
    fake.claims = []
    monkeypatch.setattr(shopee_service.queries, "acquire_order", fake.acquire)
    monkeypatch.setattr(shopee_service.queries, "sync_shopee_orders_to_db", fake.store)
    monkeypatch.setattr(shopee_service.queries, "order_for_tracking", lambda code: None)
    return fake


def _shopee(monkeypatch, result):
    asked = []

    async def fetch(chunk):
        asked.append(list(chunk))
        if isinstance(result, BaseException):
            raise result
        return result

    monkeypatch.setattr(shopee_service, "fetch_chunk_details", fetch)
    return asked


def _events(caplog):
    return [(r.event, getattr(r, "found", None)) for r in caplog.records if hasattr(r, "event")]


async def _acquire_404():
    with pytest.raises(DomainException) as exc:
        await shopee_service.acquire_order(SN, "op")
    assert exc.value.status_code == 404 and exc.value.code == "order_not_found"


async def test_an_order_shopee_has_is_stored_and_claimed(monkeypatch, db, frames, caplog):
    caplog.set_level("INFO")
    asked = _shopee(monkeypatch, ([_detail()], {}, set()))

    await shopee_service.acquire_order(SN, "op")

    assert asked == [[SN]]
    assert db.rows == {SN: "op"}
    assert ("shopee.claim_lookup", True) in _events(caplog)
    sent_to = [c.kwargs.get("username") for c in frames.await_args_list]
    assert "old-holder" in sent_to and "op" in sent_to


async def test_an_order_shopee_does_not_know_is_404_and_nothing_stored(monkeypatch, db, caplog):
    caplog.set_level("INFO")
    _shopee(monkeypatch, shopee_service.ShopeeFetchFailed("Failed", "error_not_found"))
    await _acquire_404()
    assert db.stored == []
    assert ("shopee.claim_lookup", False) in _events(caplog)


async def test_an_empty_answer_is_404(monkeypatch, db):
    _shopee(monkeypatch, ([], {}, set()))
    await _acquire_404()
    assert db.stored == []


@pytest.mark.parametrize(
    "failure",
    [
        shopee_service.ShopeeFetchFailed("Failed", "error_server"),
        shopee_service.ShopeeFetchFailed("Failed"),
        CodedHTTPException(503, "dead", code="shopee_reauth_required"),
        RuntimeError("boom"),
    ],
)
async def test_a_shopee_failure_is_404_logged_and_leaves_the_circuit(
    monkeypatch, db, cache, caplog, failure
):
    _shopee(monkeypatch, failure)
    await _acquire_404()
    assert db.stored == []
    assert ("shopee.claim_lookup.failed", None) in _events(caplog)
    assert not cache.is_token_fatal()


async def test_an_open_circuit_answers_404_without_asking(monkeypatch, db, cache, caplog):
    cache.set_token_fatal()
    asked = _shopee(monkeypatch, ([_detail()], {}, set()))
    await _acquire_404()
    assert asked == []
    assert ("shopee.claim_lookup.failed", None) in _events(caplog)


@pytest.mark.parametrize("scan", ["SKU-0001", "12345", "251203abcdefgh", "251203ABC DEF", ""])
async def test_a_scan_that_is_not_an_order_number_is_never_sent(monkeypatch, db, scan):
    asked = _shopee(monkeypatch, ([_detail(scan)], {}, set()))
    with pytest.raises(DomainException) as exc:
        await shopee_service.acquire_order(scan, "op")
    assert exc.value.status_code == 404
    assert asked == []


async def test_an_order_a_sync_stored_meanwhile_is_claimed_without_asking(monkeypatch, db, caplog):
    caplog.set_level("INFO")
    db.stored_by_sync = True
    asked = _shopee(monkeypatch, ([_detail()], {}, set()))
    await shopee_service.acquire_order(SN, "op")
    assert asked == []
    assert db.rows == {SN: "op"}


async def test_an_order_another_worker_claimed_meanwhile_is_409(monkeypatch, db):
    db.stored_by_sync, db.holder = True, "other"
    _shopee(monkeypatch, ([_detail()], {}, set()))
    with pytest.raises(DomainException) as exc:
        await shopee_service.acquire_order(SN, "op")
    assert exc.value.status_code == 409 and exc.value.code == "order_claimed_by_other"


@pytest.mark.parametrize("status", ["SHIPPED", "CANCELLED", "COMPLETED", "UNPAID"])
async def test_an_order_no_longer_open_is_stored_but_not_claimed(monkeypatch, db, status):
    _shopee(monkeypatch, ([_detail(status=status)], {}, set()))
    await _acquire_404()
    assert db.rows == {SN: None}


async def test_the_lookup_waits_for_a_running_sync(monkeypatch, db, cache):
    asked = _shopee(monkeypatch, ([_detail()], {}, set()))
    async with cache.lock:
        claim = asyncio.create_task(shopee_service.acquire_order(SN, "op"))
        await asyncio.sleep(0.1)  # long enough for the claim's database thread to return
        assert asked == [] and not claim.done()
    await claim
    assert asked == [[SN]]


async def test_a_failed_detail_answer_keeps_shopees_error(monkeypatch):
    from src.models import ShopeeResponse

    reply = ShopeeResponse(
        error="error_not_found", message="the order is not found.", request_id="r"
    )
    monkeypatch.setattr(shopee_service, "shopee_request", AsyncMock(return_value=reply))
    with pytest.raises(shopee_service.ShopeeFetchFailed) as exc:
        await shopee_service.fetch_chunk_details([SN])
    assert exc.value.shopee_error == "error_not_found"
    assert exc.value.status_code == 502 and exc.value.code == "shopee_fetch_failed"
