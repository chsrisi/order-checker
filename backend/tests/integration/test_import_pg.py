"""T11.6 on PostgreSQL: the warehouse import (DEV_SCOPE_DELTA DQ7-DQ9, P-53).

Stock targets run in both ``STOCK_LOCATION_MODE``s.
"""

import io
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import func, select

from fake_redis import FakeRedis
from scripts import import_warehouse as cli
from src.models import (
    AuditLog,
    BOMDetail,
    ListingBOMPart,
    BOMHeader,
    ListingBOM,
    Stock,
    StocksLog,
    User,
    WarehouseItem,
)
from src.services import auth_service, import_service
from src.services.import_service import run

from .factories import add_item, add_stock


def workbook(**sheets) -> bytes:
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        ws = book.create_sheet(name)
        for row in rows:
            ws.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


ITEMS = ["IDBrng", "NmBrng", "HargaJual"]


@pytest.fixture
def db(pg_session_factory, monkeypatch, tmp_path):
    fake = FakeRedis()
    monkeypatch.setattr(import_service, "redis_mgr", fake)
    monkeypatch.setenv("IMPORTS_DIR", str(tmp_path / "imports"))
    monkeypatch.setattr(import_service.config, "PRODUCTION_RULES", False)
    return pg_session_factory


@pytest.fixture(params=["multi", "single"])
def mode(request, monkeypatch):
    monkeypatch.setenv("STOCK_LOCATION_MODE", request.param)
    return request.param


def items(factory):
    with factory() as s:
        return {
            i.sku: (i.item_name, i.sell_price) for i in s.execute(select(WarehouseItem)).scalars()
        }


def bins(factory):
    with factory() as s:
        return {(r.sku, r.location): r.stock for r in s.execute(select(Stock)).scalars()}


def counts(report, table):
    return report["tables"][f"warehouse.{table}"]


def codes(report):
    return [(e["code"], e["part"], e["values"]) for e in report["errors"]]


# --- items ---


def test_items_update_dry_run_then_apply(db):
    with db() as s:
        add_item(s, "A1", name="Old")
        s.commit()
    data = workbook(MsBarang=[ITEMS, ["A1", "Jar", 1500], ["B2", "Box", 900]])

    dry = run(data, "items", "update", apply=False, actor="maint")
    assert dry["applied"] is False and dry["errors"] == []
    assert counts(dry, "items") == {
        "read": 2,
        "skipped": 0,
        "inserted": 1,
        "updated": 1,
        "deleted": 0,
    }
    assert items(db) == {"A1": ("Old", None)}  # the dry run wrote nothing

    done = run(data, "items", "update", apply=True, actor="maint")
    assert done["applied"] is True and done["tables"] == dry["tables"]
    assert items(db) == {"A1": ("Jar", 1500.0), "B2": ("Box", 900.0)}
    with db() as s:
        audit = s.execute(select(AuditLog.action, AuditLog.ok).order_by(AuditLog.id)).all()
    assert audit == [("warehouse.import.dry_run", True), ("warehouse.import", True)]


def test_items_seed_drops_unused_items_and_refuses_used_ones(db):
    with db() as s:
        for sku in ("A1", "OLD", "USED"):
            add_item(s, sku)
        add_stock(s, "USED", 4, "R1")
        s.commit()
    data = workbook(Items=[ITEMS, ["A1", "Jar", 1]])
    refused = run(data, "items", "seed", apply=True, actor="maint")
    assert codes(refused) == [("still_referenced", "items", ["USED"])]
    assert refused["applied"] is False and set(items(db)) == {"A1", "OLD", "USED"}

    data = workbook(Items=[ITEMS, ["A1", "Jar", 1], ["USED", "Kept", 2]])
    done = run(data, "items", "seed", apply=True, actor="maint")
    assert done["applied"] and counts(done, "items")["deleted"] == 1
    assert set(items(db)) == {"A1", "USED"}


