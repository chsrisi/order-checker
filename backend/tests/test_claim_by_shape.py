"""T18.6 (P-281): a claim the database missed asks the marketplace the code's shape names, and
only that one."""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.exceptions import DomainException
from src.services import queries, shopee_service
from src.services.managers.shopee_cache_manager import ShopeeOrderCacheManager
from src.services.tiktok import sync as sy
from src.services.tiktok.client import TikTokApiError
from src.services.tiktok.tokens import TikTokAuth

SHOPEE_SN = "251203ABCDEFGH"
TIKTOK_ID = "579000000000000001"


@pytest.fixture
def world(monkeypatch):
    """Nothing stored at first; records who was asked and what got claimed."""
    asked = {"shopee": [], "tiktok": []}
    stored: set[str] = set()
    claims: list[str] = []
    monkeypatch.setattr(shopee_service, "cache_mgr", ShopeeOrderCacheManager())
    monkeypatch.setattr(shopee_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(shopee_service.conn_mgr, "send_to_user", AsyncMock())

    def acquire(order_sn, username):
        claims.append(order_sn)
        return order_sn in stored

    async def shopee_fetch(chunk):
        asked["shopee"].append(list(chunk))
        return ([], {}, set())

    async def tiktok_lookup(order_id):
        asked["tiktok"].append(order_id)
        answer = world_state["tiktok"]
        if answer is not None and answer.status is not None:
            stored.add(order_id)
        return answer

    world_state = {"tiktok": None}
    tracking: dict[str, str] = {}  # courier tracking number -> stored order
    monkeypatch.setattr(shopee_service.queries, "acquire_order", acquire)
    monkeypatch.setattr(shopee_service.queries, "order_for_tracking", tracking.get)
    monkeypatch.setattr(shopee_service, "fetch_chunk_details", shopee_fetch)
    monkeypatch.setattr(sy, "lookup_order", tiktok_lookup)
    return SimpleNamespace(
        asked=asked, claims=claims, state=world_state, stored=stored, tracking=tracking
    )


async def _acquire(code):
    return await shopee_service.acquire_order(code, "op")


async def _not_found(code):
    with pytest.raises(DomainException) as exc:
        await _acquire(code)
    assert exc.value.status_code == 404 and exc.value.code == "order_not_found"


async def test_eighteen_digits_asks_tiktok_only(world):
    world.state["tiktok"] = sy.Lookup(found=True, status="READY_TO_SHIP")
    await _acquire(TIKTOK_ID)
    assert world.asked == {"shopee": [], "tiktok": [TIKTOK_ID]}
    assert world.claims[-1] == TIKTOK_ID and TIKTOK_ID in world.stored


async def test_fourteen_characters_asks_shopee_only(world):
    await _not_found(SHOPEE_SN)
    assert world.asked == {"shopee": [[SHOPEE_SN]], "tiktok": []}


@pytest.mark.parametrize(
    "code",
    [
        "123456789012",  # J&T Cargo's tracking number (F32)
        "1234567890123456789",  # 19 digits: a TikTok package or listing id
        "57900000000000000",  # 17 digits
        "251203ABCDEFG",  # 13 characters
        "251203ABCDEFGHI",  # 15 characters: no longer a Shopee number
        "JX1234567890",
    ],
)
async def test_other_shapes_ask_nobody(world, code):
    await _not_found(code)
    assert world.asked == {"shopee": [], "tiktok": []}


@pytest.mark.parametrize(
    "answer",
    [
        None,  # failed, or the sync isn't on
        sy.Lookup(found=False),
        sy.Lookup(found=True, status="SHIPPED"),
        sy.Lookup(found=True, status="NEEDS_ATTENTION"),
        sy.Lookup(found=True, status=None),  # found, not stored (already cancelled)
    ],
)
async def test_a_tiktok_order_not_claimable_is_404(world, answer):
    world.state["tiktok"] = answer
    await _not_found(TIKTOK_ID)
    assert world.asked["tiktok"] == [TIKTOK_ID]


async def test_a_tiktok_order_a_sync_stored_meanwhile_is_claimed_without_asking(world, monkeypatch):
    calls = []

    def acquire(order_sn, username):
        calls.append(order_sn)
        return len(calls) > 1  # stored by the time the lookup holds the lock

    monkeypatch.setattr(shopee_service.queries, "acquire_order", acquire)
    await _acquire(TIKTOK_ID)
    assert world.asked["tiktok"] == []


# --- the lookup itself -------------------------------------------------------------------------


class Client:
    def __init__(self, orders=None, error=None):
        self.orders, self.error, self.asked = orders or [], error, []

    async def get_orders(self, token, cipher, ids):
        self.asked.append(ids)
        if self.error:
            raise self.error
        return self.orders


class Tokens:
    async def current(self, client):
        return TikTokAuth("AT", "RT", 2_000_000_000, 2_000_000_000, "7", "c")


def _wire(monkeypatch, client, mode="on"):
    stored = []

    async def store(orders):
        stored.append([m.order_id for m in orders])
        return queries.StoreResult(inserted=len(orders))

    monkeypatch.setattr(sy, "sync_mode", lambda: mode)
    monkeypatch.setattr(sy, "_app_sync", lambda: SimpleNamespace(tokens=Tokens(), client=client))
    monkeypatch.setattr(sy, "_store_in_db", store)
    monkeypatch.setattr(sy, "_after_store", AsyncMock())
    return stored


def _order(status="AWAITING_SHIPMENT"):
    return {
        "id": TIKTOK_ID,
        "status": status,
        "commerce_platform": "TOKOPEDIA",
        "rts_sla_time": 1_900_000_000,
        "line_items": [{"sku_id": "S"}],
    }


@pytest.mark.parametrize("mode", ["off", "shadow"])
async def test_the_lookup_asks_nothing_unless_the_sync_is_on(monkeypatch, mode):
    client = Client([_order()])
    _wire(monkeypatch, client, mode)
    assert await sy.lookup_order(TIKTOK_ID) is None
    assert client.asked == []


async def test_the_lookup_stores_the_order_it_finds(monkeypatch):
    client = Client([_order()])
    stored = _wire(monkeypatch, client)
    assert await sy.lookup_order(TIKTOK_ID) == sy.Lookup(found=True, status="READY_TO_SHIP")
    assert client.asked == [[TIKTOK_ID]] and stored == [[TIKTOK_ID]]


async def test_an_id_less_stub_is_not_found(monkeypatch):
    stored = _wire(monkeypatch, Client([{"packages": []}]))
    assert await sy.lookup_order(TIKTOK_ID) == sy.Lookup(found=False)
    assert stored == []


async def test_a_tiktok_failure_is_logged_and_none(monkeypatch, caplog):
    caplog.set_level(logging.WARNING)
    stored = _wire(monkeypatch, Client(error=TikTokApiError("down", status=503)))
    assert await sy.lookup_order(TIKTOK_ID) is None
    assert stored == [] and "tiktok_claim_lookup_failed" in caplog.text


async def test_the_lookup_never_sends_another_shape(monkeypatch):
    client = Client([_order()])
    _wire(monkeypatch, client)
    assert await sy.lookup_order(SHOPEE_SN) is None
    assert client.asked == []


# --- a label with only the courier's tracking number (2026-12-19) ------------------------------


@pytest.mark.parametrize("code", ["JX1234567890", "123456789012", "SPXID0123456789"])
async def test_a_stored_packages_tracking_number_claims_its_order_without_asking(world, code):
    """TikTok Shop and Tokopedia regular labels carry only the courier's tracking number."""
    world.stored.add(TIKTOK_ID)
    world.tracking[code] = TIKTOK_ID
    assert await _acquire(code) == TIKTOK_ID
    assert world.claims == [code, TIKTOK_ID]
    assert world.asked == {"shopee": [], "tiktok": []}


async def test_an_order_number_is_claimed_as_itself(world):
    world.stored.add(SHOPEE_SN)
    assert await _acquire(SHOPEE_SN) == SHOPEE_SN
    assert world.claims == [SHOPEE_SN]


async def test_a_tracking_number_of_no_stored_order_is_still_404(world):
    await _not_found("JX1234567890")
