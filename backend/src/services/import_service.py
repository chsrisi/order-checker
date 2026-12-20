"""Warehouse data from Excel (T11.6, DEV_SCOPE_SPEC §4, DEV_SCOPE_DELTA DQ7-DQ9, P-53).

The legacy ``docs/archive/legacy/db_helper.py`` ported to today's models; one function, [run],
for the console (``/admin/imports``) and ``scripts.import_warehouse``.

- **Targets** ``items``, ``stocks``, ``bom`` (standard BOM headers, details optional in update
  mode), ``bom_marketplace`` (headers and details), ``all`` (every sheet the
  workbook has). Sheets are found by name (or the only sheet, for a one-part target); columns
  by the legacy synonyms.
- **Modes.** ``update`` upserts (BOM details are replaced per parent present in the sheet);
  ``seed`` replaces the tables the workbook has sheets for, and nothing else. Shopee items have
  no key, so both modes replace them (as the legacy did).
- **Preflight.** Unknown SKUs, details without a header, negative stock, items a seed would
  delete while other tables still use them: each is an error and blocks the apply (no
  ``--force``, DQ7).
- **Data rules** (T18.7, CATALOG_DATA_DISCUSSION §3 and revision 2), errors naming the sheet
  row: a listing id Excel holds as a number of 16 or more digits, or as ``1.2E+18`` text (its
  digits are gone); a ``MarketPlace`` that is neither Shopee (or empty) nor TikTok/Tokopedia;
  an item SKU with spaces around it, or two SKUs that differ only in case; an item without a
  name; a BOM quantity that isn't a whole number above 0; a listing that names an item twice.
- **Dry run** is the apply in a transaction that is rolled back, so its counts are exact; an
  apply is one transaction.
- **Stock** goes through ``queries.stocks.apply_stock_update`` (logged ``adjust_set``,
  ``ref_type="import"``), so ``STOCK_LOCATION_MODE`` holds. A seed sets every bin the sheet
  doesn't name to 0. Items no longer get 0-stock rows (a bin at 0 doesn't exist today).
"""

import asyncio
import hashlib
import io
import json
import logging
import math
import re
from collections import Counter
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Optional
from zipfile import BadZipFile

import pandas as pd
from openpyxl import load_workbook
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Integer,
    case,
    delete,
    func,
    String,
    insert,
    literal,
    select,
    tuple_,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .. import config
from ..config import get_config_value
from ..exceptions import DomainException
from ..models import (
    SOURCE_SHOPEE,
    SOURCE_TIKTOK,
    BOMDetail,
    ListingBOMPart,
    BOMHeader,
    ListingBOM,
    Stock,
    WarehouseItem,
)
from . import queries
from .queries.engine import get_db
from .item_edit_service import EDITABLE_FIELDS
from .queries.stocks import apply_stock_update, location_policy
from .redis_service import redis_mgr

logger = logging.getLogger("backend.services.imports")

TARGETS = ("items", "stocks", "bom", "bom_marketplace", "all")
MODES = ("update", "seed")
PARTS = (
    "items",
    "stocks",
    "bom_headers",
    "bom_details",
    "mp_headers",
    "mp_details",
)
TARGET_PARTS = {
    "items": ("items",),
    "stocks": ("stocks",),
    "bom": ("bom_headers", "bom_details"),
    "bom_marketplace": ("mp_headers", "mp_details"),
    "all": PARTS,
}
TABLE_OF = {
    "items": "warehouse.items",
    "stocks": "warehouse.stocks",
    "bom_headers": "warehouse.bom_headers",
    "bom_details": "warehouse.bom_details",
    "mp_headers": "warehouse.listing_boms",
    "mp_details": "warehouse.listing_bom_parts",
}

# The CLI's names for a target (the legacy helper's aliases, collapsed onto today's targets).
ALIASES = {
    **{a: "items" for a in ("items", "item", "msbarang", "barang", "warehouse_items", "i")},
    **{a: "stocks" for a in ("stocks", "stock", "stk", "s")},
    **{
        a: "bom"
        for a in ("bom", "boms", "standard_bom", "std_bom", "b", "bom_headers", "bom_header")
        + ("bh", "bom_details", "bom_detail", "bd")
    },
    **{
        a: "bom_marketplace"
        for a in ("bom_marketplace", "marketplace_bom", "mp_bom", "mpbom", "mp", "marketplace")
        + ("bhm", "bdm", "mph", "mpd")
    },
    **{a: "all" for a in ("all", "full", "a")},
}

# Sheet names per part, compared without case, spaces, "_" or "-".
SHEET_NAMES = {
    "items": ("msbarang", "items", "item", "barang", "warehouseitems"),
    "stocks": ("stocks", "stock", "locdef"),
    "bom_headers": ("bomheader", "bomheaders", "standardbomheader", "bomhdr"),
    "bom_details": ("bomdetail", "bomdetails", "standardbomdetail", "bomdtl"),
    "mp_headers": (
        "header",
        "headers",
        "bomheadermarketplace",
        "bomheadersmarketplace",
        "bhm",
        "msheader",
        "mph",
    ),  # fmt: skip
    "mp_details": (
        "detail",
        "details",
        "bomdetailmarketplace",
        "bomdetailsmarketplace",
        "bdm",
        "msdetail",
        "mpd",
    ),  # fmt: skip
}

