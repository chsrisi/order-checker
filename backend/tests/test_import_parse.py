"""T11.6: reading warehouse workbooks (no database): sheets, synonyms, the marketplace rule."""

import io
from datetime import datetime

import pytest
from openpyxl import Workbook

from scripts import import_warehouse as cli
from src.exceptions import DomainException
from src.models import WarehouseItem
from src.services import import_service as imp
from src.services.import_service import Report, find_sheets, parse, read_workbook


def workbook(**sheets) -> bytes:
    """``name=[header row, row, ...]`` → .xlsx bytes."""
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        ws = book.create_sheet(name.replace("__", " "))
        for row in rows:
            ws.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def parsed(data: bytes, target: str = "items", mode: str = "update"):
    report = Report(target=target, mode=mode)
    return parse(read_workbook(data), target, mode, report), report


def test_every_item_column_is_a_model_column():
    assert set(imp.ITEM_COLUMNS) <= set(WarehouseItem.__table__.columns.keys())


def test_sheets_are_found_by_name_without_case_or_spaces():
    names = ["MS Barang", "bom-header", "Bom_Detail", "Header", "details", "MsBarangShopee"]
    assert find_sheets(names, "all") == {
        "items": "MS Barang",
        "bom_headers": "bom-header",
        "bom_details": "Bom_Detail",
        "mp_headers": "Header",
        "mp_details": "details",
    }
    assert find_sheets(["Sheet1"], "items") == {"items": "Sheet1"}  # the only sheet
    assert find_sheets(["Sheet1"], "all") == {}
    assert find_sheets(["a", "b"], "items", {"items": "B"}) == {"items": "b"}


def test_a_missing_sheet_is_an_error():
    _, report = parsed(workbook(Foo=[["x"]], Bar=[["y"]]), "items")
    assert [(e["code"], e["part"]) for e in report.errors] == [("sheet_missing", "items")]
    _, report = parsed(workbook(Header=[["IDParent"]]), "bom_marketplace")
    assert ("sheet_missing", "mp_details") in [(e["code"], e["part"]) for e in report.errors]
    _, report = parsed(workbook(BomHeader=[["IDParent"]]), "all", "seed")
    assert [e["code"] for e in report.errors] == ["both_sheets_needed"]


def test_item_synonyms_types_and_skips():
    data = workbook(
        MsBarang=[
            [
                "IDBrng",
                "nmbrng",
                "HargaJual",
                "Parent",
                "SalesmanBaseUoMOrder",
                "TglUpdate(yymmdd)",
                "Discontinued?",
            ],  # fmt: skip
            ["A1", "Jar", "1500", "y", 12, "260102", None],
            [101, "Numbered", 2.5, 0, None, None, None],
            ["A2", "Old", 1, 0, None, None, "TRUE"],
            [None, "No key", 1, 0, None, None, None],
            ["A1", "Jar again", 1600, 0, None, None, None],
        ]
    )
    result, report = parsed(data, "items")
    by_sku = {r["sku"]: r for r in result.items}
    assert set(by_sku) == {"A1", "101"}
    assert by_sku["A1"]["item_name"] == "Jar again"  # last row of a repeated SKU wins
    assert by_sku["101"]["sell_price"] == 2.5 and by_sku["101"]["is_parent"] is False
    first = parsed(workbook(Items=[["IDBrng", "SalesmanBaseUoMOrder", "TglUpdate(yymmdd)"],
                                   ["A1", 12, "260102"]]))  # fmt: skip
    assert first[0].items[0]["salesman_base_uom_order"] == "12"  # text column stays text
    assert first[0].items[0]["update_date"] == datetime(2026, 1, 2)
    assert {(w["code"], w["count"]) for w in report.warnings} == {
        ("skipped_no_key", 1),
        ("skipped_discontinued", 1),
        ("duplicate_rows", 1),
    }
    assert report.tables["warehouse.items"].read == 5
    assert report.tables["warehouse.items"].skipped == 2


@pytest.mark.parametrize(
    "varian, expected",
    [("Red", 900), (None, 100)],
)
def test_marketplace_key_follows_varian(varian, expected):
    data = workbook(
        Header=[
            ["IDParent", "IDVarian", "Varian", "DescParent", "QtyStdr"],
            [100, 900, varian, "Cookie jar", 2],
        ],  # fmt: skip
        Detail=[
            ["ID", "IDVarian", "IDBB", "QtyBBStdr"],
            [2, expected, "C1", 3],
            [1, 100, "C2", None],
        ],
    )
    result, report = parsed(data, "bom_marketplace")
    assert [h["listing_id"] for h in result.mp_headers] == [str(expected)]
    details = result.mp_details
    assert [d["component_sku"] for d in details] == ["C2", "C1"]  # by the sheet's ID
    assert details[1]["quantity_standard"] == 3 and details[0]["quantity_standard"] == 1
    # a header without a variant also answers to its parent id; with one, only the variant
    assert details[0]["listing_id"] == str(expected if varian is None else 100)


