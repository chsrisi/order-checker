from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.exceptions import DomainException
from src.services import outbound_service, pick_item_service, shopee_service, stock_service


@pytest.mark.asyncio
async def test_outbound_duplicate_becomes_conflict(monkeypatch):
    def duplicate(**_):
        raise ValueError("Duplicate scan detected")

    monkeypatch.setattr(outbound_service.queries, "create_outbound_item", duplicate)
    with pytest.raises(DomainException) as exc:
        await outbound_service.create_outbound_item("label", "operator", [])
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_outbound_create_broadcasts_to_admin_and_owner(monkeypatch):
    item = SimpleNamespace(id=1)
    monkeypatch.setattr(outbound_service.queries, "create_outbound_item", lambda **_: item)
    monkeypatch.setattr(outbound_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(outbound_service.conn_mgr, "send_to_user", AsyncMock())
    assert await outbound_service.create_outbound_item("label", "operator", []) is item
    outbound_service.conn_mgr.broadcast.assert_awaited_once()
    outbound_service.conn_mgr.send_to_user.assert_awaited_once()


@pytest.mark.asyncio
async def test_clear_outbounds_returns_count_and_broadcasts(monkeypatch):
    monkeypatch.setattr(outbound_service.queries, "clear_all_outbound_items", lambda: 4)
    monkeypatch.setattr(outbound_service.conn_mgr, "broadcast", AsyncMock())
    assert await outbound_service.clear_outbound_items("admin") == 4
    outbound_service.conn_mgr.broadcast.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error", "status_code"),
    [(LookupError("missing"), 404), (ValueError("bad"), 400)],
)
async def test_stock_errors_become_domain_errors(monkeypatch, error, status_code):
    def fail(**_):
        raise error

    monkeypatch.setattr(stock_service.queries, "update_or_move_stock", fail)
    with pytest.raises(DomainException) as exc:
        await stock_service.update_or_move_stock("SKU", 1, "operator")
    assert exc.value.status_code == status_code


@pytest.mark.asyncio
async def test_pick_missing_item_becomes_not_found(monkeypatch):
    def fail(**_):
        raise LookupError("missing")

    monkeypatch.setattr(pick_item_service.queries, "create_pick_item_entry", fail)
    with pytest.raises(DomainException) as exc:
        await pick_item_service.create_pick_item_entry("SKU", 1, "operator")
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_pick_enforces_query_result(monkeypatch):
    monkeypatch.setattr(pick_item_service.queries, "delete_pie", lambda **_: False)
    with pytest.raises(DomainException) as exc:
        await pick_item_service.delete_pie(1, "operator")
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_acquire_order_rejects_existing_owner(monkeypatch):
    def conflict(*_):
        raise ValueError("Order is already assigned to another operator")

    monkeypatch.setattr(shopee_service.queries, "acquire_order", conflict)
    with pytest.raises(DomainException) as exc:
        await shopee_service.acquire_order("ORDER", "operator")
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_fetch_chunk_details_chunks_packages(monkeypatch):
    from datetime import datetime, timezone
    from src.models import (
        ILImageInfo,
        MTNSuccessList,
        ODItemList,
        ODPackageList,
        ODRecipientAddress,
        OrderListT,
        ShopeeResponse,
        ShpMassTrackingNumber,
        ShpOrderDetails,
    )

    # 60 packages across orders
    order_details = [
        ShpOrderDetails(
            order_sn=f"SN_{i}",
            order_status="PROCESSED",
            ship_by_date=datetime.now(timezone.utc),
            note=None,
            item_list=[
                ODItemList(
                    item_id=1,
                    item_name="Item 1",
                    item_sku="SKU1",
                    model_quantity_purchased=1,
                    image_info=ILImageInfo(image_url="http://example.com/img.jpg"),
                )
            ],
            package_list=[
                ODPackageList(
                    package_number=f"PKG_{i}_{j}",
                    logistics_status="LOGISTICS_READY",
                    shipping_carrier="Standard",
                )
                for j in range(2)
            ],
            split_up=False,
            recipient_address=ODRecipientAddress(name="User", city="City"),
        )
        for i in range(30)
    ]
    # Total 60 packages

    mass_tracking_calls = []

    async def mock_shopee_request(path, params=None, body=None, method="GET", **kwargs):
        if path == "/api/v2/order/get_order_detail":
            return ShopeeResponse(
                error="",
                message="",
                response=OrderListT(order_list=order_details),
                request_id="req_1",
            )
        elif path == "/api/v2/logistics/get_mass_tracking_number":
            mass_tracking_calls.append(body)
            pkg_list = body.get("package_list", [])
            successes = [
                MTNSuccessList(
                    package_number=p["package_number"],
                    tracking_number=f"TRK_{p['package_number']}",
                    pickup_code=None,
                )
                for p in pkg_list
            ]
            return ShopeeResponse(
                error="",
                message="",
                response=ShpMassTrackingNumber(success_list=successes, fail_list=[]),
                request_id="req_2",
            )
        return None

    monkeypatch.setattr(shopee_service, "shopee_request", mock_shopee_request)

    chunk_sns = [f"SN_{i}" for i in range(30)]
    details, tracking_map, fail_pkgs = await shopee_service.fetch_chunk_details(chunk_sns)

    assert len(details) == 30
    assert len(tracking_map) == 60
    assert len(fail_pkgs) == 0

    # Verify get_mass_tracking_number was called twice: once with 50 packages, once with 10 packages
    assert len(mass_tracking_calls) == 2
    assert len(mass_tracking_calls[0]["package_list"]) == 50
    assert len(mass_tracking_calls[1]["package_list"]) == 10