# Column synonyms (legacy), first match with a value wins.
ITEM_COLUMNS = {
    "sku": ["IDBrng", "sku", "SKU", "IDItem", "ItemCode", "item_code"],
    "item_name": ["NmBrng", "item_name", "ItemName", "NamaBarang", "Nama_Barang", "Deskripsi"],
    "uom": ["UoM", "uom", "Satuan"],
    "supplier_barcode": ["BarcodeSup", "supplier_barcode", "BarcodeSupplier", "Barcode"],
    "manufacturer": ["Produsen", "manufacturer", "Supplier"],
    "item_name_manufacturer": ["NmBrngVerProdusen", "item_name_manufacturer", "NamaProdusen"],
    "dimension_notes": ["NoteDimensiBarang", "dimension_notes"],
    "sell_price": ["HargaJual", "sell_price", "Harga_Jual"],
    "manufacturer_price": ["HargaProdusen", "manufacturer_price"],
    "price_before_discount_tax": ["HargaBlmDiscDanPPn", "price_before_discount_tax"],
    "jar_length": ["PToples", "jar_length"],
    "jar_width": ["LToples", "jar_width"],
    "jar_height": ["TToples", "jar_height"],
    "box_length": ["PDus", "box_length"],
    "box_width": ["LDus", "box_width"],
    "box_height": ["TDus", "box_height"],
    "qty_per_box": ["QtyPerDus", "qty_per_box"],
    "qty_per_pack": ["QtyPerPack", "qty_per_pack"],
    "boxes_per_bundle": ["DusPerIkat", "boxes_per_bundle"],
    "whole_uom": ["WholeUoM", "whole_uom"],
    "whole_deno": ["WholeDeno", "whole_deno"],
    "jar_group": ["GroupToples", "jar_group"],
    "moq": ["MOQ", "moq"],
    "price_list_name": ["NmBrngDiPriceList", "price_list_name"],
    "item_group": ["GrupBarang", "item_group"],
    "sell_price_bh": ["HargaJualBH", "sell_price_bh"],
    "weight_per_pcs": ["BeratPerPcs", "weight_per_pcs"],
    "hide_in_price_list": ["FilterTdkTampildiPriceList", "hide_in_price_list"],
    "sku_factory": ["SKUPabrik", "sku_factory"],
    "is_parent": ["Parent", "is_parent"],
    "is_child": ["Child", "is_child"],
    "sell_price_tokped": ["HargaJualTOKPED", "sell_price_tokped"],
    "jar_type": ["BentukToples", "jar_type"],
    "jar_capacity_gr": ["KapasitasToples(gr)", "jar_capacity_gr"],
    "top_length": ["PAtas", "top_length"],
    "top_width": ["LAtas", "top_width"],
    "bottom_length": ["PBawah", "bottom_length"],
    "bottom_width": ["LBawah", "bottom_width"],
    "height": ["T", "height"],
    "sales_commission_percent": ["%KomisiSales", "sales_commission_percent"],
    "salesman_base_kelp_order": ["SalesmanBaseKelpOrder", "salesman_base_kelp_order"],
    "salesman_base_uom_order": ["SalesmanBaseUoMOrder", "salesman_base_uom_order"],
    "salesman_base_price_list_intv": ["SalesmanBasePriceListINTV", "salesman_base_price_list_intv"],
    "salesman_whole_uom_order": ["SalesmanWholeUoMOrder", "salesman_whole_uom_order"],
    "salesman_group_barang": ["SalesmanGroupBarang", "salesman_group_barang"],
    "exclude_stock_control": ["ExcludeKontrolStock", "exclude_stock_control"],
    "note": ["Note", "note"],
    "update_date": ["TglUpdate(yymmdd)", "update_date", "TglUpdate"],
    "created_date": ["CreatedDate", "created_date", "TglCreate"],
    "volume_m3": ["VolumeM3", "volume_m3"],
    "picture": ["Picture", "picture"],
    "lid_type": ["Tutup?", "lid_type", "Tutup"],
    "category": ["KatBarang", "category"],
    "desc_label": ["DescLabel", "desc_label"],
    "item_value_intv": ["NilaiItemINTV", "item_value_intv"],
    "item_value_target": ["NilaiItemTarget", "item_value_target"],
    "photo": ["Foto", "photo"],
    "weight_kg": ["BeratKG", "weight_kg"],
}
DISCONTINUED = ["Discontinued?", "Discontinued", "is_discontinued", "Disc"]
STOCK_COLUMNS = {
    "sku": ["IDBrng", "sku", "SKU", "IDItem"],
    "stock": ["Stock", "stock", "Qty", "Jumlah", "Stok"],
    "location": ["LocDef", "location", "Lokasi", "Location"],
}
BOM_HEADER_COLUMNS = {
    "sku": ["IDParent", "sku", "SKU", "IDBrng"],
    "quantity_standard": ["QtyStdr", "quantity_standard", "Qty", "Jumlah"],
    "factor_f5": ["F5", "factor_f5", "FactorF5"],
}
BOM_DETAIL_COLUMNS = {
    "id": ["ID", "id", "Id"],
    "parent_sku": ["IDParent", "parent_sku", "ParentSKU", "sku", "IDBrng"],
    "component_sku": ["IDBB", "component_sku", "IDBrng", "sku", "SKU", "ComponentSKU"],
    "quantity_standard": ["QtyBBStdr", "quantity_standard", "QtyStdr", "Qty", "Jumlah"],
    "is_not_primary_child": ["NOTPrimaryChild", "is_not_primary_child", "NotPrimaryChild"],
}
MP_HEADER_COLUMNS = {
    "listing_id": [
        "IDVarian",
        "IDParent",
        "listing_id",
        "shopee_id",
        "IDshopee",
        "model_id",
        "KodeVariasi",
    ],
    "id_parent": ["IDParent", "item_id", "IDshopee", "IDItem"],
    "id_varian": ["IDVarian", "model_id", "KodeVariasi"],
    "item_name": ["DescParent", "item_name", "Deskripsi", "NmBrng", "DESCshopee", "ItemName"],
    "model_name": ["Varian", "model_name", "NmVariasi", "Variasi", "ModelName"],
    "quantity_standard": ["QtyStdr", "quantity_standard", "Qty", "Jumlah"],
    "created_date": ["CreatedDate", "created_date", "TglCreate", "CreatedAt"],
    "marketplace": ["MarketPlace", "marketplace", "source"],
}
MP_DETAIL_COLUMNS = {
    "id": ["ID", "id", "Id"],
    "listing_id": [
        "IDVarian",
        "IDParent",
        "listing_id",
        "shopee_id",
        "model_id",
        "KodeVariasi",
        "IDshopee",
    ],
    "component_sku": ["IDBB", "component_sku", "IDBrng", "sku", "SKU", "ComponentSKU"],
    "quantity_standard": ["QtyBBStdr", "quantity_standard", "QtyStdr", "Qty", "Jumlah"],
    "is_not_primary_child": ["NOTPrimaryChild", "is_not_primary_child", "NotPrimaryChild"],
    "created_date": ["CreatedDate", "created_date", "TglCreate", "CreatedAt"],
    "marketplace": ["MarketPlace", "marketplace", "source"],
}
# Shopee item SKUs the legacy sheets use for "no item"; cleared without a warning.
NO_SKU = {"(discontinued)", "nan"}
EXAMPLES = 20  # values listed per issue
# The sheet row number each row came from, under a key no header can have.
ROW = "\x00row"
# A float holds about 15 significant digits exactly; Excel stores every number as one.
MAX_NUMERIC_ID = 10**15
_SCIENTIFIC = re.compile(r"[+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+")
# ``MarketPlace`` column values (spaces, case and punctuation ignored) → the source.
SOURCES = {"": SOURCE_SHOPEE, "shopee": SOURCE_SHOPEE, "tiktok": SOURCE_TIKTOK,
           "tiktokshop": SOURCE_TIKTOK, "tokopedia": SOURCE_TIKTOK}  # fmt: skip


