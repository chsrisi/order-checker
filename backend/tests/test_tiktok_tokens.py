"""T18.4: the TikTok authorization in Redis (P-275; findings F2, F17)."""

import asyncio
import logging

import pytest

from src.services.tiktok import tokens as tk
from src.services.tiktok.client import TikTokApiError, TikTokError
from src.services.tiktok.tokens import TikTokAuth, TikTokNotConnected, TikTokTokens

NOW = 1_700_000_000
DAY = tk.DAY


class Store:
    def __init__(self):
        self.values: dict[str, str] = {}
        self.writes = 0

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ex=None):
        self.values[key] = value
        self.writes += 1


def pair(n, access_days=7.0, auth_days=90.0):
    return {
        "access_token": f"AT{n}",
        "refresh_token": f"RT{n}",
        "access_token_expire_in": int(NOW + access_days * DAY),
        "refresh_token_expire_in": int(NOW + auth_days * DAY),
        "granted_scopes": ["seller.order.info"],
        "user_type": 0,
    }


class Client:
    def __init__(self, refresh=None, shops=None, token=None):
        self.refresh, self.shops, self.token = refresh, shops, token
        self.refreshed_with: list[str] = []

    async def token_refresh(self, refresh_token):
        self.refreshed_with.append(refresh_token)
        if isinstance(self.refresh, Exception):
            raise self.refresh
        return self.refresh

    async def token_get(self, code):
        return self.token

    async def get_shops(self, access_token):
        return self.shops


def stored(store, access_days, auth_days=90.0):
    auth = TikTokAuth(
        access_token="AT0",
        refresh_token="RT0",
        access_expires_at=int(NOW + access_days * DAY),
        refresh_expires_at=int(NOW + auth_days * DAY),
        shop_id="7",
        shop_cipher="cipher",
    )
    store.values[tk.REDIS_KEY] = auth.to_json()
    return auth


def tokens(store, now=NOW):
    return TikTokTokens(store, clock=lambda: now)


def test_nothing_stored_is_not_connected():
    with pytest.raises(TikTokNotConnected):
        asyncio.run(tokens(Store()).current(Client()))


def test_a_token_with_more_than_two_days_left_is_used_as_it_is():
    store = Store()
    stored(store, access_days=2.5)
    client = Client(refresh=pair(1))
    auth = asyncio.run(tokens(store).current(client))
    assert auth.access_token == "AT0" and client.refreshed_with == []


def test_a_token_with_less_than_two_days_left_is_refreshed_and_stored():
    store = Store()
    stored(store, access_days=1.5)
    client = Client(refresh=pair(1))
    auth = asyncio.run(tokens(store).current(client))
    assert client.refreshed_with == ["RT0"]
    assert (auth.access_token, auth.refresh_token, auth.shop_cipher) == ("AT1", "RT1", "cipher")
    assert TikTokAuth.from_json(store.values[tk.REDIS_KEY]) == auth


def test_a_failed_refresh_keeps_the_working_token_and_waits_before_trying_again(caplog):
    store = Store()
    before = stored(store, access_days=1.0)
    client = Client(refresh=TikTokApiError("no", status=200, code=36004005))
    t = tokens(store)
    caplog.set_level(logging.WARNING)
    auth = asyncio.run(t.current(client))
    assert auth == before and store.writes == 0
    assert [r.event for r in caplog.records] == ["tiktok.token.refresh_failed"]
    asyncio.run(t.current(client))  # straight after: not tried again
    assert client.refreshed_with == ["RT0"]
    t._clock = lambda: NOW + tk.REFRESH_RETRY_SECONDS
    asyncio.run(t.current(client))
    assert client.refreshed_with == ["RT0", "RT0"]


def test_an_expired_token_that_cannot_be_refreshed_stops_the_calls():
    store = Store()
    stored(store, access_days=-0.1)
    client = Client(refresh=TikTokError("unreachable"))
    with pytest.raises(TikTokNotConnected):
        asyncio.run(tokens(store).current(client))


def test_a_refresh_without_a_pair_keeps_the_working_token():
    store = Store()
    before = stored(store, access_days=1.0)
    client = Client(refresh={"access_token": "AT1"})
    assert asyncio.run(tokens(store).current(client)) == before


def test_concurrent_callers_refresh_once():
    store = Store()
    stored(store, access_days=1.0)
    client = Client(refresh=pair(1))
    t = tokens(store)

    async def both():
        return await asyncio.gather(t.current(client), t.current(client))

    first, second = asyncio.run(both())
    assert first.access_token == second.access_token == "AT1"
    assert client.refreshed_with == ["RT0"]


@pytest.mark.parametrize(("days", "warned"), [(15.0, False), (13.9, True), (1.0, True)])
def test_the_authorization_end_is_warned_from_fourteen_days(caplog, days, warned):
    store = Store()
    stored(store, access_days=5, auth_days=days)
    caplog.set_level(logging.WARNING)
    t = tokens(store)
    asyncio.run(t.current(Client()))
    asyncio.run(t.current(Client()))
    assert caplog.text.count("tiktok_authorization_ending") == (1 if warned else 0)


def test_connect_stores_the_pair_with_the_only_shop():
    store = Store()
    shops = [{"id": "7", "cipher": "ciph", "name": "Shop", "region": "ID"}]
    auth = asyncio.run(tokens(store).connect(Client(token=pair(1), shops=shops), "code"))
    assert (auth.access_token, auth.shop_id, auth.shop_cipher, auth.shop_region) == (
        "AT1",
        "7",
        "ciph",
        "ID",
    )
    assert auth.authorization_days_left(NOW) == pytest.approx(90.0)
    assert TikTokAuth.from_json(store.values[tk.REDIS_KEY]) == auth


@pytest.mark.parametrize(
    ("token", "shops", "shop_id"),
    [
        ({**pair(1), "user_type": 1}, [{"id": "7", "cipher": "c"}], None),
        (pair(1), [{"id": "7", "cipher": "c"}, {"id": "8", "cipher": "d"}], None),
        (pair(1), [{"id": "7", "cipher": "c"}], "9"),
        (pair(1), [{"id": "7"}], None),
        (pair(1), [], None),
    ],
)
def test_connect_stores_nothing_when_unsure(token, shops, shop_id):
    store = Store()
    with pytest.raises(TikTokError):
        asyncio.run(tokens(store).connect(Client(token=token, shops=shops), "code", shop_id))
    assert store.values == {}


def test_tokens_are_hidden_from_repr():
    auth = TikTokAuth("AT-secret", "RT-secret", 1, 2, "7", "cipher-secret")
    assert "secret" not in repr(auth)