# --- stocks, both modes ---


def test_stocks_update_goes_through_the_stock_log(db, mode):
    with db() as s:
        add_item(s, "A1")
        add_item(s, "B2")
        add_stock(s, "A1", 5, "R1")
        add_stock(s, "A1", 2, "R2")
        s.commit()
    data = workbook(Stocks=[["IDBrng", "Stok", "LocDef"], ["A1", 9, "R1"], ["B2", 3, "R3"]])
    report = run(data, "stocks", "update", apply=True, actor="maint", ref="imp1")
    assert report["applied"]
    if mode == "multi":
        assert bins(db) == {("A1", "R1"): 9, ("A1", "R2"): 2, ("B2", "R3"): 3}
    else:  # one bin per SKU: R2 folded into R1, then set
        assert bins(db) == {("A1", "R1"): 9, ("B2", "R3"): 3}
    with db() as s:
        refs = set(s.execute(select(StocksLog.ref_type, StocksLog.ref_id, StocksLog.actor)).all())
    assert ("import", "imp1", "maint") in refs


def test_stocks_seed_empties_bins_the_sheet_does_not_name(db, mode):
    with db() as s:
        add_item(s, "A1")
        add_item(s, "B2")
        add_stock(s, "A1", 5, "R1")
        add_stock(s, "A1", 2, None)
        add_stock(s, "B2", 7, "R9")
        s.commit()
    data = workbook(Stocks=[["IDBrng", "Stok", "LocDef"], ["A1", 4, "R1"]])
    report = run(data, "stocks", "seed", apply=True, actor="maint")
    assert report["applied"]
    assert bins(db) == {("A1", "R1"): 4}
    assert counts(report, "stocks")["deleted"] == (2 if mode == "multi" else 1)


def test_stock_errors_block_the_apply(db, mode):
    with db() as s:
        add_item(s, "A1")
        s.commit()
    data = workbook(Stocks=[["IDBrng", "Stok"], ["A1", -1], ["NOPE", 3]])
    report = run(data, "stocks", "update", apply=True, actor="maint")
    assert codes(report) == [
        ("unknown_sku", "stocks", ["NOPE"]),
        ("negative_stock", "stocks", ["A1"]),
    ]
    assert bins(db) == {}


# --- BOMs ---


def test_bom_update_replaces_details_of_the_parents_in_the_sheet(db):
    with db() as s:
        for sku in ("P1", "P2", "C1", "C2", "C3"):
            add_item(s, sku)
        s.flush()
        s.add_all(
            [BOMHeader(sku="P1", quantity_standard=1), BOMHeader(sku="P2", quantity_standard=1)]
        )
        s.flush()
        ids = dict(s.execute(select(BOMHeader.sku, BOMHeader.id)).all())
        s.add_all(
            [
                BOMDetail(bom_header_id=ids["P1"], component_sku="C1", quantity_standard=1),
                BOMDetail(bom_header_id=ids["P2"], component_sku="C1", quantity_standard=1),
            ]
        )
        s.commit()
    data = workbook(
        BomHeader=[["IDParent", "QtyStdr", "F5"], ["P1", 2, 1.5]],
        BomDetail=[["ID", "IDParent", "IDBB", "QtyBBStdr"], [8, "P1", "C3", 1], [7, "P1", "C2", 4]],
    )
    report = run(data, "bom", "update", apply=True, actor="maint")
    assert report["applied"], report["errors"]
    with db() as s:
        rows = s.execute(
            select(BOMHeader.sku, BOMDetail.component_sku, BOMDetail.quantity_standard)
            .join(BOMHeader, BOMHeader.id == BOMDetail.bom_header_id)
            .order_by(BOMDetail.id)
        ).all()
        header = s.execute(select(BOMHeader).filter(BOMHeader.sku == "P1")).scalar_one()
    assert rows == [("P2", "C1", 1), ("P1", "C2", 4), ("P1", "C3", 1)]  # P2 untouched; by ID
    assert (header.quantity_standard, header.factor_f5) == (2, 1.5)
    assert counts(report, "bom_details")["deleted"] == 1