# ------------------------------------------------------------------------ conversions
def _clean(value: Any) -> Any:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError, ValueError:
        pass
    return value


def to_str(value: Any) -> Optional[str]:
    value = _clean(value)
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip() or None


def to_int(value: Any) -> Optional[int]:
    value = _clean(value)
    if value is None:
        return None
    try:
        return int(float(value))
    except TypeError, ValueError:
        return None


def to_id(value: Any) -> Optional[str]:
    """An id a marketplace issued, as text (P-285). Digits are kept exactly: a float holds only
    about 16 of them, and TikTok's ids have 19. Anything that isn't a whole number is no id."""
    text = to_str(value)
    if text is None:
        return None
    text = text.removesuffix(".0")
    if text.isascii() and text.isdigit():
        return text
    number = to_int(text)  # "1.23E+11"
    return str(number) if number is not None and abs(number) < 2**53 else None


def id_damaged(value: Any) -> bool:
    """A listing id Excel has turned into a number too long to keep exactly, or into
    scientific notation: the real digits are gone (CATALOG_DATA_DISCUSSION revision 2)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return abs(value) >= MAX_NUMERIC_ID
    return isinstance(value, str) and _SCIENTIFIC.fullmatch(value.strip()) is not None


def to_source(value: Any) -> Optional[str]:
    """The ``MarketPlace`` column: Shopee (or empty), TikTok or Tokopedia; ``None`` otherwise."""
    text = "".join(ch for ch in (to_str(value) or "").lower() if ch.isalnum())
    return SOURCES.get(text)


def to_quantity(value: Any) -> tuple[Optional[int], bool]:
    """A BOM quantity: ``(None, False)`` when empty, else the number and whether it is bad
    (not a whole number above 0)."""
    value = _clean(value)
    if value is None:
        return None, False
    try:
        number = float(value)
    except TypeError, ValueError:
        return None, True
    if not math.isfinite(number) or not number.is_integer() or number <= 0:
        return None, True
    return int(number), False


def at(row: dict[str, Any], value: Any = None) -> str:
    """How an error names a row: its sheet row number, and the value if there is one."""
    where = f"row {row.get(ROW, '?')}"
    return where if value is None else f"{where}: {value}"


def to_float(value: Any) -> Optional[float]:
    value = _clean(value)
    if value is None:
        return None
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def to_bool(value: Any) -> bool:
    value = _clean(value)
    if value is None:
        return False
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "1", "y", "yes", "t"):
            return True
        if text in ("false", "0", "n", "no", "f"):
            return False
    try:
        return bool(float(value))
    except TypeError, ValueError:
        return bool(value)


def to_date(value: Any) -> Optional[datetime]:
    value = _clean(value)
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    if len(digits) == 6:  # yymmdd
        try:
            return datetime(int(digits[:2]) + 2000, int(digits[2:4]), int(digits[4:6]))
        except ValueError:
            pass
    parsed = pd.to_datetime(str(value).strip(), errors="coerce")
    return None if pd.isnull(parsed) else parsed.to_pydatetime()


def _converter(column) -> Callable[[Any], Any]:
    """By the model column's type (the legacy sent a few text columns through ``int``)."""
    kind = column.type
    if isinstance(kind, Boolean):
        return to_bool
    if isinstance(kind, DateTime):
        return to_date
    if isinstance(kind, Float):
        return to_float
    if isinstance(kind, Integer):
        return to_int
    return to_str


ITEM_CONVERTERS = {name: _converter(WarehouseItem.__table__.columns[name]) for name in ITEM_COLUMNS}


# ------------------------------------------------------------------------------ sheets
class Sheet:
    """A sheet's rows as dicts by header, with the legacy's case-insensitive column lookup."""

    def __init__(self, name: str, rows: list[dict[str, Any]], headers: list[str]):
        self.name = name
        self.rows = rows
        self._lower = {}
        for header in headers:
            self._lower.setdefault(header.lower(), header)

    def get(self, row: dict[str, Any], candidates: list[str]) -> Any:
        for name in candidates:
            key = name if name in row else self._lower.get(name.lower())
            if key is not None and _clean(row.get(key)) is not None:
                return row[key]
        return None


def _key(name: str) -> str:
    return name.lower().replace("_", "").replace("-", "").replace(" ", "")


def read_workbook(source: bytes | Path) -> dict[str, Sheet]:
    """Every sheet of an ``.xlsx``; header = first row, blank rows dropped."""
    try:
        book = load_workbook(
            io.BytesIO(source) if isinstance(source, bytes) else source,
            read_only=True,
            data_only=True,
        )
    except (BadZipFile, KeyError, OSError, ValueError) as exc:
        raise DomainException(
            status_code=400, detail="Not a readable .xlsx file", code="import_bad_file"
        ) from exc
    try:
        sheets = {}
        for ws in book.worksheets:
            headers: Optional[list[str]] = None
            rows = []
            for number, values in enumerate(ws.iter_rows(values_only=True), start=1):
                if headers is None:
                    headers = [str(v).strip() if v is not None else "" for v in values]
                    continue
                if not any(_clean(v) is not None for v in values):
                    continue
                rows.append({**dict(zip(headers, values)), ROW: number})
            sheets[ws.title] = Sheet(ws.title, rows, headers or [])
        return sheets
    finally:
        book.close()


