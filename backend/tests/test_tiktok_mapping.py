"""T18.5: a TikTok Shop order → our rows (P-277–P-280; findings F18, F26, F27, F33)."""

from datetime import UTC, datetime

import pytest

from src.services.tiktok import mapping as mp
from src.services.tiktok.mapping import map_order

DEADLINE = 1_765_000_000
ORDER_ID = "579000000000000001"


def line(n=1, sku_id="S1", **extra):
    return {
        "id": f"L{n}",
        "product_id": "1729000000000000000",
        "product_name": "Kue A",
        "sku_id": sku_id,
        "sku_name": "Original",
        "seller_sku": "SKU-1",
        "sku_image": "https://example.invalid/a.jpg",
        "package_id": "1154000000000000001",
        "tracking_number": "JX1234567890",
        "package_status": "PROCESSING",
        **extra,
    }


def order(**extra):
    base = {
        "id": ORDER_ID,
        "status": "AWAITING_SHIPMENT",
        "commerce_platform": "TOKOPEDIA",
        "rts_sla_time": DEADLINE,
        "shipping_provider": "J&T Express",
        "delivery_option_name": "Same Day 8 hours",
        "buyer_message": "",
        "packages": [{"id": "1154000000000000001"}],
        "line_items": [line()],
        "recipient_address": {
            "name": "Buyer",
            "district_info": [
                {"address_level_name": "Country", "address_name": "Indonesia"},
                {"address_level_name": "Kota/Kabupaten", "address_name": "Kota Bandung"},
            ],
        },
    }
    return {**base, **extra}


@pytest.mark.parametrize(
    ("tiktok", "ours"),
    [
        ("AWAITING_SHIPMENT", "READY_TO_SHIP"),
        ("AWAITING_COLLECTION", "PROCESSED"),
        ("IN_TRANSIT", "SHIPPED"),
        ("DELIVERED", "TO_CONFIRM_RECEIVE"),
        ("COMPLETED", "COMPLETED"),
        ("CANCELLED", "CANCELLED"),
    ],
)
def test_each_status_maps_to_its_shopee_twin(tiktok, ours):
    m = map_order(order(status=tiktok))
    assert m is not None
    assert (m.status, m.marketplace_status, m.issues, m.skip) == (ours, tiktok, [], None)


@pytest.mark.parametrize("status", ["UNPAID", "ON_HOLD"])
def test_unpaid_and_on_hold_are_skipped_quietly(status):
    # F27: an ON_HOLD order has no deadline, packages or address.
    m = map_order({"id": ORDER_ID, "status": status, "line_items": [line()]})
    assert m is not None and m.skip == "skipped" and m.issues == []


def test_the_fields_people_and_the_warehouse_read():
    m = map_order(order())
    assert m is not None
    assert m.platform == "tokopedia"
    assert m.ship_by == datetime.fromtimestamp(DEADLINE, UTC)
    assert (m.carrier, m.delivery_option) == ("J&T Express", "Same Day 8 hours")
    assert (m.recipient_name, m.recipient_city, m.note) == ("Buyer", "Kota Bandung", None)
    assert m.packages == [
        mp.Package("1154000000000000001", "PROCESSING", "JX1234567890"),
    ]


def test_the_deadline_falls_back_to_the_shipping_due_time():
    m = map_order(order(rts_sla_time=None, shipping_due_time=DEADLINE + 60))
    assert m is not None and m.ship_by == datetime.fromtimestamp(DEADLINE + 60, UTC)


def test_one_line_per_unit_is_folded_per_sku_without_cancelled_lines():
    lines = [
        line(1),
        line(2),
        line(3),
        line(4, display_status="CANCELLED"),
        line(5, sku_id="S2", seller_sku=None),
    ]
    m = map_order(order(line_items=lines))
    assert m is not None
    assert [(x.model_id, x.quantity, x.sku) for x in m.lines] == [
        ("S1", 3, "SKU-1"),
        ("S2", 1, None),
    ]
    first = m.lines[0]
    assert (first.item_id, first.item_name, first.model_name) == (
        "1729000000000000000",
        "Kue A",
        "Original",
    )


