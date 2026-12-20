"""T13.2 (P-80, V2_STOCK_DELTA rounds 7-9): the parts that sell, resolved like orders, and which
of them have located stock (PostgreSQL)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from scripts.seed_dev.seed import seed
from src.models import (
    BOMDetail,
    ListingBOMPart,
    BOMHeader,
    ListingBOM,
    MarketplaceOrder,
    MarketplaceOrderLine,
)
from src.services import queries
from src.services.order_payload import components
from src.services.queries.catalog import Catalog, listing_key

from .factories import add_item, add_order, add_stock

NOW = datetime.now(UTC)


def _line(db, sn, *, item_id=None, model_id=None, item_sku=None, model_sku=None):
    db.add(
        MarketplaceOrderLine(
            order_sn=sn,
            item_id=str(item_id) if item_id else None,
            model_id=str(model_id) if model_id else None,
            item_sku=item_sku,
            model_sku=model_sku,
            model_quantity_purchased=1,
        )
    )


def _bom(db, sku, *children):
    header = BOMHeader(sku=sku, quantity_standard=1)
    db.add(header)
    db.flush()
    for child in children:
        db.add(BOMDetail(bom_header_id=header.id, component_sku=child, quantity_standard=2))


def _seed(factory):
    with factory() as db:
        for sku in ("P1", "P2", "P3", "KIT", "LOOSE", "OLD", "ZERO", "EMPTYKIT", "VARIANT"):
            add_item(db, sku, name=f"name {sku}")
        _bom(db, "KIT", "P3")  # assembled: never listed, its part is
        _bom(db, "EMPTYKIT")  # a header without details is a plain item, like the order code
        db.add(ListingBOM(listing_id="111", item_name="listing"))
        db.add(ListingBOM(listing_id="999", item_name="no parts"))
        db.flush()
        db.add_all(
            [
                ListingBOMPart(listing_id="111", component_sku="P1", quantity_standard=1),
                ListingBOMPart(listing_id="111", component_sku="KIT", quantity_standard=1),
            ]
        )
        add_order(db, "A", ship_by=NOW - timedelta(days=3))
        _line(db, "A", item_id=111, item_sku="IGNORED")  # marketplace BOM wins over the SKU
        _line(db, "A", item_id=222, item_sku="LOOSE")  # by its own SKU
        _line(db, "A", item_id=333, item_sku="GHOST")  # not in the catalogue
        _line(db, "A", item_id=999, item_sku="P2")  # marketplace header without parts: nothing
        _line(db, "A", item_id=444, model_id=445, item_sku="P2", model_sku="VARIANT")
        _line(db, "A", item_id=555, item_sku="EMPTYKIT")
        add_order(db, "B", ship_by=NOW - timedelta(days=10))
        _line(db, "B", item_id=111)
        _line(db, "B", item_id=666, item_sku="ZERO")
        add_order(db, "OLD", ship_by=NOW - timedelta(days=120))
        _line(db, "OLD", item_id=777, item_sku="OLD")
        add_stock(db, "P1", 5, "203")  # located
        add_stock(db, "LOOSE", 2, None)  # stock, but no location
        add_stock(db, "ZERO", 0, "210")  # a location, but nothing there
        db.commit()


def test_parts_sold_resolve_like_orders(pg_session_factory):
    _seed(pg_session_factory)
    parts = {p.sku: p for p in queries.parts_sold(90)}
    assert set(parts) == {"P1", "P3", "LOOSE", "GHOST", "VARIANT", "EMPTYKIT", "ZERO"}
    assert parts["P1"].lines == 2 and parts["P3"].lines == 2  # orders A and B
    assert parts["P1"].located and not parts["ZERO"].located
    assert parts["LOOSE"].unlocated_qty == 2
    assert parts["GHOST"].item_name is None
    assert [p.sku for p in queries.parts_sold(90)][:2] == ["P1", "P3"]  # most lines first


def test_the_window_follows_ship_by(pg_session_factory):
    _seed(pg_session_factory)
    assert "OLD" in {p.sku for p in queries.parts_sold(200)}
    assert {p.sku for p in queries.parts_sold(5)} == {
        "P1", "P3", "LOOSE", "GHOST", "VARIANT", "EMPTYKIT"
    }  # fmt: skip


def test_coverage_counts_and_the_to_record_list(pg_session_factory):
    _seed(pg_session_factory)
    cov = queries.location_coverage(90)
    assert (cov.days, cov.sold, cov.located) == (90, 7, 1)
    assert "P1" not in {p.sku for p in cov.unrecorded}
    assert len(cov.unrecorded) == 6


def test_same_parts_as_the_order_payload_on_the_dev_seed(pg_session_factory):
    """Oracle: the leaves order_payload builds for every order in the window."""
    seed()
    with pg_session_factory() as db:
        orders = db.execute(select(MarketplaceOrder)).scalars().all()
        catalog = Catalog(db)
        lines = [line for o in orders for line in o.item_list or []]
        catalog.load_marketplace(
            listing_key(o.source, r) for o in orders for r in o.item_list or []
        )
        catalog.load_standard_closure(
            {r.model_sku or r.item_sku for r in lines}
            | {c for bom in catalog.marketplace.values() if bom for c, _ in bom[2]}
        )
        catalog.load_items(catalog.all_standard_skus())
        cutoff = datetime.now(UTC) - timedelta(days=90)
        expected = {
            c.component_sku
            for o in orders
            if o.ship_by > cutoff
            for c in components(o, catalog)
            if c.component_sku and not c.component_sku.startswith("MP:")
        }
    assert expected  # the seed has orders in the window
    assert {p.sku for p in queries.parts_sold(90)} == expected


def test_the_admin_route_returns_the_coverage(pg_session_factory):
    from src.routers import admin

    _seed(pg_session_factory)
    body = admin.get_unrecorded_parts(None, days=90)
    assert (body.days, body.sold, body.located) == (90, 7, 1)
    assert body.unrecorded[0].sku == "P3" and body.unrecorded[0].lines == 2
    assert {p.sku for p in body.unrecorded} == {
        "P3",
        "LOOSE",
        "GHOST",
        "VARIANT",
        "EMPTYKIT",
        "ZERO",
    }