def find_sheets(
    names: Iterable[str], target: str, overrides: Optional[dict[str, str]] = None
) -> dict[str, str]:
    """Part → sheet name. A one-sheet workbook serves a one-part target whatever its name."""
    names = list(names)
    found: dict[str, str] = {}
    for part in TARGET_PARTS[target]:
        wanted = (overrides or {}).get(part)
        candidates = (wanted,) if wanted else SHEET_NAMES[part]
        for candidate in candidates:
            match = next((n for n in names if _key(n) == _key(candidate)), None)
            if match:
                found[part] = match
                break
    if not found and len(TARGET_PARTS[target]) == 1 and len(names) == 1:
        found[TARGET_PARTS[target][0]] = names[0]
    return found


# ------------------------------------------------------------------------------ report
@dataclass
class Count:
    read: int = 0
    skipped: int = 0
    inserted: int = 0
    updated: int = 0
    deleted: int = 0


@dataclass
class Report:
    target: str
    mode: str
    applied: bool = False
    sheets: dict[str, str] = field(default_factory=dict)
    tables: dict[str, Count] = field(default_factory=dict)
    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)

    def count(self, part: str) -> Count:
        return self.tables.setdefault(TABLE_OF[part], Count())

    def issue(self, kind: str, code: str, part: Optional[str], values: Iterable[Any] = ()):
        values = sorted({str(v) for v in values})
        entry = {"code": code, "part": part, "count": len(values), "values": values[:EXAMPLES]}
        (self.errors if kind == "error" else self.warnings).append(entry)

    def skipped(self, part: str, reason: str, n: int) -> None:
        if n:
            self.count(part).skipped += n
            self.warnings.append(
                {"code": f"skipped_{reason}", "part": part, "count": n, "values": []}
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "mode": self.mode,
            "applied": self.applied,
            "sheets": self.sheets,
            "tables": {k: vars(v) for k, v in self.tables.items()},
            "errors": self.errors,
            "warnings": self.warnings,
        }


# ------------------------------------------------------------------------------ parsing
@dataclass
class Parsed:
    items: Optional[list[dict]] = None
    stocks: Optional[list[dict]] = None  # aggregated per bin
    bom_headers: Optional[list[dict]] = None
    bom_details: Optional[list[dict]] = None
    mp_headers: Optional[list[dict]] = None
    mp_aliases: dict[str, str] = field(default_factory=dict)
    mp_sources: dict[str, str] = field(default_factory=dict)  # listing id → its source
    mp_details: Optional[list[dict]] = None


def _dedupe(part: str, rows: list[dict], key: str | tuple[str, ...], report: Report) -> list[dict]:
    """Last row per key wins (one upsert can't touch a row twice)."""
    by_key: dict[Any, dict] = {}
    seen_twice = set()
    for row in rows:
        value = tuple(row[k] for k in key) if isinstance(key, tuple) else row[key]
        if value in by_key:
            seen_twice.add(row[key[-1]] if isinstance(key, tuple) else value)
        by_key[value] = row
    if seen_twice:
        report.issue("warning", "duplicate_rows", part, seen_twice)
    return list(by_key.values())


def _parse_items(sheet: Sheet, report: Report) -> list[dict]:
    rows, no_key, discontinued = [], 0, 0
    spaces, nameless = [], []
    for row in sheet.rows:
        if to_bool(sheet.get(row, DISCONTINUED)):
            discontinued += 1
            continue
        raw = sheet.get(row, ITEM_COLUMNS["sku"])
        sku = to_str(raw)
        if not sku:
            no_key += 1
            continue
        if isinstance(raw, str) and raw != raw.strip():
            spaces.append(at(row, repr(raw)))
        item = {"sku": sku}
        for name, candidates in ITEM_COLUMNS.items():
            if name != "sku":
                item[name] = ITEM_CONVERTERS[name](sheet.get(row, candidates))
        if not item["item_name"]:
            nameless.append(at(row, sku))
        rows.append(item)
    report.skipped("items", "no_key", no_key)
    report.skipped("items", "discontinued", discontinued)
    if spaces:
        report.issue("error", "sku_spaces", "items", spaces)
    if nameless:
        report.issue("error", "item_without_name", "items", nameless)
    spellings: dict[str, set[str]] = {}
    for item in rows:
        spellings.setdefault(item["sku"].lower(), set()).add(item["sku"])
    clashes = {" / ".join(sorted(v)) for v in spellings.values() if len(v) > 1}
    if clashes:
        report.issue("error", "sku_case_clash", "items", clashes)
    return _dedupe("items", rows, "sku", report)


def _quantity(sheet: Sheet, row: dict, candidates: list[str], bad: list[str]) -> Optional[int]:
    raw = sheet.get(row, candidates)
    number, wrong = to_quantity(raw)
    if wrong:
        bad.append(at(row, raw))
    return number


def _parse_stocks(sheet: Sheet, report: Report, single: bool) -> list[dict]:
    """One row per bin (``multi``) or per SKU (``single``: the first location named), quantities
    of repeated rows added up."""
    bins: dict[Any, dict] = {}
    no_key = 0
    for row in sheet.rows:
        sku = to_str(sheet.get(row, STOCK_COLUMNS["sku"]))
        if not sku:
            no_key += 1
            continue
        qty = to_int(sheet.get(row, STOCK_COLUMNS["stock"])) or 0
        location = to_str(sheet.get(row, STOCK_COLUMNS["location"]))
        key = sku if single else (sku, location)
        entry = bins.setdefault(key, {"sku": sku, "location": location, "stock": 0})
        entry["stock"] += qty
        if entry["location"] is None:
            entry["location"] = location
    report.skipped("stocks", "no_key", no_key)
    return list(bins.values())


def _parse_bom_headers(sheet: Sheet, report: Report) -> list[dict]:
    rows, no_key, discontinued, bad = [], 0, 0, []
    for row in sheet.rows:
        if to_bool(sheet.get(row, DISCONTINUED)):
            discontinued += 1
            continue
        sku = to_str(sheet.get(row, BOM_HEADER_COLUMNS["sku"]))
        if not sku:
            no_key += 1
            continue
        rows.append(
            {
                "sku": sku,
                "quantity_standard": _quantity(
                    sheet, row, BOM_HEADER_COLUMNS["quantity_standard"], bad
                ),
                "factor_f5": to_float(sheet.get(row, BOM_HEADER_COLUMNS["factor_f5"])),
            }
        )
    if bad:
        report.issue("error", "bad_quantity", "bom_headers", bad)
    report.skipped("bom_headers", "no_key", no_key)
    report.skipped("bom_headers", "discontinued", discontinued)
    return _dedupe("bom_headers", rows, "sku", report)