def test_marketplace_bom_quantity_multiplication():
    from src.services.queries.bom import get_marketplace_bom_node
    from src.models import ListingBOM, ListingBOMPart, WarehouseItem
    from unittest.mock import MagicMock

    mock_hdr = ListingBOM(listing_id="123", item_name="Test Bundle", quantity_standard=1)
    mock_dtl = ListingBOMPart(
        listing_id="123", component_sku="SKU-A", quantity_standard=2, is_not_primary_child=False
    )
    mock_item = WarehouseItem(sku="SKU-A", item_name="Item A")

    mock_db = MagicMock()

    def mock_execute(stmt):
        stmt_str = str(stmt).lower()
        mock_result = MagicMock()
        if "listing_boms" in stmt_str:
            mock_result.scalar_one_or_none.return_value = mock_hdr
        elif "listing_bom_parts" in stmt_str:
            mock_result.scalars.return_value.all.return_value = [mock_dtl]
        elif "warehouse.items" in stmt_str or "warehouse_items" in stmt_str:
            mock_result.scalar_one_or_none.return_value = mock_item
        elif "bom_headers" in stmt_str:
            mock_result.scalar_one_or_none.return_value = None
        return mock_result

    mock_db.execute.side_effect = mock_execute

    from unittest.mock import patch

    with patch("src.services.queries.bom.get_db") as mock_get_db:
        mock_get_db.return_value.__enter__.return_value = mock_db

        # Test with order quantity 10
        node = get_marketplace_bom_node(123, qty=10)
        assert node is not None
        assert node["quantity"] == 10
        assert len(node["children"]) == 1
        assert node["children"][0]["sku"] == "SKU-A"
        assert node["children"][0]["quantity"] == 20  # 10 * 2


@pytest.mark.asyncio
async def test_sync_shopee_orders_raises_when_bypass_disabled(monkeypatch):
    monkeypatch.setenv("MOCK_ORDER_BYPASS", "0")
    monkeypatch.setattr(
        shopee_service,
        "fetch_sns_for_status",
        AsyncMock(side_effect=RuntimeError("Shopee API Unreachable")),
    )
    monkeypatch.setattr(shopee_service.cache_mgr, "is_valid", lambda: False)

    with pytest.raises(RuntimeError, match="Shopee API Unreachable"):
        await shopee_service.sync_shopee_orders(refresh=True, username="test_user")


