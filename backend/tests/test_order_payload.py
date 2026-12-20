"""Order lines that resolve to no BOM (BOM_RESOLUTION_TEST_REVIEW §6, Q5-Q7)."""

from datetime import UTC, datetime
from types import SimpleNamespace as N

from src.models import MarketplaceOrder, ShopeeOrderItemBOMResponse, MarketplaceOrderLine
from src.services import task_service
from src.services.order_payload import components
from src.services.queries.catalog import Catalog


def _line(item_id, name, model_name=None, sku=None, qty=1, model_id=None):
    return N(
        item_id=item_id,
        model_id=model_id,
        item_name=name,
        model_name=model_name,
        item_sku=sku,
        model_sku=None,
        model_quantity_purchased=qty,
    )


def _catalog(items=None):
    catalog = Catalog(None)  # caches filled by hand: no queries
    catalog.marketplace = {}
    catalog.standard = {}
    catalog.items = items or {}
    return catalog


def _rows(lines, catalog=None):
    got = components(N(item_list=lines, source="shopee"), catalog or _catalog())
    return [(c.component_sku, c.component_name, c.quantity) for c in got]


def test_unresolved_variants_of_one_listing_stay_separate_lines():
    # Q6: the fallback name carries the variant, so two variants are two lines.
    rows = _rows(
        [
            _line(13, "Cookie box", "Chocolate", qty=3, model_id=131),
            _line(13, "Cookie box", "Vanilla", qty=4, model_id=132),
            _line(11, "Custom cake", qty=1),
        ]
    )
    assert rows == [
        ("", "Cookie box · Chocolate", 3),
        ("", "Cookie box · Vanilla", 4),
        ("", "Custom cake", 1),
    ]


def test_a_catalog_item_name_still_wins_over_the_listing_name():
    catalog = _catalog({"A01_001": N(item_name="Flour", location="A1")})
    rows = _rows([_line(1, "Listing", "Big", sku="A01_001", qty=2)], catalog)
    assert rows == [("A01_001", "Flour", 2)]


def test_order_lines_load_in_id_order():
    # Q7: "first line" is deterministic: the relationship sorts by id.
    order_by = MarketplaceOrder.item_list.property.order_by
    assert [str(c) for c in order_by] == [str(MarketplaceOrderLine.__table__.c.id)]


def test_order_tasks_count_each_no_sku_line(monkeypatch):
    # Q5: two different no-SKU items are two requirements, not one "unknown".
    order = N(order_sn="X", owner_user="eko", ship_by=datetime.now(UTC), status="PROCESSED")
    payload = N(
        item_list=[
            ShopeeOrderItemBOMResponse(component_sku="", component_name="Cake A", quantity=1),
            ShopeeOrderItemBOMResponse(component_sku="", component_name="Cake B", quantity=2),
            ShopeeOrderItemBOMResponse(component_sku="A01_001", component_name="Flour", quantity=1),
        ]
    )
    monkeypatch.setattr(task_service.queries, "get_shopee_order_data", lambda _u: [order])
    monkeypatch.setattr(task_service.queries, "get_pie_data", lambda **_k: [])
    monkeypatch.setattr(task_service, "build_shopee_order_responses", lambda _o: [payload])

    (task,) = task_service.order_tasks("eko")
    assert (task.state, task.done_skus, task.required_skus) == ("not_started", 0, 3)