def _ordered(rows: list[dict]) -> list[dict]:
    """By the sheet's ``ID`` where it has one, else sheet order (details are read by id)."""
    return [
        r
        for _, r in sorted(
            enumerate(rows), key=lambda p: (p[1]["order"] is None, p[1]["order"] or 0, p[0])
        )
    ]


def _parse_bom_details(sheet: Sheet, report: Report) -> list[dict]:
    rows, no_key, bad = [], 0, []
    for row in sheet.rows:
        parent = to_str(sheet.get(row, BOM_DETAIL_COLUMNS["parent_sku"]))
        component = to_str(sheet.get(row, BOM_DETAIL_COLUMNS["component_sku"]))
        if not parent or not component:
            no_key += 1
            continue
        rows.append(
            {
                "order": to_int(sheet.get(row, BOM_DETAIL_COLUMNS["id"])),
                "parent_sku": parent,
                "component_sku": component,
                "quantity_standard": _quantity(
                    sheet, row, BOM_DETAIL_COLUMNS["quantity_standard"], bad
                )
                or 1,
                "is_not_primary_child": to_bool(
                    sheet.get(row, BOM_DETAIL_COLUMNS["is_not_primary_child"])
                ),
            }
        )
    if bad:
        report.issue("error", "bad_quantity", "bom_details", bad)
    report.skipped("bom_details", "no_key", no_key)
    return _ordered(rows)


def marketplace_id(sheet: Sheet, row: dict) -> tuple[Optional[str], list[str]]:
    """The legacy rule: a header with a ``Varian`` is keyed by ``IDVarian``, one without by
    ``IDParent`` (each falling back to the other). Returns the key and the ids detail rows may
    use to point at it."""
    has_variant = to_str(sheet.get(row, MP_HEADER_COLUMNS["model_name"])) is not None
    parent = to_id(sheet.get(row, MP_HEADER_COLUMNS["id_parent"]))
    variant = to_id(sheet.get(row, MP_HEADER_COLUMNS["id_varian"]))
    if has_variant:
        key = variant if variant is not None else parent
    else:
        key = parent if parent is not None else variant
    if key is None:
        key = to_id(sheet.get(row, MP_HEADER_COLUMNS["listing_id"]))
    aliases = [variant] if variant is not None else []
    if parent is not None and not has_variant:
        aliases.append(parent)
    return key, aliases


def _damaged(sheet: Sheet, row: dict, columns: list[list[str]], damaged: list[str]) -> bool:
    for candidates in columns:
        raw = sheet.get(row, candidates)
        if id_damaged(raw):
            damaged.append(at(row, raw))
            return True
    return False


def _source(sheet: Sheet, row: dict, candidates: list[str], unknown: list[str]) -> Optional[str]:
    """The row's own ``MarketPlace``; ``None`` if the row has none or it is unknown."""
    raw = sheet.get(row, candidates)
    if raw is None:
        return None
    source = to_source(raw)
    if source is None:
        unknown.append(at(row, raw))
    return source


def _parse_mp_headers(sheet: Sheet, report: Report, parsed: Parsed) -> list[dict]:
    rows, no_key, discontinued = [], 0, 0
    damaged, unknown, bad = [], [], []
    id_columns = [MP_HEADER_COLUMNS[c] for c in ("id_parent", "id_varian", "listing_id")]
    for row in sheet.rows:
        if to_bool(sheet.get(row, DISCONTINUED)):
            discontinued += 1
            continue
        if _damaged(sheet, row, id_columns, damaged):
            continue
        key, aliases = marketplace_id(sheet, row)
        if key is None:
            no_key += 1
            continue
        source = _source(sheet, row, MP_HEADER_COLUMNS["marketplace"], unknown) or SOURCE_SHOPEE
        rows.append(
            {
                "source": source,
                "listing_id": key,
                "item_name": to_str(sheet.get(row, MP_HEADER_COLUMNS["item_name"])),
                "model_name": to_str(sheet.get(row, MP_HEADER_COLUMNS["model_name"])),
                "quantity_standard": _quantity(
                    sheet, row, MP_HEADER_COLUMNS["quantity_standard"], bad
                ),
                "created_date": to_date(sheet.get(row, MP_HEADER_COLUMNS["created_date"])),
            }
        )
        parsed.mp_aliases[key] = key
        parsed.mp_sources[key] = source
        for alias in aliases:
            parsed.mp_aliases[alias] = key
    for code, values in (
        ("id_stored_as_number", damaged),
        ("unknown_marketplace", unknown),
        ("bad_quantity", bad),
    ):
        if values:
            report.issue("error", code, "mp_headers", values)
    report.skipped("mp_headers", "no_key", no_key)
    report.skipped("mp_headers", "discontinued", discontinued)
    return _dedupe("mp_headers", rows, ("source", "listing_id"), report)


def _parse_mp_details(sheet: Sheet, report: Report, parsed: Parsed) -> list[dict]:
    rows, no_key = [], 0
    damaged, unknown, bad = [], [], []
    for row in sheet.rows:
        if _damaged(sheet, row, [MP_DETAIL_COLUMNS["listing_id"]], damaged):
            continue
        raw = to_id(sheet.get(row, MP_DETAIL_COLUMNS["listing_id"]))
        component = to_str(sheet.get(row, MP_DETAIL_COLUMNS["component_sku"]))
        if raw is None or not component:
            no_key += 1
            continue
        listing_id = parsed.mp_aliases.get(raw, raw)
        source = (
            _source(sheet, row, MP_DETAIL_COLUMNS["marketplace"], unknown)
            or parsed.mp_sources.get(listing_id)
            or SOURCE_SHOPEE
        )
        rows.append(
            {
                "order": to_int(sheet.get(row, MP_DETAIL_COLUMNS["id"])),
                "raw_id": raw,
                "source": source,
                "listing_id": listing_id,
                "component_sku": component,
                "quantity_standard": _quantity(
                    sheet, row, MP_DETAIL_COLUMNS["quantity_standard"], bad
                )
                or 1,
                "is_not_primary_child": to_bool(
                    sheet.get(row, MP_DETAIL_COLUMNS["is_not_primary_child"])
                ),
                "created_date": to_date(sheet.get(row, MP_DETAIL_COLUMNS["created_date"])),
            }
        )
    twice = Counter((r["source"], r["listing_id"], r["component_sku"]) for r in rows)
    repeated = {f"{lid}: {sku}" for (_, lid, sku), n in twice.items() if n > 1}
    for code, values in (
        ("id_stored_as_number", damaged),
        ("unknown_marketplace", unknown),
        ("bad_quantity", bad),
        ("item_twice", repeated),
    ):
        if values:
            report.issue("error", code, "mp_details", values)
    report.skipped("mp_details", "no_key", no_key)
    return _ordered(rows)


