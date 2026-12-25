"""Editing an item's label fields in the console (IMPLEMENTATION_PLAN T22.4, P-312;
LABEL_PRINTING_DELTA D7, D16, D20, D21, D23).

Order Checker runs alongside the ERP: the workbook import stays the source of the item master.
A field saved here becomes **owned by the console** for that item (its name goes into
``warehouse.items.console_fields``): the import keeps its value and reports what it would have
changed (``console_owned_kept``). Handing a field back removes the name; the value stays until
the next import overwrites it. Edit only: new SKUs come through the import (D23). Audited.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select

from ..exceptions import DomainException
from ..models import WarehouseItem
from . import queries
from .queries.engine import get_db

logger = logging.getLogger("backend.services.item_edit")

# D20: the fields the labels print. Not `note` (a general ERP field, not the label's note),
# prices or dimensions.
EDITABLE_FIELDS = (
    "desc_label",
    "item_name",
    "uom",
    "category",
    "qty_per_pack",
    "qty_per_box",
    "whole_uom",
    "whole_deno",
)
# D41: exists only here, not in the workbook, so there is nothing to own or hand back.
CONSOLE_ONLY_FIELDS = ("label_note",)
DETAIL_FIELDS = ("sku", *EDITABLE_FIELDS, *CONSOLE_ONLY_FIELDS)


def _not_found(sku: str) -> DomainException:
    return DomainException(
        status_code=404,
        detail=f"No item with SKU '{sku}'",
        code="item_not_found",
        params={"sku": sku},
    )


def _find(db, sku: str) -> WarehouseItem:
    item = (
        db.execute(select(WarehouseItem).where(func.lower(WarehouseItem.sku) == sku.casefold()))
        .scalars()
        .first()
    )
    if item is None:
        raise _not_found(sku)
    return item


def _detail(item: WarehouseItem) -> dict[str, Any]:
    out = {f: getattr(item, f) for f in DETAIL_FIELDS}
    out["console_fields"] = sorted(item.console_fields or [])
    out["location"] = item.location
    return out


def _audit(actor: str, action: str, sku: str, inputs: dict[str, Any]) -> None:
    try:
        queries.record_audit(actor, action, target=sku, inputs=inputs, ok=True, result="saved")
    except Exception:  # the edit is saved; an audit failure is logged, not shown
        logger.exception("audit_write_failed")


def get(sku: str) -> dict[str, Any]:
    with get_db() as db:
        return _detail(_find(db, sku))


def edit(sku: str, changes: dict[str, Any], actor: str) -> dict[str, Any]:
    """Save ``changes`` and own those the import also writes (:data:`EDITABLE_FIELDS`)."""
    unknown = sorted(set(changes) - set(EDITABLE_FIELDS) - set(CONSOLE_ONLY_FIELDS))
    if unknown:
        raise DomainException(
            status_code=400,
            detail=f"Not editable here: {', '.join(unknown)}",
            code="item_field_not_editable",
            params={"fields": ", ".join(unknown)},
        )
    with get_db() as db:
        item = _find(db, sku)
        before = {f: getattr(item, f) for f in changes}
        for name, value in changes.items():
            setattr(item, name, value)
        owned = set(changes) - set(CONSOLE_ONLY_FIELDS)
        item.console_fields = sorted(set(item.console_fields or []) | owned)
        db.commit()
        db.refresh(item)
        detail = _detail(item)
    if changes:
        _audit(actor, "item.edit", detail["sku"], {"before": before, "after": changes})
    return detail


def release(sku: str, field: str, actor: str) -> dict[str, Any]:
    """Hand ``field`` back to the import; idempotent."""
    if field not in EDITABLE_FIELDS:
        raise DomainException(
            status_code=400,
            detail=f"Not editable here: {field}",
            code="item_field_not_editable",
            params={"fields": field},
        )
    with get_db() as db:
        item = _find(db, sku)
        owned = set(item.console_fields or [])
        was_owned = field in owned
        item.console_fields = sorted(owned - {field})
        db.commit()
        db.refresh(item)
        detail = _detail(item)
    if was_owned:
        _audit(actor, "item.console_field.release", detail["sku"], {"field": field})
    return detail