def test_bom_details_without_a_header_or_item(db):
    with db() as s:
        add_item(s, "P1")
        s.commit()
    data = workbook(
        BomHeader=[["IDParent"], ["P1"]],
        BomDetail=[["IDParent", "IDBB"], ["P1", "GHOST"], ["NOHEAD", "P1"]],
    )
    report = run(data, "bom", "update", apply=True, actor="maint")
    assert codes(report) == [
        ("unknown_sku", "bom_details", ["GHOST"]),
        ("unmatched_detail", "bom_details", ["NOHEAD"]),
    ]


def test_marketplace_bom_seed(db):
    with db() as s:
        add_item(s, "C1")
        s.add(ListingBOM(listing_id="5", item_name="gone"))
        s.commit()
    data = workbook(
        Header=[
            ["IDParent", "IDVarian", "Varian", "DescParent"],
            [100, 900, "Red", "Jar"],
            [200, None, None, "Box"],
        ],  # fmt: skip
        Detail=[["IDVarian", "IDBB", "QtyBBStdr"], [900, "C1", 2], [200, "C1", 1]],
    )
    report = run(data, "bom_marketplace", "seed", apply=True, actor="maint")
    assert report["applied"], report["errors"]
    with db() as s:
        headers = (
            s.execute(select(ListingBOM.listing_id).order_by(ListingBOM.listing_id)).scalars().all()
        )
        details = s.execute(
            select(ListingBOMPart.listing_id, ListingBOMPart.quantity_standard).order_by(
                ListingBOMPart.id
            )
        ).all()
    assert headers == ["200", "900"]
    assert details == [("900", 2), ("200", 1)]

    orphan = workbook(
        Header=[["IDParent", "Varian"], [100, None]], Detail=[["IDVarian", "IDBB"], [7, "C1"]]
    )
    assert codes(run(orphan, "bom_marketplace", "update", apply=False, actor="m")) == [
        ("unmatched_detail", "mp_details", ["7"])
    ]


def test_a_long_listing_id_is_kept_digit_for_digit(db):
    """A float holds about 16 digits: TikTok's 19 used to come out changed (T18.1)."""
    listing = "1729582718312380457"
    with db() as s:
        add_item(s, "C1")
        s.commit()
    data = workbook(
        Header=[["IDParent", "DescParent"], [listing, "Set"]],
        Detail=[["IDParent", "IDBB", "QtyBBStdr"], [listing, "C1", 2]],
    )
    report = run(data, "bom_marketplace", "update", apply=True, actor="maint")
    assert report["applied"], report["errors"]
    with db() as s:
        assert s.execute(select(ListingBOM.source, ListingBOM.listing_id)).all() == [
            ("shopee", listing)
        ]
        assert s.execute(select(ListingBOMPart.listing_id)).scalars().all() == [listing]


# --- all, atomicity ---


def test_all_uses_the_sheets_it_finds_in_one_transaction(db, monkeypatch):
    data = workbook(
        MsBarang=[ITEMS, ["A1", "Jar", 1], ["C1", "Lid", 2]],
        BomHeader=[["IDParent"], ["A1"]],
        BomDetail=[["IDParent", "IDBB"], ["A1", "C1"]],
    )
    report = run(data, "all", "update", apply=False, actor="maint")
    assert report["errors"] == [] and set(report["sheets"]) == {
        "items",
        "bom_headers",
        "bom_details",
    }

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(import_service, "insert", boom)  # the BOM detail insert fails
    with pytest.raises(RuntimeError):
        run(data, "all", "update", apply=True, actor="maint")
    assert items(db) == {}  # the items written before it are rolled back too
    with db() as s:
        assert s.execute(select(func.count()).select_from(BOMHeader)).scalar_one() == 0
        assert (
            s.execute(select(AuditLog.ok).order_by(AuditLog.id.desc())).scalars().first() is False
        )


