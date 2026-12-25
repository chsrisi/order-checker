import logging
import re
from typing import List, Optional
from sqlalchemy import func, select
from ...models import Stock, WarehouseItem
from .engine import get_db

logger = logging.getLogger("backend.services.queries.warehouse")


def _first_token(barcode: str) -> Optional[str]:
    lines = [l.strip() for l in barcode.splitlines() if l.strip()]
    if not lines:
        return None
    tokens = lines[0].split()
    return tokens[0] if tokens else None


def _sku_candidate(token: str) -> Optional[str]:
    parts = token.split("*", 1)
    candidate = parts[0]
    return candidate if re.fullmatch(r"[a-zA-Z]\d{2}_\d{3}", candidate) else None


def _supplier_barcode(token: str) -> str:
    # Check for new format: {alphanum:"prefix"}:[original hypen part]:{alphanum:"suffix"}
    match = re.fullmatch(r"[a-zA-Z0-9]+:(.+):[a-zA-Z0-9]+", token)
    target = match.group(1) if match else token

    if re.fullmatch(r"[a-zA-Z0-9]+-[a-zA-Z0-9]+-[a-zA-Z0-9]+-[a-zA-Z0-9]+", target):
        return target
    parts = target.split("-")
    if len(parts) == 3:
        return f"{parts[1]}-{parts[2]}"
    if len(parts) == 2:
        return parts[1]
    return target


def _equals_ci(column, value: str):
    """Case-insensitive *exact* match. ``ilike`` would treat ``%`` and ``_`` in scanned
    input as wildcards (``A01_001`` would also match ``A01X001``), F-H3."""
    return func.lower(column) == value.lower()


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def resolve_barcode_to_item(barcode: str) -> Optional[WarehouseItem]:
    token = _first_token(barcode)
    if not token:
        return None
    with get_db() as db:
        sku_candidate = _sku_candidate(token)
        if sku_candidate:
            item = (
                db.execute(
                    select(WarehouseItem).filter(_equals_ci(WarehouseItem.sku, sku_candidate))
                )
                .scalars()
                .first()
            )
            if item:
                return item
        supplier_barcode = _supplier_barcode(token)
        item = (
            db.execute(
                select(WarehouseItem).filter(
                    _equals_ci(WarehouseItem.supplier_barcode, supplier_barcode)
                )
            )
            .scalars()
            .first()
        )
        if item:
            return item
        return (
            db.execute(select(WarehouseItem).filter(_equals_ci(WarehouseItem.sku, token)))
            .scalars()
            .first()
        )


def item_names_for(skus) -> dict[str, Optional[str]]:
    """Item names for stored (already resolved) SKUs in one query (T4.5). SKUs that do not
    match exactly fall back to the barcode pipeline, as the per-entry lookup used to."""
    wanted = {s for s in skus if s}
    if not wanted:
        return {}
    with get_db() as db:
        rows = db.execute(
            select(WarehouseItem.sku, WarehouseItem.item_name).filter(WarehouseItem.sku.in_(wanted))
        ).all()
    names: dict[str, Optional[str]] = {sku: name for sku, name in rows}
    for sku in wanted - names.keys():
        item = resolve_barcode_to_item(sku)
        names[sku] = item.item_name if item else None
    return names


def find_warehouse_items(query_str: str) -> List[WarehouseItem]:
    resolved = resolve_barcode_to_item(query_str)
    if resolved:
        return [resolved]

    with get_db() as db:
        search = f"%{_escape_like(query_str)}%"
        return list(
            db.execute(
                select(WarehouseItem)
                .filter(
                    WarehouseItem.sku.ilike(search, escape="\\")
                    | WarehouseItem.item_name.ilike(search, escape="\\")
                )
                .limit(50)
            )
            .scalars()
            .all()
        )


# Label fields of an item (IMPLEMENTATION_PLAN T22.3, LABEL_PRINTING_DELTA D20).
LABEL_ITEM_COLUMNS = (
    "sku",
    "item_name",
    "desc_label",
    "uom",
    "category",
    "qty_per_box",
    "qty_per_pack",
    "whole_uom",
    "whole_deno",
    "label_note",
)


def label_items(skus) -> dict[str, dict]:
    """The label fields of the items with these SKUs (exact, case ignored), keyed by the
    requested spelling; ``location`` is the item's stored locations joined with ", "."""
    wanted = {s for s in skus if s}
    if not wanted:
        return {}
    by_key = {s.casefold(): s for s in wanted}
    with get_db() as db:
        items = (
            db.execute(
                select(WarehouseItem).filter(func.lower(WarehouseItem.sku).in_(list(by_key)))
            )
            .scalars()
            .all()
        )
        out: dict[str, dict] = {}
        for item in items:
            row = {c: getattr(item, c) for c in LABEL_ITEM_COLUMNS}
            row["location"] = item.location
            out[by_key[item.sku.casefold()]] = row
        return out


def stock_locations() -> list[tuple[str, int]]:
    """Every stored location with the number of SKUs there, in location order (D13)."""
    with get_db() as db:
        rows = db.execute(
            select(Stock.location, func.count(func.distinct(Stock.sku)))
            .filter(Stock.location.is_not(None), func.trim(Stock.location) != "")
            .group_by(Stock.location)
            .order_by(Stock.location)
        ).all()
    return [(loc, count) for loc, count in rows if loc is not None]