@pytest.mark.parametrize("single", [False, True])
def test_stock_rows_add_up_per_bin_or_per_sku(single, monkeypatch):
    monkeypatch.setenv("STOCK_LOCATION_MODE", "single" if single else "multi")
    data = workbook(Stocks=[["IDBrng", "Stok", "LocDef"], ["A1", 3, "R1"], ["A1", 2, "R2"],
                            ["A1", 1, "R1"]])  # fmt: skip
    result, _ = parsed(data, "stocks")
    rows = sorted((r["sku"], r["location"], r["stock"]) for r in result.stocks)
    assert rows == ([("A1", "R1", 6)] if single else [("A1", "R1", 4), ("A1", "R2", 2)])


def test_not_a_workbook():
    with pytest.raises(DomainException) as exc:
        read_workbook(b"PK\x03\x04 not really")
    assert (exc.value.status_code, exc.value.code) == (400, "import_bad_file")


def test_conversions():
    assert imp.to_str(12.0) == "12" and imp.to_str("  ") is None
    assert imp.to_int("3.0") == 3 and imp.to_int("x") is None
    assert imp.to_bool("Y") and not imp.to_bool("n") and not imp.to_bool(None)
    assert imp.to_date("2026-03-04") == datetime(2026, 3, 4)
    assert imp.to_date(float("nan")) is None


def test_cli_targets_take_the_legacy_aliases():
    assert cli._target("MP") == "bom_marketplace"
    assert cli._target("msbarang") == "items"
    assert cli._target("bh") == "bom"
    with pytest.raises(Exception, match="unknown target"):
        cli._target("everything")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (100, "100"),
        (100.0, "100"),
        (" 100 ", "100"),
        ("100.0", "100"),
        ("1.5E+11", "150000000000"),
        ("1729582718312380457", "1729582718312380457"),
        (0, "0"),
        (None, None),
        ("", None),
        ("abc", None),
        ("1.7E+18", None),  # the digits are already lost
    ],
)
def test_marketplace_ids_are_read_as_text(value, expected):
    assert imp.to_id(value) == expected


# --- T18.7: data rules (CATALOG_DATA_DISCUSSION §3, revision 2) ------------------------------

LONG = "1729582718312380001"  # a TikTok sku_id: 19 digits


def codes(report):
    return {(e["code"], e["part"]): e["values"] for e in report.errors}


def mp_book(header_rows, detail_rows, header_cols=None, detail_cols=None):
    return workbook(
        Header=[header_cols or ["IDParent", "IDVarian", "Varian", "MarketPlace", "QtyStdr"]]
        + header_rows,
        Detail=[detail_cols or ["ID", "IDVarian", "IDBB", "QtyBBStdr"]] + detail_rows,
    )


def test_a_long_id_typed_as_text_is_kept_exactly():
    data = mp_book([[LONG, None, None, "TikTok", 1]], [[1, LONG, "C1", 1]])
    result, report = parsed(data, "bom_marketplace")
    assert report.errors == []
    assert [(h["source"], h["listing_id"]) for h in result.mp_headers] == [("tiktok", LONG)]
    assert [(d["source"], d["listing_id"]) for d in result.mp_details] == [("tiktok", LONG)]


@pytest.mark.parametrize("damaged", [int(LONG), float(LONG), "1.72958E+18", "1,73E+18"])
def test_a_long_id_excel_stored_as_a_number_blocks_and_names_the_row(damaged):
    data = mp_book([["100", None, None, None, 1], [damaged, None, None, "TikTok", 1]],
                   [[1, damaged, "C1", 1]])  # fmt: skip
    result, report = parsed(data, "bom_marketplace")
    found = codes(report)
    assert found[("id_stored_as_number", "mp_headers")][0].startswith("row 3: ")
    assert found[("id_stored_as_number", "mp_details")][0].startswith("row 2: ")
    assert [h["listing_id"] for h in result.mp_headers] == ["100"]  # the damaged row isn't kept


