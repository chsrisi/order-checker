"""T18.5: the TikTok sync loop (P-274, P-276). The database side is in
``integration/test_tiktok_store_pg.py``."""

import asyncio
import logging

import pytest

from src.services import queries
from src.services.tiktok import sync as sy
from src.services.tiktok.client import TikTokApiError
from src.services.tiktok.tokens import TikTokAuth, TikTokNotConnected

NOW = 1_765_000_000


class KV:
    def __init__(self, **values):
        self.values = {k.replace("__", ":"): v for k, v in values.items()}

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ex=None):
        self.values[key] = value


class Tokens:
    def __init__(self, fail=False):
        self.fail = fail

    async def current(self, client):
        if self.fail:
            raise TikTokNotConnected("no")
        return TikTokAuth("AT", "RT", NOW + 86400 * 5, NOW + 86400 * 80, "7", "cipher")


def tt_order(n, status="AWAITING_SHIPMENT", platform="TOKOPEDIA"):
    return {
        "id": f"57900000000000{n:04d}",
        "status": status,
        "commerce_platform": platform,
        "rts_sla_time": NOW + 3600,
        "line_items": [{"sku_id": "S", "product_id": "P"}],
        "packages": [],
    }


class Client:
    def __init__(self, pages, details=None, fail_on_page=None):
        self.pages, self.details, self.fail_on_page = pages, details or {}, fail_on_page
        self.searches, self.detail_calls = [], []

    async def search_orders(self, token, cipher, filters, *, page_token=""):
        n = int(page_token or 0)
        self.searches.append((filters, page_token))
        if n == self.fail_on_page:
            raise TikTokApiError("boom", status=500, code=1)
        nxt = str(n + 1) if n + 1 < len(self.pages) else ""
        return {"orders": self.pages[n], "next_page_token": nxt}

    async def get_orders(self, token, cipher, ids):
        self.detail_calls.append(list(ids))
        return [self.details[i] for i in ids if i in self.details]


class Recorder:
    def __init__(self, fail=False):
        self.batches, self.after, self.not_found, self.fail = [], [], [], fail

    async def store(self, orders):
        if self.fail:
            raise RuntimeError("database down")
        self.batches.append([m.order_id for m in orders])
        return queries.StoreResult(inserted=len(orders))

    async def after_store(self, result):
        self.after.append(result)

    def record_not_found(self, ids):
        self.not_found.append(ids)
        return len(ids)


def make(kv, client, rec, open_ids=(), tokens=None, now=NOW):
    return sy.TikTokSync(
        kv,
        tokens or Tokens(),
        client,
        store=rec.store,
        after_store=rec.after_store,
        open_ids=lambda: list(open_ids),
        record_not_found=rec.record_not_found,
        clock=lambda: now,
    )


def cursor(kv, mode):
    return kv.values.get(sy.KEY_CURSOR.format(mode=mode))


def test_the_first_run_reads_two_days_pages_through_and_stores():
    kv, rec = KV(), Recorder()
    client = Client([[tt_order(1), tt_order(2)], [tt_order(3)]])
    result = asyncio.run(make(kv, client, rec).run(sy.ON))
    assert client.searches[0][0] == {
        "update_time_ge": NOW - sy.FIRST_WINDOW_SECONDS,
        "update_time_lt": NOW,
    }
    assert [p for _, p in client.searches] == ["", "1"]
    assert rec.batches == [[tt_order(n)["id"] for n in (1, 2, 3)]]
    assert result.read == 3 and result.platforms == {"tokopedia": 3}
    assert cursor(kv, sy.ON) == str(NOW)


def test_the_next_run_reads_from_the_last_good_run_minus_ten_minutes():
    kv, rec = KV(), Recorder()
    kv.values[sy.KEY_CURSOR.format(mode=sy.ON)] = str(NOW - 300)
    client = Client([[]])
    asyncio.run(make(kv, client, rec).run(sy.ON))
    assert client.searches[0][0]["update_time_ge"] == NOW - 300 - sy.OVERLAP_SECONDS


def test_a_failed_page_moves_no_cursor_and_stores_nothing():
    kv, rec = KV(), Recorder()
    kv.values[sy.KEY_CURSOR.format(mode=sy.ON)] = "123"
    client = Client([[tt_order(1)], [tt_order(2)]], fail_on_page=1)
    with pytest.raises(TikTokApiError):
        asyncio.run(make(kv, client, rec).run(sy.ON))
    assert cursor(kv, sy.ON) == "123" and rec.batches == []
    assert sy.KEY_LAST_GOOD not in kv.values


def test_a_failed_store_moves_no_cursor():
    kv, rec = KV(), Recorder(fail=True)
    with pytest.raises(RuntimeError):
        asyncio.run(make(kv, Client([[tt_order(1)]]), rec).run(sy.ON))
    assert cursor(kv, sy.ON) is None


def test_shadow_stores_nothing_and_keeps_its_own_cursor():
    kv, rec = KV(), Recorder()
    client = Client([[tt_order(1), tt_order(2, status="WEIRD")]])
    result = asyncio.run(make(kv, client, rec, open_ids=["1"]).run(sy.SHADOW))
    assert rec.batches == [] and rec.after == [] and rec.not_found == []
    assert client.detail_calls == []
    assert result.issues == {"unknown_status": 1} and result.statuses["WEIRD"] == 1
    assert cursor(kv, sy.SHADOW) == str(NOW) and cursor(kv, sy.ON) is None
    # Switching on later reads two days again, not from where shadow got to.
    client2 = Client([[]])
    asyncio.run(make(kv, client2, rec).run(sy.ON))
    assert client2.searches[0][0]["update_time_ge"] == NOW - sy.FIRST_WINDOW_SECONDS