def test_a_bulk_order_counts_every_unit():
    m = map_order(order(line_items=[line(n) for n in range(40)]))
    assert m is not None and [x.quantity for x in m.lines] == [40]


def test_a_quantity_field_is_used_if_tiktok_ever_sends_one():
    m = map_order(order(line_items=[line(1, quantity=3), line(2)]))
    assert m is not None and m.lines[0].quantity == 4


def test_without_a_deadline_an_open_order_is_an_issue_and_not_stored():
    m = map_order(order(rts_sla_time=None))
    assert m is not None and m.skip == "unstorable"
    assert m.issues == [mp.Issue(mp.MISSING_DEADLINE, "AWAITING_SHIPMENT")]


def test_without_a_deadline_a_cancelled_order_is_no_issue():
    # F33: orders without package or deadline were cancelled early.
    m = map_order(order(status="CANCELLED", rts_sla_time=None, packages=[], line_items=[line()]))
    assert m is not None and m.skip is None and m.issues == [] and m.gone


def test_an_id_less_stub_is_not_an_order():
    assert map_order({"has_updated_recipient_address": False, "packages": []}) is None


def test_an_unfamiliar_platform_is_still_handled_with_a_dev_issue():
    m = map_order(order(commerce_platform="TIKTOK_SHOP_APP"))
    assert m is not None
    assert (m.platform, m.status, m.skip) == ("TIKTOK_SHOP_APP", "READY_TO_SHIP", None)
    assert m.issues == [mp.Issue(mp.UNKNOWN_PLATFORM, "TIKTOK_SHOP_APP")]


def test_a_missing_platform_is_an_issue_too():
    m = map_order(order(commerce_platform=None))
    assert m is not None and m.platform == "unknown"
    assert m.issues == [mp.Issue(mp.UNKNOWN_PLATFORM, None)]


@pytest.mark.parametrize("status", ["PARTIALLY_SHIPPING", "SOMETHING_NEW", None])
def test_an_unfamiliar_status_is_an_issue_and_not_pickable(status):
    m = map_order(order(status=status))
    assert m is not None and m.status == mp.NEEDS_ATTENTION and m.skip is None
    assert m.issues == [mp.Issue(mp.UNKNOWN_STATUS, status)]


def test_a_bundle_needs_attention():
    m = map_order(order(line_items=[line(combined_listing_skus=[{"sku_id": "X"}])]))
    assert m is not None and m.status == mp.NEEDS_ATTENTION
    assert m.issues == [mp.Issue(mp.BUNDLE)]


def test_an_open_order_without_lines_needs_attention():
    m = map_order(order(line_items=[]))
    assert m is not None and m.status == mp.NEEDS_ATTENTION
    assert m.issues == [mp.Issue(mp.MISSING_FIELD, "line_items")]


def test_the_split_or_combine_tag_is_only_reported():
    m = map_order(order(split_or_combine_tag="combined"))
    assert m is not None and m.split_or_combine == "combined" and m.issues == []


def test_each_package_takes_its_own_lines_tracking():
    lines = [
        line(1, package_id="P1", tracking_number="T1", package_status="PROCESSING"),
        line(2, sku_id="S2", package_id="P2", tracking_number=None, package_status="TO_FULFILL"),
    ]
    m = map_order(order(packages=[{"id": "P1"}, {"id": "P2"}], line_items=lines))
    assert m is not None
    assert m.packages == [
        mp.Package("P1", "PROCESSING", "T1"),
        mp.Package("P2", "TO_FULFILL", None),
    ]


def test_an_order_level_tracking_number_fills_a_single_package():
    m = map_order(order(tracking_number="JX9", line_items=[line(tracking_number=None)]))
    assert m is not None and m.packages[0].tracking_number == "JX9"