@pytest.mark.asyncio
async def test_sync_shopee_orders_serves_db_when_bypass_enabled(monkeypatch):
    monkeypatch.setenv("MOCK_ORDER_BYPASS", "1")
    monkeypatch.setattr(
        shopee_service,
        "fetch_sns_for_status",
        AsyncMock(side_effect=RuntimeError("Shopee API Unreachable")),
    )
    monkeypatch.setattr(shopee_service.cache_mgr, "is_valid", lambda: False)
    monkeypatch.setattr(shopee_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(shopee_service.conn_mgr, "send_to_user", AsyncMock())

    from datetime import datetime, timezone

    mock_order = SimpleNamespace(
        order_sn="250801MOCK0001",
        source="shopee",
        platform="shopee",
        delivery_option=None,
        split_up=False,
        done_at=None,
        owner_user=None,
        shipping_carrier="J&T",
        done=False,
        status="READY_TO_SHIP",
        ship_by=datetime.now(timezone.utc),
        info=None,
        recipient_address=None,
        item_list=[],
        marketplace_created_at=None,
        paid_at=None,
        first_seen_at=None,
        ready_at=None,
    )
    monkeypatch.setattr(shopee_service.queries, "get_all_shopee_order_data", lambda: [mock_order])

    results = await shopee_service.sync_shopee_orders(
        refresh=True, username="test_user", scope="admin"
    )
    assert len(results) == 1
    assert results[0].order_sn == "250801MOCK0001"
    shopee_service.conn_mgr.broadcast.assert_awaited_once()
    shopee_service.conn_mgr.send_to_user.assert_awaited_once()


def test_active_orders_query_has_no_ship_by_cutoff():
    """V2_ORDERS_DELTA F4 (replaces T1.1's per-call cutoff): late orders stay active, so the
    query carries no time parameter at all."""
    from datetime import datetime

    from src.services.queries.orders import active_orders_query

    params = active_orders_query().compile().params
    assert not any(isinstance(v, datetime) for v in params.values())
    assert "ship_by >=" not in str(active_orders_query())


def test_redact_strips_signed_shopee_urls():
    """T2.12 / F-H9: credentials in URLs never reach log text."""
    from src.services.shopee_service import redact

    msg = (
        "0, message='Attempt to decode JSON with unexpected mimetype: text/html', "
        "url='https://partner.shopeemobile.com/api/v2/order/get_order_list?"
        "partner_id=1&timestamp=2&access_token=SECRETTOKEN&shop_id=3&sign=SECRETSIGN'"
    )
    out = redact(msg)
    assert "SECRETTOKEN" not in out and "SECRETSIGN" not in out
    assert "/api/v2/order/get_order_list?<redacted>" in out
    assert redact("refresh_token=abc&x=1") == "refresh_token=<redacted>&x=1"


@pytest.mark.asyncio
async def test_failed_shopee_call_logs_no_credentials(monkeypatch, caplog):
    from src.services import shopee_service

    class Boom:
        def get(self, url, params=None, headers=None):
            raise RuntimeError(
                f"failed url='{url}?access_token={params.get('access_token')}&sign=SECRETSIG'"
            )

    monkeypatch.setattr(shopee_service.shopee_client_session, "session", Boom())
    monkeypatch.setattr(shopee_service, "get_config_value", lambda key, default=None: f"cfg-{key}")
    monkeypatch.setattr(
        shopee_service.token_mgr, "get_token", AsyncMock(return_value="LIVE_ACCESS_TOKEN")
    )
    with caplog.at_level("DEBUG"):
        await shopee_service.shopee_request("/api/v2/order/get_order_list", {}, None, "GET")
    assert "Critical error during Shopee call" in caplog.text
    assert "LIVE_ACCESS_TOKEN" not in caplog.text
    assert "SECRETSIG" not in caplog.text


@pytest.mark.asyncio
async def test_auto_sync_runs_survives_errors_and_pauses_on_token_error(monkeypatch):
    """V2_ORDERS_DELTA Q48: a server task syncs on an interval, as admin, without a
    requesting user; a failed run doesn't stop it; it skips while the token circuit is open."""
    import asyncio

    from src.services import shopee_service

    calls = []

    async def fake_sync(refresh, username, scope="client"):
        calls.append((refresh, username, scope))
        if len(calls) == 1:
            raise RuntimeError("Shopee down")
        return []

    fatal = {"on": False}
    monkeypatch.setattr(shopee_service, "sync_shopee_orders", fake_sync)
    monkeypatch.setattr(shopee_service.cache_mgr, "is_token_fatal", lambda: fatal["on"])
    monkeypatch.setattr(shopee_service, "SHOPEE_AUTO_SYNC_PAUSE", None)

    task = asyncio.create_task(shopee_service.auto_sync_task(interval=0.01))
    await asyncio.sleep(0.06)
    fatal["on"] = True
    await asyncio.sleep(0.02)
    seen = len(calls)
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert seen >= 2  # the first run failed, the loop went on
    assert calls[0] == (False, None, "admin")
    assert len(calls) == seen  # nothing while the token circuit is open


@pytest.mark.asyncio
async def test_auto_sync_is_off_with_zero_interval(monkeypatch):
    from src.services import shopee_service

    async def boom(*_a, **_k):
        raise AssertionError("must not sync")

    monkeypatch.setattr(shopee_service, "sync_shopee_orders", boom)
    await shopee_service.auto_sync_task(interval=0)  # returns at once


@pytest.mark.asyncio
async def test_auto_sync_rests_in_the_nightly_pause(monkeypatch):
    """V2_ORDERS_DELTA C3."""
    import asyncio
    from datetime import time

    from src.services import shopee_service

    calls = []

    async def fake_sync(**kwargs):
        calls.append(kwargs)
        return []

    monkeypatch.setattr(shopee_service, "sync_shopee_orders", fake_sync)
    monkeypatch.setattr(shopee_service.cache_mgr, "is_token_fatal", lambda: False)
    monkeypatch.setattr(shopee_service, "SHOPEE_AUTO_SYNC_PAUSE", (time.min, time.max))
    task = asyncio.create_task(shopee_service.auto_sync_task(interval=0.01))
    await asyncio.sleep(0.05)
    assert calls == []
    monkeypatch.setattr(shopee_service, "SHOPEE_AUTO_SYNC_PAUSE", None)
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls


@pytest.mark.asyncio
async def test_a_close_tells_the_owners_and_keeps_them_out_of_its_response(monkeypatch):
    """V2_PICKING_DELTA Q81."""
    closed = {"outbound": 1, "unknown": 0, "orders_done": 2, "owners": ["alice", "bob"]}
    monkeypatch.setattr(outbound_service.queries, "close_outbound_items", lambda **_: dict(closed))
    monkeypatch.setattr(outbound_service.cache_mgr, "invalidate", lambda: None)
    monkeypatch.setattr(outbound_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(outbound_service.conn_mgr, "send_to_user", AsyncMock())
    assert await outbound_service.close_outbound_items(["x"], "admin") == {
        "outbound": 1,
        "unknown": 0,
        "orders_done": 2,
    }
    told = outbound_service.conn_mgr.send_to_user.await_args_list
    assert [(c.args[0].value, c.kwargs["username"]) for c in told] == [
        ("orders_update", "alice"),
        ("orders_update", "bob"),
    ]
