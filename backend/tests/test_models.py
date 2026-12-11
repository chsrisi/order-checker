from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.models import (
    DEAD_LOGISTICS_STATUSES,
    ShopeeLogisticsStatus,
    MarketplacePackage,
    ShopeeOrderInfoResponse,
    OutboundCreate,
    PickItemEntryAssign,
    PickItemEntryCreate,
    ShopeeOrderResponse,
    StockCreate,
    UserAuth,
    WarehouseItem,
    WarehouseItemResponse,
    Stock,
)


@pytest.mark.parametrize("username", ["operator", "operator_1", "A123"])
def test_user_auth_accepts_supported_usernames(username: str):
    assert UserAuth(username=username, password="password").username == username


@pytest.mark.parametrize("username", ["", "user-name", "user name", "user@example.com"])
def test_user_auth_rejects_unsupported_usernames(username: str):
    with pytest.raises(ValidationError):
        UserAuth(username=username, password="password")


@pytest.mark.parametrize("qty", [0, -1])
def test_pick_quantity_must_be_positive(qty: int):
    with pytest.raises(ValidationError):
        PickItemEntryCreate(sku="SKU-1", qty=qty)


def test_assign_quantity_must_be_positive_when_present():
    with pytest.raises(ValidationError):
        PickItemEntryAssign(order_sn="ORDER-1", qty=0)


def test_stock_mode_is_constrained():
    with pytest.raises(ValidationError):
        StockCreate(sku="SKU-1", stock=1, mode="replace")


@pytest.mark.parametrize(
    "payload",
    [
        {"sku": "SKU-1", "stock": 0, "location": "A", "move_to": "B"},
        {"sku": "SKU-1", "stock": 1, "location": "A", "move_to": "A"},
    ],
)
def test_stock_transfer_requires_positive_quantity_and_distinct_locations(payload):
    with pytest.raises(ValidationError):
        StockCreate(**payload)


def test_outbound_content_cannot_be_empty():
    with pytest.raises(ValidationError):
        OutboundCreate(content="")


def test_shopee_response_lists_are_not_shared():
    first = ShopeeOrderResponse(order_sn="1", status="READY_TO_SHIP", ship_by=datetime.now(UTC))
    second = ShopeeOrderResponse(order_sn="2", status="READY_TO_SHIP", ship_by=datetime.now(UTC))
    first.item_list.append(object())  # type: ignore[arg-type]
    assert second.item_list == []


def test_warehouse_item_location_property():
    item_without_stocks = WarehouseItem(sku="SKU-1", item_name="Item 1")
    item_without_stocks.stocks = []
    assert item_without_stocks.location is None

    stock1 = Stock(sku="SKU-1", stock=5, location="Rack-B")
    stock2 = Stock(sku="SKU-1", stock=2, location="Rack-A")
    stock3 = Stock(sku="SKU-1", stock=0, location=None)
    item_with_stocks = WarehouseItem(sku="SKU-1", item_name="Item 1")
    item_with_stocks.stocks = [stock1, stock2, stock3]
    assert item_with_stocks.location == "Rack-A, Rack-B"


def test_warehouse_item_response_from_attributes():
    stock = Stock(sku="SKU-100", stock=10, location="A-01")
    item = WarehouseItem(sku="SKU-100", item_name="Test Product")
    item.stocks = [stock]

    resp = WarehouseItemResponse.model_validate(item)
    assert resp.sku == "SKU-100"
    assert resp.item_name == "Test Product"
    assert resp.location == "A-01"


# Shopee's package `logistics_status` values (checked against its docs and live data, T16.1).
SHOPEE_LOGISTICS_STATUSES = {
    "LOGISTICS_NOT_START",
    "LOGISTICS_PENDING_ARRANGE",
    "LOGISTICS_READY",
    "LOGISTICS_REQUEST_CREATED",
    "LOGISTICS_PICKUP_DONE",
    "LOGISTICS_DELIVERY_DONE",
    "LOGISTICS_INVALID",
    "LOGISTICS_REQUEST_CANCELED",
    "LOGISTICS_PICKUP_FAILED",
    "LOGISTICS_PICKUP_RETRY",
    "LOGISTICS_DELIVERY_FAILED",
    "LOGISTICS_LOST",
    "LOGISTICS_COD_REJECTED",
}


def test_logistics_status_enum_matches_shopee():
    assert {s.value for s in ShopeeLogisticsStatus} == SHOPEE_LOGISTICS_STATUSES


def test_dead_logistics_statuses_are_invalid_and_canceled_only():
    shopee = {"LOGISTICS_INVALID", "LOGISTICS_REQUEST_CANCELED"}
    # Plus a cancelled TikTok Shop package (T18.5), a name Shopee doesn't use.
    assert DEAD_LOGISTICS_STATUSES == shopee | {"CANCELLED"}
    assert DEAD_LOGISTICS_STATUSES & SHOPEE_LOGISTICS_STATUSES == shopee


@pytest.mark.parametrize(
    ("status", "superseded", "live"),
    [
        ("LOGISTICS_READY", None, True),
        ("LOGISTICS_PICKUP_DONE", None, True),
        (None, None, True),  # a package without a status is not dead
        ("LOGISTICS_INVALID", None, False),
        ("LOGISTICS_REQUEST_CANCELED", None, False),
        ("LOGISTICS_READY", datetime(2026, 12, 6, tzinfo=UTC), False),  # Shopee dropped it
        ("SOMETHING_NEW_FROM_SHOPEE", None, True),  # unknown statuses stay live
    ],
)
def test_order_info_response_live_flag(status, superseded, live):
    info = MarketplacePackage(id=1, order_sn="S", logistics_status=status, superseded_at=superseded)
    assert ShopeeOrderInfoResponse.model_validate(info).live is live