def test_shopee_numeric_ids_import_as_before():
    data = mp_book([[123456789012, 98765432101, "Red", None, 2]], [[1, 98765432101, "C1", 3]])
    result, report = parsed(data, "bom_marketplace")
    assert report.errors == []
    assert [(h["source"], h["listing_id"]) for h in result.mp_headers] == [
        ("shopee", "98765432101")
    ]


@pytest.mark.parametrize(
    ("value", "source"),
    [(None, "shopee"), ("Shopee", "shopee"), ("SHOPEE", "shopee"), ("TikTok", "tiktok"),
     ("Tokopedia", "tiktok"), ("TikTok Shop", "tiktok"), ("tiktok_shop", "tiktok")],
)  # fmt: skip
def test_the_marketplace_column_gives_the_source(value, source):
    data = mp_book([[LONG, None, None, value, 1]], [[1, LONG, "C1", 1]])
    result, report = parsed(data, "bom_marketplace")
    assert report.errors == []
    assert result.mp_headers[0]["source"] == result.mp_details[0]["source"] == source


def test_an_unknown_marketplace_blocks():
    data = mp_book([["100", None, None, "Lazada", 1]], [[1, "100", "C1", 1]])
    _, report = parsed(data, "bom_marketplace")
    assert codes(report)[("unknown_marketplace", "mp_headers")] == ["row 2: Lazada"]


def test_a_detail_may_name_its_marketplace_itself():
    data = mp_book(
        [["100", None, None, "Shopee", 1], ["100", None, None, "TikTok", 1]],
        [[1, "100", "C1", 1, "TikTok"]],
        detail_cols=["ID", "IDVarian", "IDBB", "QtyBBStdr", "MarketPlace"],
    )
    result, report = parsed(data, "bom_marketplace")
    assert report.errors == []
    # The same id on two marketplaces is two listings, not a repeated row.
    assert sorted((h["source"], h["listing_id"]) for h in result.mp_headers) == [
        ("shopee", "100"),
        ("tiktok", "100"),
    ]
    assert [d["source"] for d in result.mp_details] == ["tiktok"]


def test_a_listing_naming_an_item_twice_blocks():
    data = mp_book([["100", None, None, None, 1]], [[1, "100", "C1", 1], [2, "100", "C1", 2]])
    _, report = parsed(data, "bom_marketplace")
    assert codes(report)[("item_twice", "mp_details")] == ["100: C1"]


@pytest.mark.parametrize("qty", [0, -1, 2.5, "two"])
def test_a_quantity_that_isnt_whole_and_above_zero_blocks(qty):
    data = mp_book([["100", None, None, None, qty]], [[1, "100", "C1", qty]])
    _, report = parsed(data, "bom_marketplace")
    assert codes(report)[("bad_quantity", "mp_headers")] == [f"row 2: {qty}"]
    assert codes(report)[("bad_quantity", "mp_details")] == [f"row 2: {qty}"]
    book = workbook(BomHeader=[["IDBrng", "QtyStdr"], ["P1", qty]],
                    BomDetail=[["IDParent", "IDBB", "QtyBBStdr"], ["P1", "C1", qty]])  # fmt: skip
    _, report = parsed(book, "bom", "seed")
    assert {("bad_quantity", "bom_headers"), ("bad_quantity", "bom_details")} <= set(codes(report))


def test_whole_quantities_and_empty_ones_pass():
    data = mp_book(
        [["100", None, None, None, 2.0]], [[1, "100", "C1", None], [2, "100", "C2", "3"]]
    )
    result, report = parsed(data, "bom_marketplace")
    assert report.errors == []
    assert result.mp_headers[0]["quantity_standard"] == 2
    assert [d["quantity_standard"] for d in result.mp_details] == [1, 3]


def test_an_item_sku_with_spaces_around_it_blocks():
    data = workbook(Items=[["IDBrng", "NmBrng"], [" A1", "Jar"], ["A2 ", "Lid"], ["A3", "Box"]])
    _, report = parsed(data, "items")
    assert codes(report) == {("sku_spaces", "items"): ["row 2: ' A1'", "row 3: 'A2 '"]}


def test_skus_that_differ_only_in_case_block():
    data = workbook(Items=[["IDBrng", "NmBrng"], ["a1", "Jar"], ["A1", "Jar too"]])
    _, report = parsed(data, "items")
    assert codes(report) == {("sku_case_clash", "items"): ["A1 / a1"]}


def test_an_item_without_a_name_blocks():
    data = workbook(Items=[["IDBrng", "NmBrng"], ["A1", None], ["A2", "Lid"]])
    _, report = parsed(data, "items")
    assert codes(report) == {("item_without_name", "items"): ["row 2: A1"]}
