"""T16.5: scripts.reconcile_packages refetches orders with several packages (PostgreSQL)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from scripts import reconcile_packages as script
from src.models import (
    ILImageInfo,
    ODItemList,
    ODPackageList,
    ODRecipientAddress,
    MarketplacePackage,
    ShpOrderDetails,
)
from src.services import queries, shopee_service

from .factories import add_order


def _detail(sn, packages):
    return ShpOrderDetails(
        order_sn=sn,
        order_status="COMPLETED",
        ship_by_date=datetime.now(UTC) + timedelta(days=2),
        item_list=[
            ODItemList(
                item_id=900000001,
                item_name="Synthetic",
                item_sku="Z90_001",
                model_quantity_purchased=1,
                image_info=ILImageInfo(image_url="http://example.invalid/i.jpg"),
            )
        ],
        package_list=[
            ODPackageList(package_number=n, logistics_status=s, shipping_carrier="X")
            for n, s in packages
        ],
        split_up=True,
        recipient_address=ODRecipientAddress(name="N", city="C"),
    )


def _seed(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, "REARR", status="SHIPPED")
        add_order(db, "SINGLE", status="SHIPPED")
        db.flush()
        for sn, pkgs in (("REARR", ["STALE", "NEW"]), ("SINGLE", ["ONLY"])):
            for p in pkgs:
                db.add(
                    MarketplacePackage(
                        order_sn=sn, package_number=p, logistics_status="LOGISTICS_READY"
                    )
                )
        db.commit()


def test_only_orders_with_several_packages_are_selected(pg_session_factory):
    _seed(pg_session_factory)
    assert queries.multi_package_order_sns() == ["REARR"]


async def test_reconcile_supersedes_the_stale_row_and_counts(pg_session_factory, monkeypatch):
    _seed(pg_session_factory)
    asked = []

    async def fake_fetch(chunk):
        asked.append(chunk)
        return (
            [_detail("REARR", [("NEW", "LOGISTICS_DELIVERY_DONE"), ("DEAD", "LOGISTICS_INVALID")])],
            {},
            set(),
        )

    async def no_close():
        return None

    monkeypatch.setattr(shopee_service, "fetch_chunk_details", fake_fetch)
    monkeypatch.setattr(script.redis_mgr, "close", no_close)

    result = await script.reconcile(queries.multi_package_order_sns())

    assert asked == [["REARR"]]  # SINGLE is never asked for
    assert result["newly_superseded"] == 1 and result["chunks_failed"] == 0
    with pg_session_factory() as db:
        rows = {
            r.package_number: r
            for r in db.execute(
                select(MarketplacePackage).where(MarketplacePackage.order_sn == "REARR")
            ).scalars()
        }
    assert rows["STALE"].superseded_at is not None
    assert (
        rows["NEW"].superseded_at is None
        and rows["NEW"].logistics_status == "LOGISTICS_DELIVERY_DONE"
    )
    assert rows["DEAD"].superseded_at is None  # returned by Shopee, so kept as dead, not superseded


async def test_failed_chunk_is_reported_and_changes_nothing(pg_session_factory, monkeypatch):
    _seed(pg_session_factory)

    async def broken(chunk):
        raise RuntimeError("shopee down")

    async def no_close():
        return None

    monkeypatch.setattr(shopee_service, "fetch_chunk_details", broken)
    monkeypatch.setattr(script.redis_mgr, "close", no_close)

    result = await script.reconcile(["REARR"])
    assert result["chunks_failed"] == 1 and result["newly_superseded"] == 0


def test_without_confirm_nothing_is_fetched(pg_session_factory, capsys):
    _seed(pg_session_factory)
    assert script.main([]) == 2
    assert "1 order(s)" in capsys.readouterr().out