def parse(
    sheets: dict[str, Sheet],
    target: str,
    mode: str,
    report: Report,
    overrides: Optional[dict[str, str]] = None,
) -> Parsed:
    found = find_sheets(sheets, target, overrides)
    report.sheets = found
    parts = TARGET_PARTS[target]
    if target == "all":
        if not found:
            report.issue("error", "sheet_missing", None, [])
        if ("mp_headers" in found) != ("mp_details" in found):
            report.issue("error", "both_sheets_needed", "bom_marketplace", [])
        if "bom_details" in found and "bom_headers" not in found:
            report.issue("error", "sheet_missing", "bom_headers", [])
        if mode == "seed" and "bom_headers" in found and "bom_details" not in found:
            report.issue("error", "both_sheets_needed", "bom", [])
    else:
        required = [p for p in parts if not (p == "bom_details" and mode == "update")]
        for part in required:
            if part not in found:
                report.issue("error", "sheet_missing", part, [])
    parsed = Parsed()
    single = location_policy().name == "single"
    for part, sheet_name in found.items():
        sheet = sheets[sheet_name]
        report.count(part).read = len(sheet.rows)
        if part == "items":
            parsed.items = _parse_items(sheet, report)
        elif part == "stocks":
            parsed.stocks = _parse_stocks(sheet, report, single)
        elif part == "bom_headers":
            parsed.bom_headers = _parse_bom_headers(sheet, report)
        elif part == "bom_details":
            parsed.bom_details = _parse_bom_details(sheet, report)
    if "mp_headers" in found:
        parsed.mp_headers = _parse_mp_headers(sheets[found["mp_headers"]], report, parsed)
    if "mp_details" in found:
        parsed.mp_details = _parse_mp_details(sheets[found["mp_details"]], report, parsed)
    return parsed


# ---------------------------------------------------------------------------- preflight
def _referenced_skus(db: Session, replaced: set[str]) -> set[str]:
    """SKUs other warehouse tables use, leaving out the tables this run replaces."""
    sources = {
        "stocks": select(Stock.sku),
        "bom_headers": select(BOMHeader.sku),
        "bom_details": select(BOMDetail.component_sku),
        "mp_details": select(ListingBOMPart.component_sku),
    }
    found: set[str] = set()
    for part, query in sources.items():
        if part not in replaced:
            found.update(db.execute(query).scalars())
    return found


def preflight(db: Session, parsed: Parsed, mode: str, report: Report) -> set[str]:
    """Adds the errors; returns the SKUs ``warehouse.items`` will hold after the run."""
    db_skus = set(db.execute(select(WarehouseItem.sku)).scalars())
    sheet_skus = {r["sku"] for r in parsed.items} if parsed.items is not None else set()
    seeding_items = parsed.items is not None and mode == "seed"
    known = sheet_skus if seeding_items else db_skus | sheet_skus

    if parsed.items is not None and not seeding_items:  # stored SKUs stay beside the sheet's
        stored = {sku.lower(): sku for sku in db_skus}
        clashes = {
            f"{sku} / {stored[sku.lower()]}"
            for sku in sheet_skus
            if sku.lower() in stored and stored[sku.lower()] != sku
        }
        if clashes:
            report.issue("error", "sku_case_clash", "items", clashes)

    if seeding_items:
        replaced = {p for p in report.sheets if p != "items"}
        if "bom_headers" in replaced:
            replaced.add("bom_details")  # a BOM seed replaces both
        missing = _referenced_skus(db, replaced) - sheet_skus
        if missing:
            report.issue("error", "still_referenced", "items", missing)

    if parsed.stocks is not None:
        report_unknown(report, "stocks", {r["sku"] for r in parsed.stocks} - known)
        negative = {r["sku"] for r in parsed.stocks if r["stock"] < 0}
        if negative:
            report.issue("error", "negative_stock", "stocks", negative)
    if parsed.bom_headers is not None:
        report_unknown(report, "bom_headers", {r["sku"] for r in parsed.bom_headers} - known)
    if parsed.bom_details is not None:
        report_unknown(
            report, "bom_details", {r["component_sku"] for r in parsed.bom_details} - known
        )
        parents = {r["sku"] for r in parsed.bom_headers or []}
        if mode == "update":
            parents |= set(db.execute(select(BOMHeader.sku)).scalars())
        orphans = {r["parent_sku"] for r in parsed.bom_details} - parents
        if orphans:
            report.issue("error", "unmatched_detail", "bom_details", orphans)
    if parsed.mp_details is not None:
        report_unknown(
            report, "mp_details", {r["component_sku"] for r in parsed.mp_details} - known
        )
        headers = {(r["source"], r["listing_id"]) for r in parsed.mp_headers or []}
        orphans = {
            r["raw_id"] for r in parsed.mp_details if (r["source"], r["listing_id"]) not in headers
        }
        if orphans:
            report.issue("error", "unmatched_detail", "mp_details", orphans)
    return known


def report_unknown(report: Report, part: str, skus: set[str]) -> None:
    if skus:
        report.issue("error", "unknown_sku", part, skus)


# ----------------------------------------------------------------------------- execute
def _count_upsert(db: Session, column, keys: list, count: Count) -> None:
    existing = set()
    for start in range(0, len(keys), 1000):
        existing.update(
            db.execute(select(column).where(column.in_(keys[start : start + 1000]))).scalars()
        )
    count.updated += len(existing)
    count.inserted += len(keys) - len(existing)


