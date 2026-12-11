"""The database half of scripts/shopee_format_report.py on PostgreSQL."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import InternalError

from scripts import shopee_format_report as report
from src.models import (
    BOMDetailMarketplace,
    BOMHeaderMarketplace,
    OutboundItem,
    ShopeeOrderItemList,
)

from .factories import add_item, add_order, add_stock, add_user

SN = "260101TEST0001"
LINES = [  # (listing, sku): one per way of finding an item
    (1, None),
    (2, None),
    (3, "A01_001"),
    (4, "a01_001 "),
    (5, "NOPE"),
    (6, None),
]


@pytest.fixture
def db(pg_session_factory):
    with pg_session_factory() as session:
        add_user(session)
        add_item(session)
        add_stock(session)
        add_order(session, SN, tracking="SPXID0123456789", carrier="SPX")
        for listing in (1, 2):
            session.add(BOMHeaderMarketplace(shopee_id=listing, marketplace="Shopee"))
        session.flush()
        session.add(BOMDetailMarketplace(id=1, shopee_id=1, component_sku="A01_001"))
        for listing, sku in LINES:
            session.add(ShopeeOrderItemList(order_sn=SN, item_id=listing, model_sku=sku))
        for content in (SN, "SPXID0123456789", "576123456789012345", "JX1234567890"):
            session.add(
                OutboundItem(content=content, owner_user="operator", created_at=datetime.now(UTC))
            )
        session.commit()
        yield session


def test_lines_are_sorted_by_how_they_find_an_item(db):
    out = "\n".join(report.database_report(db, 30))
    for how in (
        "1 listing BOM with parts",
        "2 listing BOM without parts (cannot be picked)",
        "3 own SKU, in our items",
        "4 SKU differs from ours only by case or spaces",
        "5 SKU not in our items",
        "7 no SKU and no BOM",
    ):
        assert f"{how}: 1 lines, 1 listings" in out
    assert "listing BOMs without parts: 1" in out


def test_scans_without_a_shopee_order_stand_out(db):
    out = "\n".join(report.database_report(db, 30))
    assert "Shopee order number: 9x6 Ax4" not in out  # formats, the same for every order number
    assert "Shopee order number: 9x6 mixed x8 (1)" in out
    assert "Shopee tracking number: Ax5 9x10 (1)" in out
    assert "NO Shopee order: 9x18 (1), Ax2 9x10 (1)" in out
    assert "of those, looks like a TikTok/Tokopedia order id (18 digits): 1" in out
    for secret in (SN, "SPXID0123456789", "576123456789012345", "JX1234567890", "A01_001", "NOPE"):
        assert secret not in out


def test_the_report_cannot_write(db, monkeypatch):
    monkeypatch.setitem(report._CATALOG, "x", "DELETE FROM warehouse.stocks RETURNING 1")
    with pytest.raises(InternalError, match="read-only"):
        report.database_report(db, 30)
    db.rollback()
    assert db.execute(text("SELECT count(*) FROM warehouse.stocks")).scalar_one() == 1