# --- the endpoints and the CLI ---


@pytest.fixture
def as_role(db):
    from src.main import app

    def login(scope):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="maint", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def upload(client, data, target="items", mode="update"):
    return client.post(
        "/admin/imports",
        files={"file": ("master.xlsx", data, "application/octet-stream")},
        data={"target": target, "mode": mode},
    )


@pytest.mark.parametrize("role", ["admin", "dev"])  # admins too since DQ19
def test_upload_then_apply(as_role, db, role):
    client = as_role(role)
    data = workbook(Items=[ITEMS, ["A1", "Jar", 1]])
    dry = upload(client, data)
    assert dry.status_code == 200, dry.text
    body = dry.json()
    assert body["applied"] is False and body["confirm_required"] is False
    assert items(db) == {}
    applied = client.post(f"/admin/imports/{body['import_id']}/apply", json={})
    assert applied.status_code == 200 and applied.json()["applied"] is True
    assert items(db) == {"A1": ("Jar", 1.0)}
    again = client.post(f"/admin/imports/{body['import_id']}/apply", json={})
    assert (again.status_code, again.json()["code"]) == (404, "import_not_found")


def test_upload_with_errors_has_nothing_to_apply(as_role, db, tmp_path):
    body = upload(
        as_role("dev"), workbook(Stocks=[["IDBrng", "Stok"], ["NOPE", 1]]), "stocks"
    ).json()
    assert body["import_id"] is None and body["errors"][0]["code"] == "unknown_sku"
    assert list((tmp_path / "imports").glob("*.xlsx")) == []


def test_bad_uploads(as_role, db, monkeypatch):
    client = as_role("dev")
    bad = upload(client, b"not a workbook")
    assert (bad.status_code, bad.json()["code"]) == (400, "import_bad_file")
    monkeypatch.setattr(import_service, "MAX_BYTES", 10)
    big = upload(client, workbook(Items=[ITEMS]))
    assert (big.status_code, big.json()["code"]) == (413, "import_too_large")
    assert upload(client, b"x", target="everything").status_code == 422
    assert as_role("client").post("/admin/imports").status_code == 403


def test_a_production_seed_needs_the_target_typed(as_role, db, monkeypatch):
    monkeypatch.setattr(import_service.config, "PRODUCTION_RULES", True)
    client = as_role("dev")
    body = upload(client, workbook(Items=[ITEMS, ["A1", "Jar", 1]]), mode="seed").json()
    assert body["confirm_required"] is True
    url = f"/admin/imports/{body['import_id']}/apply"
    refused = client.post(url, json={"confirm": "stocks"})
    assert (refused.status_code, refused.json()["code"]) == (400, "import_confirm_required")
    assert client.post(url, json={"confirm": "items"}).json()["applied"] is True


def test_one_import_at_a_time(as_role, db):
    import asyncio

    asyncio.run(import_service.redis_mgr.set_nx(import_service.LOCK_KEY, "other", ex=60))
    busy = upload(as_role("dev"), workbook(Items=[ITEMS, ["A1", "Jar", 1]]))
    assert (busy.status_code, busy.json()["code"]) == (409, "import_busy")
    asyncio.run(import_service.redis_mgr.delete(import_service.LOCK_KEY))
    assert upload(as_role("dev"), workbook(Items=[ITEMS, ["A1", "Jar", 1]])).status_code == 200


