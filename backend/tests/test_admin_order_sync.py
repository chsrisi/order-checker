"""T19.1, P-288: the console's *Sync orders* runs both connections and says what each did.

Before it, the console called ``GET /orders`` without ``refresh``: the TikTok Shop / Tokopedia sync
never ran from the button, and Shopee could answer from its two-minute cache.
"""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.dependencies import require_admin
from src.exceptions import CodedHTTPException
from src.main import app
from src.routers import admin_orders
from src.services.shopee_service import ShopeeFetchFailed
from src.services.tiktok import sync as sy


# ---- sync_for_console: the TikTok outcome ----------------------------------------------------


@pytest.fixture
def fresh(monkeypatch):
    """No run finished recently, the last one went well."""
    monkeypatch.setattr(sy, "_last_finished", 0.0)
    monkeypatch.setattr(sy, "_last_ok", True)


class Run:
    def __init__(self, fail=False):
        self.fail, self.modes = fail, []

    async def run(self, mode):
        self.modes.append(mode)
        if self.fail:
            raise RuntimeError("down")
        return sy.RunResult(mode=mode)


def test_off_runs_nothing(monkeypatch, fresh):
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.OFF)
    monkeypatch.setattr(sy, "_app_sync", lambda: pytest.fail("must not build a sync"))
    assert asyncio.run(sy.sync_for_console()) == "off"


@pytest.mark.parametrize(("mode", "outcome"), [(sy.ON, "ok"), (sy.SHADOW, "shadow")])
def test_a_good_run(monkeypatch, fresh, mode, outcome):
    run = Run()
    monkeypatch.setattr(sy, "sync_mode", lambda: mode)
    monkeypatch.setattr(sy, "_app_sync", lambda: run)
    assert asyncio.run(sy.sync_for_console()) == outcome
    assert run.modes == [mode]


def test_a_failed_run_and_the_thirty_seconds_after_it(monkeypatch, fresh):
    run = Run(fail=True)
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.ON)
    monkeypatch.setattr(sy, "_app_sync", lambda: run)
    assert asyncio.run(sy.sync_for_console()) == "failed"
    # straight after: no new run, and it still says the last one failed
    assert asyncio.run(sy.sync_for_console()) == "failed"
    assert run.modes == ["on"]


def test_recent_after_a_good_run(monkeypatch, fresh):
    run = Run()
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.ON)
    monkeypatch.setattr(sy, "_app_sync", lambda: run)
    assert asyncio.run(sy.sync_for_console()) == "ok"
    assert asyncio.run(sy.sync_for_console()) == "recent"
    assert run.modes == ["on"]


def test_running(monkeypatch, fresh):
    monkeypatch.setattr(sy, "sync_mode", lambda: sy.ON)

    async def while_held():
        async with sy._lock:
            return await sy.sync_for_console()

    assert asyncio.run(while_held()) == "running"


# ---- POST /admin/orders/sync ---------------------------------------------------------------


@pytest.fixture
def client():
    app.dependency_overrides[require_admin] = lambda: SimpleNamespace(
        username="boss", scope="admin"
    )
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _tiktok(monkeypatch, outcome, calls):
    async def fake():
        calls.append("tiktok")
        return outcome

    monkeypatch.setattr(admin_orders.tiktok_sync, "sync_for_console", fake)


def test_syncs_tiktok_then_shopee_with_refresh(monkeypatch, client):
    calls = []
    _tiktok(monkeypatch, "ok", calls)

    async def shopee(refresh, username, scope):
        calls.append(("shopee", refresh, username, scope))
        return []

    monkeypatch.setattr(admin_orders.shopee_service, "sync_shopee_orders", shopee)
    response = client.post("/admin/orders/sync")
    assert response.status_code == 200
    assert response.json() == {"shopee": "ok", "shopee_error": None, "tiktok": "ok", "orders": []}
    assert calls == ["tiktok", ("shopee", True, "boss", "admin")]


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (ShopeeFetchFailed("down"), "shopee_fetch_failed"),
        (CodedHTTPException(503, "dead", "shopee_reauth_required"), "shopee_reauth_required"),
    ],
)
def test_a_shopee_failure_is_reported_with_the_tiktok_outcome(monkeypatch, client, error, code):
    _tiktok(monkeypatch, "recent", [])

    async def shopee(**_):
        raise error

    monkeypatch.setattr(admin_orders.shopee_service, "sync_shopee_orders", shopee)
    response = client.post("/admin/orders/sync")
    assert response.status_code == 200
    assert response.json() == {
        "shopee": "failed",
        "shopee_error": code,
        "tiktok": "recent",
        "orders": [],
    }


def test_has_no_old_shopee_name(client):
    assert client.post("/admin/shopee/orders/sync").status_code in (404, 405)
