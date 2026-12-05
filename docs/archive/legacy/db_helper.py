# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "openpyxl>=3.1.5",
#     "pandas>=2.0.0",
#     "psycopg[binary]>=3.2.0",
#     "pydantic>=2.10.0",
#     "python-dotenv>=1.0.0",
#     "sqlalchemy>=2.0.0",
# ]
# ///
"""Unified Database Helper: Update and Seed warehouse tables from Excel datasets.

Usage:
    uv run backend/temp/db_helper.py <table> --file <path> [options]

Examples:
    # 1. Update marketplace BOM (headers & details from new-data.xlsx):
    uv run temp/db_helper.py mp --file temp/new-data.xlsx --apply

    # 2. Update warehouse items from msbarang.xlsx:
    uv run temp/db_helper.py items --file temp/msbarang.xlsx --apply

    # 3. Seed all tables from Book1.xlsx (wipe & populate):
    uv run temp/db_helper.py all --file temp/Book1.xlsx --seed --apply

    # 4. Seed marketplace BOM (wipe & populate headers & details):
    uv run temp/db_helper.py mp --file temp/new-data.xlsx --seed --apply
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import sys
from typing import Any

from openpyxl import load_workbook
import pandas as pd

# Add backend directory to sys.path
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from dotenv import load_dotenv  # noqa: E402
load_dotenv(BACKEND_ROOT / ".env")
load_dotenv(BACKEND_ROOT.parent / ".env")

from src.models import (  # noqa: E402
    BOMDetail,
    BOMDetailMarketplace,
    BOMHeader,
    BOMHeaderMarketplace,
    ShopeeItem,
    Stock,
    WarehouseItem,
)
from src.services.queries.engine import SessionLocal  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent

# Table aliases mapping
TABLE_ALIASES: dict[str, str] = {
    # items
    "items": "items",
    "item": "items",
    "msbarang": "items",
    "barang": "items",
    "warehouse_items": "items",
    "i": "items",
    # stocks
    "stocks": "stocks",
    "stock": "stocks",
    "stk": "stocks",
    "s": "stocks",
    # standard bom headers
    "bom_headers": "bom_headers",
    "bom_header": "bom_headers",
    "bh": "bom_headers",
    "std_headers": "bom_headers",
    "std_header": "bom_headers",
    # standard bom details
    "bom_details": "bom_details",
    "bom_detail": "bom_details",
    "bd": "bom_details",
    "std_details": "bom_details",
    "std_detail": "bom_details",
    # standard bom combined
    "bom": "bom",
    "boms": "bom",
    "standard_bom": "bom",
    "std_bom": "bom",
    "b": "bom",
    # marketplace bom (always processes both headers & details)
    "bom_headers_marketplace": "bom_marketplace",
    "bom_header_marketplace": "bom_marketplace",
    "bhm": "bom_marketplace",
    "marketplace_headers": "bom_marketplace",
    "marketplace_header": "bom_marketplace",
    "header": "bom_marketplace",
    "headers": "bom_marketplace",
    "mph": "bom_marketplace",
    "bom_details_marketplace": "bom_marketplace",
    "bom_detail_marketplace": "bom_marketplace",
    "bdm": "bom_marketplace",
    "marketplace_details": "bom_marketplace",
    "marketplace_detail": "bom_marketplace",
    "detail": "bom_marketplace",
    "details": "bom_marketplace",
    "mpd": "bom_marketplace",
    "bom_marketplace": "bom_marketplace",
    "marketplace_bom": "bom_marketplace",
    "mp_bom": "bom_marketplace",
    "mpbom": "bom_marketplace",
    "mp": "bom_marketplace",
    "marketplace": "bom_marketplace",
    "both": "bom_marketplace",
    # shopee items
    "shopee_items": "shopee_items",
    "shopee_item": "shopee_items",
    "shopee": "shopee_items",
    "ms_shopee": "shopee_items",
    "msshopee": "shopee_items",
    "si": "shopee_items",
    "mbs": "shopee_items",
    # all tables
    "all": "all",
    "full": "all",
    "a": "all",
}

# Column synonym mappings for flexible Excel parsing
ITEM_COL_MAP = {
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
    "discontinued": ["Discontinued?", "Discontinued", "is_discontinued", "Disc"],
    "location": ["LocDef", "location", "Lokasi", "Location"],
}

STOCK_COL_MAP = {
    "sku": ["IDBrng", "sku", "SKU", "IDItem"],
    "stock": ["Stock", "stock", "Qty", "Jumlah", "Stok"],
    "location": ["LocDef", "location", "Lokasi", "Location"],
}

BOM_HEADER_COL_MAP = {
    "sku": ["IDParent", "sku", "SKU", "IDBrng"],
    "quantity_standard": ["QtyStdr", "quantity_standard", "Qty", "Jumlah"],
    "factor_f5": ["F5", "factor_f5", "FactorF5"],
    "discontinued": ["Discontinued?", "Discontinued", "is_discontinued", "Disc"],
}

BOM_DETAIL_COL_MAP = {
    "id": ["ID", "id", "Id"],
    "parent_sku": ["IDParent", "parent_sku", "ParentSKU", "sku", "IDBrng"],
    "bom_header_id": ["bom_header_id", "BOMHeaderID"],
    "component_sku": ["IDBB", "component_sku", "IDBrng", "sku", "SKU", "ComponentSKU"],
    "quantity_standard": ["QtyBBStdr", "quantity_standard", "QtyStdr", "Qty", "Jumlah"],
    "is_not_primary_child": ["NOTPrimaryChild", "is_not_primary_child", "NotPrimaryChild"],
}

BOM_HEADER_MP_COL_MAP = {
    "shopee_id": ["IDVarian", "IDParent", "shopee_id", "IDshopee", "model_id", "KodeVariasi"],
    "id_parent": ["IDParent", "item_id", "IDshopee", "IDItem"],
    "id_varian": ["IDVarian", "model_id", "KodeVariasi"],
    "item_name": ["DescParent", "item_name", "Deskripsi", "NmBrng", "DESCshopee", "ItemName"],
    "model_name": ["Varian", "model_name", "NmVariasi", "Variasi", "ModelName"],
    "quantity_standard": ["QtyStdr", "quantity_standard", "Qty", "Jumlah"],
    "marketplace": ["MarketPlace", "marketplace", "Marketplace"],
    "created_date": ["CreatedDate", "created_date", "TglCreate", "CreatedAt"],
    "discontinued": ["Discontinued?", "Discontinued", "is_discontinued", "Disc"],
}

BOM_DETAIL_MP_COL_MAP = {
    "id": ["ID", "id", "Id"],
    "shopee_id": ["IDVarian", "IDParent", "shopee_id", "model_id", "KodeVariasi", "IDshopee"],
    "component_sku": ["IDBB", "component_sku", "IDBrng", "sku", "SKU", "ComponentSKU"],
    "quantity_standard": ["QtyBBStdr", "quantity_standard", "QtyStdr", "Qty", "Jumlah"],
    "is_not_primary_child": ["NOTPrimaryChild", "is_not_primary_child", "NotPrimaryChild"],
    "created_date": ["CreatedDate", "created_date", "TglCreate", "CreatedAt"],
}

SHOPEE_ITEM_COL_MAP = {
    "item_id": ["IDshopee", "item_id", "ItemID", "IDItem"],
    "item_name": ["DESCshopee", "item_name", "ItemName", "Deskripsi"],
    "model_id": ["KodeVariasi", "model_id", "ModelID", "IDVarian"],
    "model_name": ["NmVariasi", "model_name", "ModelName", "Varian"],
    "has_variant": ["AdaVarian?", "has_variant", "AdaVarian"],
    "sku": ["IDbh", "sku", "SKU", "IDBrng"],
    "sell_price_factor": ["FaktorKaliHargaJual", "sell_price_factor"],
    "created_at": ["TglCreate", "created_at", "CreatedAt", "CreatedDate"],
    "factor_x": ["FaktorX", "factor_x"],
    "factor_plus": ["Faktor+", "factor_plus", "FaktorPlus"],
}

# Type sets for WarehouseItem attributes
STRING_FIELDS = {
    "sku", "item_name", "uom", "supplier_barcode", "manufacturer",
    "item_name_manufacturer", "whole_uom", "qty_per_box", "price_list_name",
    "item_group", "jar_group", "jar_type", "category", "desc_label",
    "sku_factory", "picture", "lid_type", "photo", "note", "dimension_notes",
}
BOOL_FIELDS = {"hide_in_price_list", "is_parent", "is_child", "exclude_stock_control"}
FLOAT_FIELDS = {
    "sell_price", "manufacturer_price", "price_before_discount_tax", "whole_deno",
    "weight_per_pcs", "box_length", "box_width", "box_height", "qty_per_pack",
    "top_length", "top_width", "jar_length", "jar_width", "jar_height",
    "boxes_per_bundle", "moq", "sell_price_bh", "sell_price_tokped",
    "jar_capacity_gr", "height", "bottom_length", "bottom_width",
    "sales_commission_percent", "item_value_intv", "item_value_target",
    "weight_kg", "volume_m3", "salesman_base_kelp_order",
    "salesman_base_price_list_intv", "factor_f5", "factor_x", "factor_plus",
}


# Robust conversion helpers
def clean_val(val: Any) -> Any:
    if val is None or val == "" or pd.isna(val):
        return None
    return val


def to_str(val: Any) -> str | None:
    v = clean_val(val)
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip() or None


def to_int(val: Any) -> int | None:
    v = clean_val(val)
    if v is None:
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def to_float(val: Any) -> float | None:
    v = clean_val(val)
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def to_bool(val: Any) -> bool:
    v = clean_val(val)
    if v is None:
        return False
    if isinstance(v, str):
        v_clean = v.strip().lower()
        if v_clean in ("true", "1", "y", "yes", "t"):
            return True
        if v_clean in ("false", "0", "n", "no", "f", ""):
            return False
    try:
        return bool(float(v))
    except (ValueError, TypeError):
        return bool(v)


def parse_date(val: Any) -> datetime | None:
    v = clean_val(val)
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    # Check yymmdd string format
    digits = "".join(ch for ch in str(v) if ch.isdigit())
    if len(digits) == 6:
        try:
            return datetime(int(digits[:2]) + 2000, int(digits[2:4]), int(digits[4:6]))
        except ValueError:
            pass
    try:
        dt = pd.to_datetime(str(v).strip(), errors="coerce")
        if pd.isnull(dt):
            return None
        return dt.to_pydatetime()
    except Exception:
        return None


def get_field(row: dict[str, Any], candidates: list[str]) -> Any:
    for name in candidates:
        if name in row and row[name] is not None and row[name] != "":
            return row[name]
        for k, v in row.items():
            if str(k).strip().lower() == name.lower() and v is not None and v != "":
                return v
    return None


def read_sheet_rows(sheet) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    headers: list[str] | None = None
    for row in sheet.iter_rows(values_only=True):
        if headers is None:
            headers = [str(cell).strip() if cell is not None else "" for cell in row]
            continue
        if not any(row):
            continue
        rows.append(dict(zip(headers, row)))
    return rows


def normalize_sheet_key(name: str) -> str:
    return name.lower().replace("_", "").replace("-", "").replace(" ", "")


def resolve_sheet_name(
    wb_sheetnames: list[str],
    requested_sheet: str | None,
    table_type: str,
    file_path: Path,
) -> str:
    if requested_sheet:
        if requested_sheet in wb_sheetnames:
            return requested_sheet
        for s in wb_sheetnames:
            if s.lower() == requested_sheet.lower():
                return s
        for s in wb_sheetnames:
            if normalize_sheet_key(s) == normalize_sheet_key(requested_sheet):
                return s
        sys.exit(
            f"Error: Sheet '{requested_sheet}' not found in {file_path.name}.\n"
            f"Available sheets: {wb_sheetnames}"
        )

    if len(wb_sheetnames) == 1:
        return wb_sheetnames[0]

    candidate_map = {
        "items": ["msbarang", "items", "item", "barang", "warehouse_items", "sheet1"],
        "stocks": ["stocks", "stock", "locdef", "sheet1"],
        "bom_headers": ["bom_header", "bom_headers", "standard_bom_header", "bomhdr", "bom_hdr"],
        "bom_details": ["bom_detail", "bom_details", "standard_bom_detail", "bomdtl", "bom_dtl"],
        "bom_headers_marketplace": [
            "header", "headers", "bom_header_marketplace", "bom_headermarketplace", "bom_headers_marketplace", "bhm", "msheader", "mph"
        ],
        "bom_details_marketplace": [
            "detail", "details", "bom_detail_marketplace", "bom_detailmarketplace", "bom_details_marketplace", "bdm", "msdetail", "mpd"
        ],
        "shopee_items": ["msbarangshopee", "shopee_items", "shopee", "ms_shopee", "msshopee", "si", "mbs"],
    }

    candidates = candidate_map.get(table_type, [table_type])
    for c in candidates:
        for s in wb_sheetnames:
            if s.lower() == c.lower() or normalize_sheet_key(s) == normalize_sheet_key(c):
                return s

    sys.exit(
        f"Error: Could not auto-detect sheet for '{table_type}' in {file_path.name}.\n"
        f"Available sheets: {wb_sheetnames}\n"
        f"Please specify sheet explicitly with --sheet or specific sheet flag."
    )


def normalize_table_choice(val: str) -> str:
    v = val.strip().lower()
    if v in TABLE_ALIASES:
        return TABLE_ALIASES[v]
    raise argparse.ArgumentTypeError(
        f"Invalid table '{val}'.\n"
        f"Supported tables: items, stocks, bom_headers, bom_details, bom, "
        f"bom_marketplace (mp, bhm, bdm), shopee_items (shopee), all"
    )


def parse_item_dict(row: dict[str, Any]) -> dict[str, Any]:
    sku = to_str(get_field(row, ITEM_COL_MAP["sku"]))
    if not sku:
        return {}
    res: dict[str, Any] = {"sku": sku}
    for col_attr, candidates in ITEM_COL_MAP.items():
        if col_attr in ("sku", "discontinued", "location"):
            continue
        raw_val = get_field(row, candidates)
        if raw_val is None or raw_val == "":
            res[col_attr] = None
        elif col_attr in ("update_date", "created_date"):
            res[col_attr] = parse_date(raw_val)
        elif col_attr in STRING_FIELDS:
            res[col_attr] = to_str(raw_val)
        elif col_attr in BOOL_FIELDS:
            res[col_attr] = to_bool(raw_val)
        elif col_attr in FLOAT_FIELDS:
            res[col_attr] = to_float(raw_val)
        else:
            res[col_attr] = to_int(raw_val)
    return res


def resolve_marketplace_header_shopee_id(row: dict[str, Any]) -> tuple[int | None, int | None, int | None, bool]:
    """Resolves shopee_id for a marketplace header row based on Varian column.

    Rules:
      - If 'Varian' is NOT null/empty -> use IDVarian (fallback to IDParent)
      - If 'Varian' is null/empty -> use IDParent (fallback to IDVarian)
    Returns:
      (resolved_shopee_id, id_parent_int, id_varian_int, is_varian_not_null)
    """
    varian = to_str(get_field(row, BOM_HEADER_MP_COL_MAP["model_name"]))
    is_v_not_null = varian is not None

    id_parent_raw = get_field(row, BOM_HEADER_MP_COL_MAP["id_parent"])
    id_varian_raw = get_field(row, BOM_HEADER_MP_COL_MAP["id_varian"])

    id_parent_int = to_int(id_parent_raw)
    id_varian_int = to_int(id_varian_raw)

    if is_v_not_null:
        resolved = id_varian_int if id_varian_int is not None else id_parent_int
    else:
        resolved = id_parent_int if id_parent_int is not None else id_varian_int

    if resolved is None:
        resolved = to_int(get_field(row, BOM_HEADER_MP_COL_MAP["shopee_id"]))

    return resolved, id_parent_int, id_varian_int, is_v_not_null


def build_marketplace_headers_and_id_map(
    raw_header_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[int, int]]:
    """Parses marketplace header rows and builds an ID mapping for detail rows.

    Returns:
      (bhm_rows, header_id_map)
      header_id_map maps raw detail reference IDs (e.g. IDVarian or IDParent)
      to the resolved header shopee_id.
    """
    bhm_rows = []
    header_id_map: dict[int, int] = {}

    for r in raw_header_rows:
        if to_bool(get_field(r, BOM_HEADER_MP_COL_MAP["discontinued"])):
            continue
        shopee_id, id_parent, id_varian, is_v_not_null = resolve_marketplace_header_shopee_id(r)
        if shopee_id is None:
            continue

        bhm_rows.append({
            "shopee_id": shopee_id,
            "item_name": to_str(get_field(r, BOM_HEADER_MP_COL_MAP["item_name"])),
            "model_name": to_str(get_field(r, BOM_HEADER_MP_COL_MAP["model_name"])),
            "quantity_standard": to_int(get_field(r, BOM_HEADER_MP_COL_MAP["quantity_standard"])),
            "marketplace": to_str(get_field(r, BOM_HEADER_MP_COL_MAP["marketplace"])),
            "created_date": parse_date(get_field(r, BOM_HEADER_MP_COL_MAP["created_date"])),
        })

        # Register mapping for details
        header_id_map[shopee_id] = shopee_id
        if id_varian is not None:
            header_id_map[id_varian] = shopee_id
        if id_parent is not None and not is_v_not_null:
            header_id_map[id_parent] = shopee_id

    return bhm_rows, header_id_map


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Unified DB Helper: Update and Seed warehouse tables from Excel files.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "table",
        type=normalize_table_choice,
        nargs="?",
        default=None,
        help=(
            "Target table or group to process:\n"
            "  - items       (aliases: item, msbarang, barang, i)\n"
            "  - stocks      (aliases: stock, stk, s)\n"
            "  - bom_headers (aliases: bom_header, bh, std_headers)\n"
            "  - bom_details (aliases: bom_detail, bd, std_details)\n"
            "  - bom         (aliases: boms, standard_bom, b)\n"
            "  - mp          (aliases: bom_marketplace, marketplace_bom, bhm, bdm, both)\n"
            "  - shopee      (aliases: shopee_items, shopee_item, ms_shopee, si, mbs)\n"
            "  - all         (aliases: full, a)\n"
        ),
    )
    parser.add_argument(
        "--table", "-t",
        dest="table_opt",
        type=normalize_table_choice,
        default=None,
        help="Target table (alternative to positional table argument)",
    )
    parser.add_argument(
        "--seed", "-S",
        action="store_true",
        help="Enable seed mode (wipe and reseed table). Default is Update mode (upsert/refresh)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute database modifications (default is dry run)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass preflight foreign key and reference integrity validations",
    )
    parser.add_argument(
        "--file", "-f",
        type=Path,
        required=True,
        help="Path to .xlsx dataset file (required)",
    )
    parser.add_argument(
        "--sheet", "-s",
        type=str,
        default=None,
        help="Sheet name to read (for single table operations)",
    )
    # Sheet overrides
    parser.add_argument("--item-sheet", type=str, default=None, help="Sheet name for items")
    parser.add_argument("--stock-sheet", type=str, default=None, help="Sheet name for stocks")
    parser.add_argument("--bom-header-sheet", type=str, default=None, help="Sheet name for standard BOM headers")
    parser.add_argument("--bom-detail-sheet", type=str, default=None, help="Sheet name for standard BOM details")
    parser.add_argument("--header-sheet", "--mp-header-sheet", dest="header_sheet", type=str, default=None,
                        help="Sheet name for marketplace BOM headers")
    parser.add_argument("--detail-sheet", "--mp-detail-sheet", dest="detail_sheet", type=str, default=None,
                        help="Sheet name for marketplace BOM details")
    parser.add_argument("--shopee-sheet", type=str, default=None, help="Sheet name for Shopee items")

    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()

    target_table = args.table_opt or args.table
    if not target_table:
        parser.print_help()
        print("\nError: Please specify target table (e.g. 'items', 'mp', 'bdm', 'all').")
        return 1

    file_path = args.file
    if not file_path:
        print("Error: Missing required argument: --file / -f <path_to_excel_file>")
        return 1

    if not file_path.exists():
        print(f"Error: Dataset file '{file_path}' not found.")
        return 1

    mode_label = "SEED (Wipe & Reseed)" if args.seed else "UPDATE (Safe Upsert/Refresh)"
    action_label = "APPLY" if args.apply else "DRY RUN (Simulated)"

    print("=" * 60)
    print(" UNIFIED DATABASE HELPER")
    print(f" Target Table : {target_table.upper()}")
    print(f" Mode         : {mode_label}")
    print(f" Execution    : {action_label}")
    print(f" File         : {file_path.name} ({file_path})")
    print("=" * 60)

    wb = load_workbook(file_path, read_only=True, data_only=True)
    available_sheets = wb.sheetnames
    print(f"Available sheet(s) in workbook: {available_sheets}")

    # Read needed sheets
    loaded_data: dict[str, list[dict[str, Any]]] = {}

    def load_target_sheet(t_type: str, explicit_override: str | None = None) -> list[dict[str, Any]]:
        s_name = resolve_sheet_name(
            wb_sheetnames=available_sheets,
            requested_sheet=explicit_override or args.sheet,
            table_type=t_type,
            file_path=file_path,
        )
        print(f"  Reading '{t_type}' from sheet: '{s_name}' ...")
        rows = read_sheet_rows(wb[s_name])
        print(f"    Loaded {len(rows)} raw rows")
        return rows

    try:
        if target_table in ("items", "all"):
            if target_table != "all" or any(normalize_sheet_key(s) in ("msbarang", "items", "item", "barang", "sheet1") for s in available_sheets):
                loaded_data["items"] = load_target_sheet("items", args.item_sheet)
        if target_table in ("stocks", "all"):
            if target_table == "stocks" or (args.stock_sheet and any(normalize_sheet_key(s) == normalize_sheet_key(args.stock_sheet) for s in available_sheets)):
                loaded_data["stocks"] = load_target_sheet("stocks", args.stock_sheet)
        if target_table in ("bom_headers", "bom", "all"):
            if target_table != "all" or any(normalize_sheet_key(s) in ("bomheader", "bomheaders", "standardbomheader") for s in available_sheets):
                loaded_data["bom_headers"] = load_target_sheet("bom_headers", args.bom_header_sheet)
        if target_table in ("bom_details", "bom", "all"):
            if target_table != "all" or any(normalize_sheet_key(s) in ("bomdetail", "bomdetails", "standardbomdetail") for s in available_sheets):
                loaded_data["bom_details"] = load_target_sheet("bom_details", args.bom_detail_sheet)
        if target_table in ("bom_marketplace", "all"):
            if target_table == "bom_marketplace" or any(normalize_sheet_key(s) in ("header", "headers", "bomheadermarketplace", "bomheadersmarketplace", "bhm") for s in available_sheets):
                loaded_data["bom_headers_marketplace"] = load_target_sheet("bom_headers_marketplace", args.header_sheet)
            if target_table == "bom_marketplace" or any(normalize_sheet_key(s) in ("detail", "details", "bomdetailmarketplace", "bomdetailsmarketplace", "bdm") for s in available_sheets):
                loaded_data["bom_details_marketplace"] = load_target_sheet("bom_details_marketplace", args.detail_sheet)
            if target_table == "bom_marketplace":
                if "bom_headers_marketplace" not in loaded_data or "bom_details_marketplace" not in loaded_data:
                    sys.exit("Error: Marketplace BOM update requires both headers and details sheets.")
                if len(available_sheets) == 1 and not (args.header_sheet and args.detail_sheet):
                    sys.exit("Error: Marketplace BOM update requires both headers and details sheets in workbook.")
        if target_table in ("shopee_items", "all"):
            if target_table != "all" or any(normalize_sheet_key(s) in ("msbarangshopee", "shopeeitems", "shopee", "msshopee") for s in available_sheets):
                loaded_data["shopee_items"] = load_target_sheet("shopee_items", args.shopee_sheet)
    finally:
        wb.close()

    # Preflight Validations
    from sqlalchemy import text
    db = SessionLocal()
    try:
        if not args.force:
            print("\nRunning preflight validations...")

            # 1. If modifying or wiping items, check dependent foreign keys
            if "items" in loaded_data:
                existing_skus_in_db = set(
                    db.execute(text("SELECT sku FROM warehouse.items WHERE sku IS NOT NULL AND sku <> ''")).scalars().all()
                )
                sheet_items = [
                    parse_item_dict(r) for r in loaded_data["items"]
                    if not to_bool(get_field(r, ITEM_COL_MAP["discontinued"]))
                ]
                new_skus = {it["sku"] for it in sheet_items if it.get("sku")}

                if args.seed:
                    if target_table == "all":
                        print(f"  [OK] Items: {len(new_skus)} active items to seed (full DB wipe mode)")
                    else:
                        # Check FKs currently referencing warehouse.items in tables not being wiped
                        refs = set(db.execute(text(
                            "SELECT sku FROM warehouse.stocks WHERE sku IS NOT NULL AND sku <> '' "
                            "UNION SELECT sku FROM warehouse.shopee_items WHERE sku IS NOT NULL AND sku <> '' "
                            "UNION SELECT sku FROM warehouse.bom_headers WHERE sku IS NOT NULL AND sku <> '' "
                            "UNION SELECT component_sku FROM warehouse.bom_details WHERE component_sku IS NOT NULL AND component_sku <> '' "
                            "UNION SELECT component_sku FROM warehouse.bom_details_marketplace WHERE component_sku IS NOT NULL AND component_sku <> ''"
                        )).scalars().all())
                        missing_refs = sorted(refs - new_skus)
                        if missing_refs:
                            print(f"Preflight FAILED: {len(missing_refs)} currently-referenced SKU(s) missing from new items sheet:")
                            for sku in missing_refs[:15]:
                                print(f"   - {sku}")
                            if len(missing_refs) > 15:
                                print(f"   ... and {len(missing_refs) - 15} more")
                            print("Fix the Excel sheet or use --force to bypass.")
                            return 1
                        print(f"  [OK] Items: All {len(refs)} DB referenced SKUs exist in new items dataset")
                else:
                    print(f"  [OK] Items: {len(new_skus)} valid items to upsert")

            # 2. Marketplace BOM preflight
            if "bom_headers_marketplace" in loaded_data and "bom_details_marketplace" in loaded_data:
                db_skus = set(
                    db.execute(text("SELECT sku FROM warehouse.items WHERE sku IS NOT NULL AND sku <> ''")).scalars().all()
                )
                if "items" in loaded_data:
                    db_skus.update({
                        to_str(get_field(r, ITEM_COL_MAP["sku"])) for r in loaded_data["items"]
                    } - {None})

                detail_skus = {
                    to_str(get_field(r, BOM_DETAIL_MP_COL_MAP["component_sku"]))
                    for r in loaded_data["bom_details_marketplace"]
                } - {None}
                missing_skus = sorted(detail_skus - db_skus)
                if missing_skus:
                    print(f"Preflight FAILED: {len(missing_skus)} component SKU(s) in marketplace detail sheet not found in warehouse.items:")
                    for sku in missing_skus[:15]:
                        print(f"   - {sku}")
                    if len(missing_skus) > 15:
                        print(f"   ... and {len(missing_skus) - 15} more")
                    print("Fix Excel sheet or use --force.")
                    return 1
                print(f"  [OK] Marketplace Details: All {len(detail_skus)} component SKUs exist in warehouse.items")

                # Validate details link to valid resolved headers
                parsed_headers, h_id_map = build_marketplace_headers_and_id_map(loaded_data["bom_headers_marketplace"])
                valid_header_ids = {h["shopee_id"] for h in parsed_headers}

                unmatched_detail_ids = set()
                for r in loaded_data["bom_details_marketplace"]:
                    raw_id = to_int(get_field(r, BOM_DETAIL_MP_COL_MAP["shopee_id"]))
                    if raw_id is None:
                        continue
                    mapped_id = h_id_map.get(raw_id, raw_id)
                    if mapped_id not in valid_header_ids:
                        unmatched_detail_ids.add(raw_id)

                if unmatched_detail_ids:
                    print(f"Preflight WARNING: {len(unmatched_detail_ids)} detail reference ID(s) do not match any active marketplace BOM header:")
                    for uid in sorted(unmatched_detail_ids)[:10]:
                        print(f"   - {uid}")
                    if not args.force:
                        print("Fix header/detail sheets or use --force.")
                        return 1
                else:
                    print(f"  [OK] Marketplace Details: All detail rows match active marketplace headers ({len(valid_header_ids)} active headers)")

            # 3. Standard BOM preflight
            if "bom_headers" in loaded_data:
                db_skus = set(
                    db.execute(text("SELECT sku FROM warehouse.items WHERE sku IS NOT NULL AND sku <> ''")).scalars().all()
                )
                if "items" in loaded_data:
                    db_skus.update({
                        to_str(get_field(r, ITEM_COL_MAP["sku"])) for r in loaded_data["items"]
                    } - {None})
                header_skus = {
                    to_str(get_field(r, BOM_HEADER_COL_MAP["sku"]))
                    for r in loaded_data["bom_headers"]
                    if not to_bool(get_field(r, BOM_HEADER_COL_MAP["discontinued"]))
                } - {None}
                missing_parent_skus = sorted(header_skus - db_skus)
                if missing_parent_skus:
                    print(f"Preflight WARNING: {len(missing_parent_skus)} standard BOM parent SKU(s) not in warehouse.items:")
                    for sku in missing_parent_skus[:10]:
                        print(f"   - {sku}")
                    if not args.force:
                        print("Fix items first or use --force.")
                        return 1

            if "bom_details" in loaded_data:
                db_skus = set(
                    db.execute(text("SELECT sku FROM warehouse.items WHERE sku IS NOT NULL AND sku <> ''")).scalars().all()
                )
                if "items" in loaded_data:
                    db_skus.update({
                        to_str(get_field(r, ITEM_COL_MAP["sku"])) for r in loaded_data["items"]
                    } - {None})
                detail_comp_skus = {
                    to_str(get_field(r, BOM_DETAIL_COL_MAP["component_sku"]))
                    for r in loaded_data["bom_details"]
                } - {None}
                missing_comp_skus = sorted(detail_comp_skus - db_skus)
                if missing_comp_skus:
                    print(f"Preflight FAILED: {len(missing_comp_skus)} standard BOM component SKU(s) not in warehouse.items:")
                    for sku in missing_comp_skus[:15]:
                        print(f"   - {sku}")
                    if not args.force:
                        return 1
                print(f"  [OK] Standard BOM Details: All {len(detail_comp_skus)} component SKUs exist in warehouse.items")

    finally:
        db.close()

    # Dry-Run Reporting
    if not args.apply:
        print("\n" + "=" * 60)
        print(" DRY RUN SUMMARY (Nothing modified in DB)")
        print(" Re-run with --apply to execute changes.")
        print("=" * 60)
        for key, rows in loaded_data.items():
            if key == "items":
                disc = sum(1 for r in rows if to_bool(get_field(r, ITEM_COL_MAP["discontinued"])))
                print(f"  warehouse.items                 : {len(rows) - disc} active rows to upsert ({disc} discontinued skipped)")
            elif key == "bom_headers_marketplace":
                bhm_rows, _ = build_marketplace_headers_and_id_map(rows)
                disc = len(rows) - len(bhm_rows)
                print(f"  warehouse.bom_headers_marketplace: {len(bhm_rows)} active headers to upsert/insert ({disc} discontinued/invalid skipped)")
            elif key == "bom_details_marketplace":
                print(f"  warehouse.bom_details_marketplace: {len(rows)} detail rows to process")
            elif key == "bom_headers":
                disc = sum(1 for r in rows if to_bool(get_field(r, BOM_HEADER_COL_MAP["discontinued"])))
                print(f"  warehouse.bom_headers           : {len(rows) - disc} active headers to insert ({disc} discontinued skipped)")
            elif key == "bom_details":
                print(f"  warehouse.bom_details           : {len(rows)} detail rows to insert")
            elif key == "shopee_items":
                print(f"  warehouse.shopee_items          : {len(rows)} rows to insert")
            elif key == "stocks":
                print(f"  warehouse.stocks                : {len(rows)} rows to update/insert")
        return 0

    # APPLY: Execute inside single transaction
    print("\nApplying changes to PostgreSQL database...")
    db = SessionLocal()
    try:
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        # If SEED mode for 'all', truncate tables in foreign key order
        if args.seed and target_table == "all":
            print("  Wiping warehouse tables in foreign-key dependency order...")
            db.execute(text("DELETE FROM warehouse.bom_details"))
            db.execute(text("DELETE FROM warehouse.bom_details_marketplace"))
            db.execute(text("DELETE FROM warehouse.shopee_items"))
            db.execute(text("DELETE FROM warehouse.stocks"))
            db.execute(text("DELETE FROM warehouse.bom_headers"))
            db.execute(text("DELETE FROM warehouse.bom_headers_marketplace"))
            db.execute(text("DELETE FROM warehouse.items"))
            db.flush()
            print("  Cleared warehouse tables.")

        # 1. Process Items
        if "items" in loaded_data:
            print("  Processing warehouse.items ...")
            raw_items = loaded_data["items"]
            item_objs = []
            stock_objs = []
            for r in raw_items:
                if to_bool(get_field(r, ITEM_COL_MAP["discontinued"])):
                    continue
                parsed = parse_item_dict(r)
                if parsed:
                    item_objs.append(parsed)
                    loc = to_str(get_field(r, ITEM_COL_MAP["location"]))
                    stock_objs.append({"sku": parsed["sku"], "stock": 0, "location": loc})

            if args.seed and target_table != "all":
                # Wipe unreferenced items
                ref_sql = (
                    "SELECT sku FROM warehouse.stocks WHERE sku IS NOT NULL AND sku <> '' "
                    "UNION SELECT sku FROM warehouse.shopee_items WHERE sku IS NOT NULL AND sku <> '' "
                    "UNION SELECT sku FROM warehouse.bom_headers WHERE sku IS NOT NULL AND sku <> '' "
                    "UNION SELECT component_sku FROM warehouse.bom_details WHERE component_sku IS NOT NULL AND component_sku <> '' "
                    "UNION SELECT component_sku FROM warehouse.bom_details_marketplace WHERE component_sku IS NOT NULL AND component_sku <> ''"
                )
                res = db.execute(text(f"DELETE FROM warehouse.items WHERE sku NOT IN ({ref_sql})"))
                print(f"    Wiped {res.rowcount} unreferenced item(s)")

            # Upsert items in chunks of 200
            update_cols = [c.name for c in WarehouseItem.__table__.columns if c.name != "sku"]
            for start in range(0, len(item_objs), 200):
                chunk = item_objs[start : start + 200]
                stmt = pg_insert(WarehouseItem).values(chunk)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["sku"],
                    set_={name: stmt.excluded[name] for name in update_cols},
                )
                db.execute(stmt)
            db.flush()
            print(f"    Upserted {len(item_objs)} items into warehouse.items")

            # If seed mode or full initial seed, seed stocks with initial location
            if args.seed and stock_objs:
                print(f"    Initializing {len(stock_objs)} stock entries with default locations...")
                for s in stock_objs:
                    db.add(Stock(sku=s["sku"], stock=s["stock"], location=s["location"]))
                db.flush()

        # 2. Process Stocks (if separate stock sheet)
        if "stocks" in loaded_data and not (args.seed and "items" in loaded_data):
            print("  Processing warehouse.stocks ...")
            if args.seed:
                db.execute(text("DELETE FROM warehouse.stocks"))
                db.flush()
            for r in loaded_data["stocks"]:
                sku = to_str(get_field(r, STOCK_COL_MAP["sku"]))
                if not sku:
                    continue
                qty = to_int(get_field(r, STOCK_COL_MAP["stock"])) or 0
                loc = to_str(get_field(r, STOCK_COL_MAP["location"]))
                existing = db.query(Stock).filter(Stock.sku == sku).first()
                if existing:
                    existing.stock = qty
                    if loc:
                        existing.location = loc
                else:
                    db.add(Stock(sku=sku, stock=qty, location=loc))
            db.flush()
            print(f"    Processed {len(loaded_data['stocks'])} rows in warehouse.stocks")

        # 3. Process Standard BOM Headers & Details
        if "bom_headers" in loaded_data:
            print("  Processing warehouse.bom_headers ...")
            if args.seed:
                if "bom_details" in loaded_data or target_table in ("bom", "all"):
                    db.execute(text("DELETE FROM warehouse.bom_details"))
                    db.execute(text("DELETE FROM warehouse.bom_headers"))
                    db.flush()
                else:
                    # Seed only headers: snapshot existing details
                    saved_std_details = db.execute(text(
                        "SELECT id, bom_header_id, component_sku, quantity_standard, is_not_primary_child "
                        "FROM warehouse.bom_details"
                    )).fetchall()
                    old_hdr_sku_map = dict(db.execute(text("SELECT id, sku FROM warehouse.bom_headers")).fetchall())
                    db.execute(text("DELETE FROM warehouse.bom_details"))
                    db.execute(text("DELETE FROM warehouse.bom_headers"))
                    db.flush()

            bom_headers_raw = []
            for r in loaded_data["bom_headers"]:
                if to_bool(get_field(r, BOM_HEADER_COL_MAP["discontinued"])):
                    continue
                sku = to_str(get_field(r, BOM_HEADER_COL_MAP["sku"]))
                if not sku:
                    continue
                bom_headers_raw.append({
                    "sku": sku,
                    "quantity_standard": to_int(get_field(r, BOM_HEADER_COL_MAP["quantity_standard"])),
                    "factor_f5": to_float(get_field(r, BOM_HEADER_COL_MAP["factor_f5"])),
                })

            if args.seed:
                for h_dict in bom_headers_raw:
                    db.add(BOMHeader(**h_dict))
                db.flush()
                print(f"    Saved {len(bom_headers_raw)} BOM headers")

                if "bom_details" not in loaded_data and 'saved_std_details' in locals():
                    new_hdr_sku_map = dict(db.execute(text("SELECT sku, id FROM warehouse.bom_headers")).fetchall())
                    restored_dtls = 0
                    for row in saved_std_details:
                        old_hid = row[1]
                        sku = old_hdr_sku_map.get(old_hid)
                        if sku and sku in new_hdr_sku_map:
                            db.add(BOMDetail(
                                id=row[0],
                                bom_header_id=new_hdr_sku_map[sku],
                                component_sku=row[2],
                                quantity_standard=row[3],
                                is_not_primary_child=row[4],
                            ))
                            restored_dtls += 1
                    db.flush()
                    print(f"    Restored {restored_dtls} standard BOM detail(s) after header reseed")
            else:
                # Update mode: upsert headers
                for start in range(0, len(bom_headers_raw), 200):
                    chunk = bom_headers_raw[start : start + 200]
                    stmt = pg_insert(BOMHeader).values(chunk)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["sku"],
                        set_={
                            "quantity_standard": stmt.excluded.quantity_standard,
                            "factor_f5": stmt.excluded.factor_f5,
                        },
                    )
                    db.execute(stmt)
                db.flush()
                print(f"    Upserted {len(bom_headers_raw)} BOM headers")

            bom_hdr_map = dict(db.execute(text("SELECT sku, id FROM warehouse.bom_headers")).fetchall())

            if "bom_details" in loaded_data:
                print("  Processing warehouse.bom_details ...")
                db_skus = set(db.execute(text("SELECT sku FROM warehouse.items")).scalars().all())
                if not args.seed:
                    # In update mode, wipe details only for the parent skus present in the sheet
                    parent_skus_in_sheet = {
                        to_str(get_field(r, BOM_DETAIL_COL_MAP["parent_sku"]))
                        for r in loaded_data["bom_details"]
                    } - {None}
                    affected_hdr_ids = [bom_hdr_map[s] for s in parent_skus_in_sheet if s in bom_hdr_map]
                    if affected_hdr_ids:
                        db.execute(
                            text("DELETE FROM warehouse.bom_details WHERE bom_header_id = ANY(:hids)"),
                            {"hids": affected_hdr_ids},
                        )
                        db.flush()

                bom_dtls_to_add = []
                for r in loaded_data["bom_details"]:
                    parent_sku = to_str(get_field(r, BOM_DETAIL_COL_MAP["parent_sku"]))
                    comp_sku = to_str(get_field(r, BOM_DETAIL_COL_MAP["component_sku"]))
                    if not parent_sku or not comp_sku or comp_sku not in db_skus:
                        continue
                    hdr_id = bom_hdr_map.get(parent_sku)
                    if not hdr_id:
                        continue
                    row_id = to_int(get_field(r, BOM_DETAIL_COL_MAP["id"]))
                    bom_dtls_to_add.append(
                        BOMDetail(
                            id=row_id,
                            bom_header_id=hdr_id,
                            component_sku=comp_sku,
                            quantity_standard=to_int(get_field(r, BOM_DETAIL_COL_MAP["quantity_standard"])) or 1,
                            is_not_primary_child=to_bool(get_field(r, BOM_DETAIL_COL_MAP["is_not_primary_child"])),
                        )
                    )
                db.add_all(bom_dtls_to_add)
                db.flush()
                print(f"    Saved {len(bom_dtls_to_add)} BOM details")

        # 4. Process Marketplace BOM Headers & Details
        if "bom_headers_marketplace" in loaded_data and "bom_details_marketplace" in loaded_data:
            print("  Processing warehouse.bom_headers_marketplace & bom_details_marketplace ...")
            bhm_rows, header_id_map = build_marketplace_headers_and_id_map(loaded_data["bom_headers_marketplace"])
            active_header_ids = {h["shopee_id"] for h in bhm_rows}

            if args.seed:
                print("  Wiping warehouse.bom_details_marketplace & bom_headers_marketplace ...")
                db.execute(text("DELETE FROM warehouse.bom_details_marketplace"))
                db.execute(text("DELETE FROM warehouse.bom_headers_marketplace"))
                db.flush()

                print(f"    Inserting {len(bhm_rows)} headers into warehouse.bom_headers_marketplace ...")
                for h in bhm_rows:
                    db.add(BOMHeaderMarketplace(**h))
                db.flush()
                print(f"    Saved {len(bhm_rows)} marketplace headers")
            else:
                print(f"    Upserting {len(bhm_rows)} headers into warehouse.bom_headers_marketplace ...")
                for start in range(0, len(bhm_rows), 200):
                    chunk = bhm_rows[start : start + 200]
                    stmt = pg_insert(BOMHeaderMarketplace).values(chunk)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["shopee_id"],
                        set_={
                            "item_name": stmt.excluded.item_name,
                            "model_name": stmt.excluded.model_name,
                            "quantity_standard": stmt.excluded.quantity_standard,
                            "marketplace": stmt.excluded.marketplace,
                            "created_date": stmt.excluded.created_date,
                        },
                    )
                    db.execute(stmt)
                db.flush()
                print(f"    Upserted {len(bhm_rows)} marketplace headers")

                # In update mode, wipe only existing details for the headers present in this dataset
                if active_header_ids:
                    db.execute(
                        text("DELETE FROM warehouse.bom_details_marketplace WHERE shopee_id = ANY(:sids)"),
                        {"sids": list(active_header_ids)},
                    )
                    db.flush()

            # Insert details
            db_skus = set(db.execute(text("SELECT sku FROM warehouse.items")).scalars().all())
            dtl_inserted = 0
            dtl_skipped = 0
            for idx, r in enumerate(loaded_data["bom_details_marketplace"], start=1):
                raw_id = to_int(get_field(r, BOM_DETAIL_MP_COL_MAP["shopee_id"]))
                comp_sku = to_str(get_field(r, BOM_DETAIL_MP_COL_MAP["component_sku"]))
                if raw_id is None or comp_sku is None or comp_sku not in db_skus:
                    dtl_skipped += 1
                    continue
                shopee_id = header_id_map.get(raw_id, raw_id)
                if shopee_id not in active_header_ids:
                    dtl_skipped += 1
                    continue
                row_id = to_int(get_field(r, BOM_DETAIL_MP_COL_MAP["id"])) or idx
                db.add(
                    BOMDetailMarketplace(
                        id=row_id,
                        shopee_id=shopee_id,
                        component_sku=comp_sku,
                        quantity_standard=to_int(get_field(r, BOM_DETAIL_MP_COL_MAP["quantity_standard"])) or 1,
                        is_not_primary_child=to_bool(get_field(r, BOM_DETAIL_MP_COL_MAP["is_not_primary_child"])),
                        created_date=parse_date(get_field(r, BOM_DETAIL_MP_COL_MAP["created_date"])),
                    )
                )
                dtl_inserted += 1
            db.flush()
            print(f"    Saved {dtl_inserted} marketplace details" + (f" ({dtl_skipped} skipped without valid header or SKU)" if dtl_skipped else ""))

        # 5. Process Shopee Items
        if "shopee_items" in loaded_data:
            print("  Processing warehouse.shopee_items ...")
            if args.seed or target_table in ("shopee_items", "all"):
                db.execute(text("DELETE FROM warehouse.shopee_items"))
                db.flush()
            db_skus = set(db.execute(text("SELECT sku FROM warehouse.items")).scalars().all())
            shopee_to_add = []
            for r in loaded_data["shopee_items"]:
                sku = to_str(get_field(r, SHOPEE_ITEM_COL_MAP["sku"]))
                if sku and sku not in db_skus:
                    if sku not in ("(discontinued)", "nan"):
                        print(f"    Warning: ShopeeItem SKU '{sku}' not in warehouse.items, setting to None")
                    sku = None
                shopee_to_add.append(
                    ShopeeItem(
                        item_id=to_str(get_field(r, SHOPEE_ITEM_COL_MAP["item_id"])),
                        item_name=to_str(get_field(r, SHOPEE_ITEM_COL_MAP["item_name"])),
                        model_id=to_str(get_field(r, SHOPEE_ITEM_COL_MAP["model_id"])),
                        model_name=to_str(get_field(r, SHOPEE_ITEM_COL_MAP["model_name"])),
                        has_variant=to_bool(get_field(r, SHOPEE_ITEM_COL_MAP["has_variant"])),
                        sku=sku,
                        sell_price_factor=to_int(get_field(r, SHOPEE_ITEM_COL_MAP["sell_price_factor"])),
                        created_at=parse_date(get_field(r, SHOPEE_ITEM_COL_MAP["created_at"])),
                        factor_x=to_float(get_field(r, SHOPEE_ITEM_COL_MAP["factor_x"])),
                        factor_plus=to_float(get_field(r, SHOPEE_ITEM_COL_MAP["factor_plus"])),
                    )
                )
            db.add_all(shopee_to_add)
            db.flush()
            print(f"    Saved {len(shopee_to_add)} Shopee items")

        db.commit()
        print("\n" + "=" * 60)
        print(" SUCCESS: Database operation completed and committed!")
        print("=" * 60)
        return 0

    except Exception as exc:
        db.rollback()
        print(f"\nERROR: Operation failed — transaction rolled back: {exc}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
