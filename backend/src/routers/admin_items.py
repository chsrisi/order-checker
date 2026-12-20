"""Editing an item's label fields (IMPLEMENTATION_PLAN T22.4, P-311, P-312): admins and devs
(``warehouse.import``, which governs the item data). Edit only (LABEL_PRINTING_DELTA D23)."""

from typing import Literal

from fastapi import APIRouter, Depends, Path

from ..models import ItemDetail, ItemEdit, User
from ..permissions import Perm
from ..services import item_edit_service
from ..services.auth_service import require

items_router = APIRouter(prefix="/items", tags=["items"])

_edit = require(Perm.WAREHOUSE_IMPORT)
SKU = Path(min_length=1, max_length=64)
EditableField = Literal[
    "desc_label",
    "item_name",
    "uom",
    "category",
    "qty_per_pack",
    "qty_per_box",
    "whole_uom",
    "whole_deno",
]


@items_router.get(
    "/{sku}",
    response_model=ItemDetail,
    summary="An item's label fields",
    description="Exact SKU, case ignored. 404 `item_not_found`.",
)
def get_item(sku: str = SKU, current_user: User = Depends(_edit)):
    return item_edit_service.get(sku)


@items_router.patch(
    "/{sku}",
    response_model=ItemDetail,
    summary="Edit an item's label fields",
    description="Saves the fields sent (null clears one) and makes them owned by the console: the "
    "workbook import keeps them and reports `console_owned_kept`. Audited `item.edit` with before "
    "and after. 404 `item_not_found`.",
)
def edit_item(body: ItemEdit, sku: str = SKU, current_user: User = Depends(_edit)):
    changes = body.model_dump(include=body.model_fields_set)
    return item_edit_service.edit(sku, changes, current_user.username)


@items_router.delete(
    "/{sku}/console-fields/{field}",
    response_model=ItemDetail,
    summary="Hand a field back to the import",
    description="The next import overwrites it again; the value stays until then. Idempotent. "
    "Audited `item.console_field.release`. 404 `item_not_found`.",
)
def release_item_field(field: EditableField, sku: str = SKU, current_user: User = Depends(_edit)):
    return item_edit_service.release(sku, field, current_user.username)