def test_open_orders_are_read_again_hourly_and_missing_ones_reported():
    kv, rec = KV(), Recorder()
    found = tt_order(7)
    ids = [found["id"], "579999999999999999", tt_order(1)["id"]]
    client = Client([[tt_order(1)]], details={found["id"]: found})
    result = asyncio.run(make(kv, client, rec, open_ids=ids).run(sy.ON))
    # The order the search already returned isn't asked for again.
    assert client.detail_calls == [[found["id"], "579999999999999999"]]
    assert rec.batches == [[tt_order(1)["id"]], [found["id"]]]
    assert rec.not_found == [["579999999999999999"]]
    assert (result.reread, result.not_found) == (1, 1)
    # Within the hour: no second re-read.
    client2 = Client([[]], details={found["id"]: found})
    asyncio.run(make(kv, client2, rec, open_ids=ids, now=NOW + 1800).run(sy.ON))
    assert client2.detail_calls == []
    client3 = Client([[]], details={found["id"]: found})
    asyncio.run(make(kv, client3, rec, open_ids=ids, now=NOW + 3600).run(sy.ON))
    assert len(client3.detail_calls) == 1


def test_the_reread_asks_at_most_fifty_ids_per_call():
    kv, rec = KV(), Recorder()
    ids = [f"5790000000{n:08d}" for n in range(120)]
    client = Client([[]])
    asyncio.run(make(kv, client, rec, open_ids=ids).run(sy.ON))
    assert [len(c) for c in client.detail_calls] == [50, 50, 20]


def test_the_first_tokopedia_order_ever_is_logged_once(caplog):
    caplog.set_level(logging.WARNING)
    kv, rec = KV(), Recorder()
    asyncio.run(make(kv, Client([[tt_order(1, platform="TIKTOK_SHOP")]]), rec).run(sy.ON))
    assert "tiktok_first_tokopedia_order" not in caplog.text
    asyncio.run(make(kv, Client([[tt_order(2)]]), rec).run(sy.ON))
    asyncio.run(make(kv, Client([[tt_order(3)]]), rec).run(sy.ON))
    assert caplog.text.count("tiktok_first_tokopedia_order") == 1


def test_a_split_tag_is_a_warning(caplog):
    caplog.set_level(logging.INFO)
    kv, rec = KV(), Recorder()
    split = {**tt_order(1), "split_or_combine_tag": "split"}
    combined = {**tt_order(2), "split_or_combine_tag": "COMBINED"}
    asyncio.run(make(kv, Client([[split, combined]]), rec).run(sy.ON))
    levels = {
        r.tag: r.levelname
        for r in caplog.records
        if r.getMessage() == "tiktok_order_split_or_combined"
    }
    assert levels == {"split": "WARNING", "combined": "INFO"}


def test_an_id_less_stub_is_dropped():
    kv, rec = KV(), Recorder()
    asyncio.run(make(kv, Client([[{"packages": []}, tt_order(1)]]), rec).run(sy.ON))
    assert rec.batches == [[tt_order(1)["id"]]]


def test_not_connected_reads_nothing():
    kv, rec = KV(), Recorder()
    client = Client([[tt_order(1)]])
    with pytest.raises(TikTokNotConnected):
        asyncio.run(make(kv, client, rec, tokens=Tokens(fail=True)).run(sy.ON))
    assert client.searches == []


@pytest.mark.parametrize(("value", "mode"), [(None, "off"), ("Shadow", "shadow"), ("yes", "off")])
def test_the_mode_setting(monkeypatch, value, mode):
    monkeypatch.setattr(sy, "get_config_value", lambda k, d=None: value)
    assert sy.sync_mode() == mode


def test_sync_now_does_nothing_when_off(monkeypatch):
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.OFF)
    monkeypatch.setattr(sy, "_app_sync", lambda: pytest.fail("must not build a sync"))
    assert asyncio.run(sy.sync_now()) is None


def test_sync_now_never_raises_and_the_button_waits_thirty_seconds(monkeypatch, caplog):
    runs = []

    class Failing:
        async def run(self, mode):
            runs.append(mode)
            raise TikTokApiError("down", status=503)

    monkeypatch.setattr(sy, "sync_mode", lambda: sy.ON)
    monkeypatch.setattr(sy, "_app_sync", Failing)
    monkeypatch.setattr(sy, "_last_finished", 0.0)
    caplog.set_level(logging.WARNING)
    assert asyncio.run(sy.sync_now()) is None
    assert "tiktok_sync_failed" in caplog.text
    asyncio.run(sy.sync_from_button())  # straight after a run: skipped
    assert runs == ["on"]


def test_the_newest_tokopedia_order_and_the_first_good_run_are_kept():
    kv, rec = KV(), Recorder()
    orders = [
        {**tt_order(1), "create_time": NOW - 500},
        {**tt_order(2), "create_time": NOW - 100},
        {**tt_order(3, platform="TIKTOK_SHOP"), "create_time": NOW - 10},
    ]
    asyncio.run(make(kv, Client([orders]), rec).run(sy.SHADOW))
    assert kv.values[sy.KEY_LAST_TOKOPEDIA] == str(NOW - 100)
    assert kv.values[sy.KEY_SINCE] == str(NOW)
    older = [{**tt_order(4), "create_time": NOW - 9999}]
    asyncio.run(make(kv, Client([older]), rec, now=NOW + 600).run(sy.ON))
    assert kv.values[sy.KEY_LAST_TOKOPEDIA] == str(NOW - 100)  # never moves back
    assert kv.values[sy.KEY_SINCE] == str(NOW)  # set once