def test_cli_and_console_give_the_same_report(as_role, db, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "redis_mgr", import_service.redis_mgr)
    monkeypatch.setattr(import_service.redis_mgr, "initialize", lambda: None, raising=False)
    data = workbook(Items=[ITEMS, ["A1", "Jar", 1], [None, "x", 1]])
    path = tmp_path / "master.xlsx"
    path.write_bytes(data)
    text, code = cli.main([str(path), "msbarang", "--json"])
    console = upload(as_role("dev"), data).json()
    assert code == 0
    assert json.loads(text) == {
        k: v for k, v in console.items() if k not in ("import_id", "confirm_required")
    }
    assert "DRY RUN" in cli.main([str(path), "items"])[0]
    with pytest.raises(SystemExit, match="--confirm items"):
        monkeypatch.setattr(import_service.config, "PRODUCTION_RULES", True)
        cli.main([str(path), "items", "--seed", "--apply"])


# --- T18.7 -----------------------------------------------------------------------------------

TIKTOK_LISTING = "1729582718312380001"


def _parts(s):
    return sorted(
        s.execute(
            select(ListingBOMPart.source, ListingBOMPart.listing_id, ListingBOMPart.component_sku)
        ).all()
    )


def test_tiktok_listings_import_beside_shopees_and_update_on_their_own(db):
    with db() as s:
        for sku in ("C1", "C2", "C3"):
            add_item(s, sku)
        s.commit()
    first = workbook(
        Header=[["IDParent", "Varian", "MarketPlace"], ["100", None, "Shopee"],
                [TIKTOK_LISTING, None, "Tokopedia"], ["100", None, "TikTok"]],
        Detail=[["IDVarian", "IDBB", "MarketPlace"], ["100", "C1", "Shopee"],
                [TIKTOK_LISTING, "C2", None], ["100", "C3", "TikTok"]],
    )  # fmt: skip
    report = run(first, "bom_marketplace", "seed", apply=True, actor="maint")
    assert report["applied"], report["errors"]
    assert report["tables"]["warehouse.listing_boms"]["inserted"] == 3
    with db() as s:
        assert _parts(s) == [
            ("shopee", "100", "C1"),
            ("tiktok", "100", "C3"),
            ("tiktok", TIKTOK_LISTING, "C2"),
        ]
    # An update of TikTok's listing 100 leaves Shopee's listing 100 alone.
    update = workbook(
        Header=[["IDParent", "Varian", "MarketPlace"], ["100", None, "TikTok"]],
        Detail=[["IDVarian", "IDBB"], ["100", "C2"]],
    )
    report = run(update, "bom_marketplace", "update", apply=True, actor="maint")
    assert report["applied"], report["errors"]
    assert report["tables"]["warehouse.listing_boms"]["updated"] == 1
    with db() as s:
        assert _parts(s) == [
            ("shopee", "100", "C1"),
            ("tiktok", "100", "C2"),
            ("tiktok", TIKTOK_LISTING, "C2"),
        ]


def test_an_item_differing_only_in_case_from_a_stored_one_blocks(db):
    with db() as s:
        add_item(s, "JAR-500")
        s.commit()
    data = workbook(Items=[ITEMS, ["jar-500", "Jar", 1]])
    assert codes(run(data, "items", "update", apply=False, actor="m")) == [
        ("sku_case_clash", "items", ["jar-500 / JAR-500"])
    ]
    # A seed replaces the stored items, so there is nothing to clash with.
    assert run(data, "items", "seed", apply=False, actor="m")["errors"] == []


def test_a_damaged_id_leaves_the_database_untouched(db):
    with db() as s:
        add_item(s, "C1")
        s.commit()
    data = workbook(
        Header=[["IDParent", "Varian"], [float(TIKTOK_LISTING), None]],
        Detail=[["IDVarian", "IDBB"], [float(TIKTOK_LISTING), "C1"]],
    )
    report = run(data, "bom_marketplace", "update", apply=True, actor="m")
    assert not report["applied"]
    assert {e["code"] for e in report["errors"]} == {"id_stored_as_number"}
    with db() as s:
        assert s.execute(select(func.count()).select_from(ListingBOM)).scalar_one() == 0