def _upsert(
    db: Session,
    model,
    rows: list[dict],
    key: str | list[str],
    columns: Iterable[str],
    owned: Iterable[str] = (),
) -> None:
    """Insert or update ``rows``. A column in ``owned`` keeps its value on a row whose
    ``console_fields`` names it (items edited in the console, T22.4, P-312)."""
    index = [key] if isinstance(key, str) else key
    columns = list(columns)
    owned = set(owned)
    table = model.__table__
    for start in range(0, len(rows), 500):
        stmt = pg_insert(model).values(rows[start : start + 500])
        if columns:
            set_ = {
                c: (
                    case(
                        (literal(c, String) == func.any(table.c.console_fields), table.c[c]),
                        else_=stmt.excluded[c],
                    )
                    if c in owned
                    else stmt.excluded[c]
                )
                for c in columns
            }
            stmt = stmt.on_conflict_do_update(index_elements=index, set_=set_)
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=index)
        db.execute(stmt)


def _shown(value: Any) -> str:
    if value is None:
        return "empty"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return repr(value) if isinstance(value, str) else str(value)


def _report_console_owned(db: Session, rows: list[dict], report: Report) -> None:
    """Warning ``console_owned_kept``: each value the import would have changed in a field the
    console owns (T22.4, P-312), as ``SKU field: kept X, workbook Y``."""
    by_sku = {r["sku"]: r for r in rows}
    owned = db.execute(
        select(WarehouseItem).where(
            WarehouseItem.sku.in_(list(by_sku)), func.cardinality(WarehouseItem.console_fields) > 0
        )
    ).scalars()
    kept: list[str] = []
    for item in owned:
        row = by_sku[item.sku]
        for name in item.console_fields:
            if name in EDITABLE_FIELDS and name in row and row[name] != getattr(item, name):
                kept.append(
                    f"{item.sku} {name}: kept {_shown(getattr(item, name))}, "
                    f"workbook {_shown(row[name])}"
                )
    if kept:
        report.issue("warning", "console_owned_kept", "items", kept)


def _delete(db: Session, stmt) -> int:
    return db.execute(stmt).rowcount or 0  # ty: ignore[missing-attribute]  # DML returns a CursorResult


def _stocks(db: Session, rows: list[dict], mode: str, report: Report, actor: str, ref: str):
    count = report.count("stocks")
    single = location_policy().name == "single"
    before = db.execute(select(Stock.sku, Stock.location)).all()
    existing = {r.sku if single else (r.sku, r.location) for r in before}
    why = {"ref_type": "import", "ref_id": ref}
    for row in rows:
        key = row["sku"] if single else (row["sku"], row["location"])
        if key in existing:
            count.updated += 1
        else:
            count.inserted += 1
        apply_stock_update(
            db, row["sku"], row["stock"], actor, mode="set", location=row["location"], **why
        )
    if mode != "seed":
        return
    named = {r["sku"] if single else (r["sku"], r["location"]) for r in rows}
    for sku, location in sorted(
        {(r.sku, r.location) for r in before}, key=lambda p: (p[0], p[1] is None, p[1] or "")
    ):
        if (sku if single else (sku, location)) in named:
            continue
        query = select(func.count()).select_from(Stock).where(Stock.sku == sku)
        if not single:
            query = query.where(
                Stock.location.is_(None) if location is None else Stock.location == location
            )
        still = db.execute(query).scalar_one()
        if not still:
            continue  # single mode: an earlier bin of this SKU already cleared it
        count.deleted += still if single else 1
        apply_stock_update(
            db, sku, 0, actor, mode="set", location=None if single else location, **why
        )


def execute(db: Session, parsed: Parsed, mode: str, report: Report, actor: str, ref: str):
    seed = mode == "seed"
    # 1. what a seed replaces, dependants first
    if parsed.mp_headers is not None and seed:
        report.count("mp_details").deleted = _delete(db, delete(ListingBOMPart))
        report.count("mp_headers").deleted = _delete(db, delete(ListingBOM))
    if parsed.bom_headers is not None and seed:
        report.count("bom_details").deleted = _delete(db, delete(BOMDetail))
        report.count("bom_headers").deleted = _delete(db, delete(BOMHeader))
    db.flush()

    # 2. items
    if parsed.items is not None:
        keys = [r["sku"] for r in parsed.items]
        _count_upsert(db, WarehouseItem.sku, keys, report.count("items"))
        _report_console_owned(db, parsed.items, report)
        _upsert(
            db,
            WarehouseItem,
            parsed.items,
            "sku",
            [c for c in ITEM_COLUMNS if c != "sku"],
            owned=EDITABLE_FIELDS,
        )
        db.flush()

    # 3. stocks, through the stock engine
    if parsed.stocks is not None:
        _stocks(db, parsed.stocks, mode, report, actor, ref)

    # 4. a seed drops the items the sheet no longer has (preflight: nothing uses them)
    if parsed.items is not None and seed:
        keys = {r["sku"] for r in parsed.items}
        gone = [s for s in db.execute(select(WarehouseItem.sku)).scalars() if s not in keys]
        for start in range(0, len(gone), 1000):
            report.count("items").deleted += _delete(
                db, delete(WarehouseItem).where(WarehouseItem.sku.in_(gone[start : start + 1000]))
            )
        db.flush()

    # 5. standard BOM
    if parsed.bom_headers is not None:
        keys = [r["sku"] for r in parsed.bom_headers]
        _count_upsert(db, BOMHeader.sku, keys, report.count("bom_headers"))
        _upsert(db, BOMHeader, parsed.bom_headers, "sku", ["quantity_standard", "factor_f5"])
        db.flush()
    if parsed.bom_details is not None:
        header_ids = {
            sku: hid for sku, hid in db.execute(select(BOMHeader.sku, BOMHeader.id)).all()
        }
        if not seed:
            ids = list({header_ids[r["parent_sku"]] for r in parsed.bom_details})
            report.count("bom_details").deleted = _delete(
                db, delete(BOMDetail).where(BOMDetail.bom_header_id.in_(ids))
            )
        rows = [
            {
                "bom_header_id": header_ids[r["parent_sku"]],
                "component_sku": r["component_sku"],
                "quantity_standard": r["quantity_standard"],
                "is_not_primary_child": r["is_not_primary_child"],
            }
            for r in parsed.bom_details
        ]
        if rows:
            db.execute(insert(BOMDetail), rows)
        report.count("bom_details").inserted = len(rows)
        db.flush()

    # 6. marketplace BOM
    if parsed.mp_headers is not None:
        keys = [(r["source"], r["listing_id"]) for r in parsed.mp_headers]
        pair = tuple_(ListingBOM.source, ListingBOM.listing_id)
        existing = set()
        for start in range(0, len(keys), 1000):
            existing.update(
                (source, listing_id)
                for source, listing_id in db.execute(
                    select(ListingBOM.source, ListingBOM.listing_id).where(
                        pair.in_(keys[start : start + 1000])
                    )
                ).all()
            )
        count = report.count("mp_headers")
        count.updated += len(existing)
        count.inserted += len(keys) - len(existing)
        columns = ["item_name", "model_name", "quantity_standard", "created_date"]
        _upsert(db, ListingBOM, parsed.mp_headers, ["source", "listing_id"], columns)
        db.flush()
    if parsed.mp_details is not None:
        if not seed:
            ids = [(r["source"], r["listing_id"]) for r in parsed.mp_headers or []]
            report.count("mp_details").deleted = _delete(
                db,
                delete(ListingBOMPart).where(
                    tuple_(ListingBOMPart.source, ListingBOMPart.listing_id).in_(ids)
                ),
            )
        rows = [{k: r[k] for k in r if k not in ("order", "raw_id")} for r in parsed.mp_details]
        if rows:
            db.execute(insert(ListingBOMPart), rows)
        report.count("mp_details").inserted = len(rows)
        db.flush()


