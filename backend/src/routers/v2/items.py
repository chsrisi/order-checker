"""v2-only: what an item is made of (IMPLEMENTATION_PLAN T13.3, P-81), for the Finder tray of an
assembled item. ``/v2/items/find`` shares the v1 handler, so this is a route of its own rather
than a new field there."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from ...dependencies import get_current_user
from ...exceptions import DomainException
from ...models import ItemPartResponse, ItemPartsResponse, User
from ...services.order_payload import item_parts
from ...services.queries.engine import get_db
from . import GATE_RESPONSES, require_client_version

router = APIRouter(
    prefix="/v2/items",
    tags=["v2 · items"],
    dependencies=[Depends(require_client_version)],
)


@router.get(
    "/{sku}/parts",
    response_model=ItemPartsResponse,
    summary="An item's parts",
    description=(
        "The item's standard BOM expanded down to parts, as an order line by that SKU would "
        "be, with the quantity in one of the item. A plain item answers `assembled: false` and "
        "no parts. The SKU must match exactly (take it from a find result); barcodes are not "
        "resolved here."
    ),
    responses={**GATE_RESPONSES, 404: {"description": "Unknown SKU (`item_not_found`)"}},
)
def get_item_parts(
    sku: Annotated[str, Path(min_length=1, max_length=200)],
    current_user: User = Depends(get_current_user),
):
    with get_db() as db:
        found = item_parts(db, sku)
    if found is None:
        raise DomainException(404, f"Item '{sku}' not found", "item_not_found", {"sku": sku})
    assembled, parts = found
    return ItemPartsResponse(
        sku=sku,
        assembled=assembled,
        parts=[ItemPartResponse(sku=s, item_name=n, quantity=q) for s, n, q in parts],
    )