# --------------------------------------------------------------------------------- run
def run(
    source: bytes | Path,
    target: str,
    mode: str,
    *,
    apply: bool,
    actor: str,
    ref: str = "cli",
    sheets: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    """Dry run (``apply=False``: everything is done and rolled back) or apply, as one
    transaction. Returns the report; errors leave the database untouched either way."""
    if target not in TARGETS or mode not in MODES:
        raise ValueError(f"target must be one of {TARGETS}, mode one of {MODES}")
    report = Report(target=target, mode=mode)
    parsed = parse(read_workbook(source), target, mode, report, sheets)
    action = "warehouse.import" if apply else "warehouse.import.dry_run"
    inputs = {"target": target, "mode": mode, "ref": ref}
    if not report.errors:
        with get_db() as db:
            try:
                preflight(db, parsed, mode, report)
                if not report.errors:
                    execute(db, parsed, mode, report, actor, ref)
                if apply and not report.errors:
                    db.commit()
                    report.applied = True
                else:
                    db.rollback()
            except Exception:
                db.rollback()
                _audit(actor, action, inputs, False, "failed")
                raise
    result = "applied" if report.applied else f"{len(report.errors)} error(s)"
    _audit(actor, action, inputs, not report.errors, result)
    return report.as_dict()


def _audit(actor: str, action: str, inputs: dict, ok: bool, result: str) -> None:
    try:
        queries.record_audit(
            actor, action, target=inputs["target"], inputs=inputs, ok=ok, result=result
        )
    except Exception:  # never hide the import's own outcome behind an audit failure
        logger.exception("audit_write_failed")


# ------------------------------------------------------------------ one at a time (P-53)
LOCK_KEY = "warehouse:import:lock"
LOCK_TTL = 15 * 60


async def run_locked(*args, **kwargs) -> dict[str, Any]:
    """[run] in a thread, refused with 409 ``import_busy`` while another import runs."""
    if not await redis_mgr.set_nx(LOCK_KEY, kwargs.get("actor", "?"), ex=LOCK_TTL):
        raise DomainException(
            status_code=409, detail="Another import is running", code="import_busy"
        )
    try:
        return await asyncio.to_thread(run, *args, **kwargs)
    finally:
        await redis_mgr.delete(LOCK_KEY)


# ----------------------------------------------------------- uploaded files (P-53)
MAX_BYTES = 20 * 1024 * 1024
KEEP_SECONDS = 60 * 60


def imports_dir() -> Path:
    return Path(get_config_value("IMPORTS_DIR", "data/imports") or "data/imports")


def _not_found() -> DomainException:
    return DomainException(
        status_code=404, detail="Import not found or expired; upload again", code="import_not_found"
    )


def sweep(now: Optional[float] = None) -> None:
    """Delete uploads older than an hour."""
    now = time.time() if now is None else now
    directory = imports_dir()
    if not directory.is_dir():
        return
    for path in directory.glob("*.json"):
        try:
            if now - json.loads(path.read_text())["created"] > KEEP_SECONDS:
                discard(path.stem)
        except OSError, ValueError, KeyError:
            discard(path.stem)


def store(data: bytes, target: str, mode: str, actor: str, filename: str) -> str:
    sweep()
    directory = imports_dir()
    directory.mkdir(parents=True, exist_ok=True)
    import_id = secrets.token_hex(8)
    (directory / f"{import_id}.xlsx").write_bytes(data)
    meta = {
        "target": target,
        "mode": mode,
        "actor": actor,
        "filename": filename,
        "sha256": hashlib.sha256(data).hexdigest(),
        "created": time.time(),
    }
    (directory / f"{import_id}.json").write_text(json.dumps(meta))
    return import_id


def load(import_id: str) -> tuple[bytes, dict[str, Any]]:
    """The stored file and its metadata; 404 when missing, expired or changed."""
    directory = imports_dir()
    try:
        meta = json.loads((directory / f"{import_id}.json").read_text())
        data = (directory / f"{import_id}.xlsx").read_bytes()
    except OSError, ValueError:
        raise _not_found() from None
    if time.time() - meta.get("created", 0) > KEEP_SECONDS:
        discard(import_id)
        raise _not_found()
    if hashlib.sha256(data).hexdigest() != meta.get("sha256"):
        discard(import_id)
        raise _not_found()
    return data, meta


def discard(import_id: str) -> None:
    for suffix in (".xlsx", ".json"):
        (imports_dir() / f"{import_id}{suffix}").unlink(missing_ok=True)


def confirm_required(mode: str) -> bool:
    """DQ9: a seed outside development is applied only after typing the target's name."""
    return mode == "seed" and config.PRODUCTION_RULES
