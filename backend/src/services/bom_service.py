import logging
from typing import Optional

from ..exceptions import DomainException
from ..models import ItemPartResponse, ItemPartsResponse
from . import queries
from .order_payload import item_parts as expand_item_parts
from .queries.engine import get_db

logger = logging.getLogger("backend.services.bom")


def get_standard_bom_node(
    sku: str,
    qty: int,
    is_not_primary_child: Optional[bool] = None,
) -> dict:
    return queries.get_standard_bom_node(sku, qty, is_not_primary_child)


def get_marketplace_bom_node(listing_id: str, qty: int = 1) -> Optional[dict]:
    return queries.get_marketplace_bom_node(listing_id, qty)


def item_parts(sku: str) -> ItemPartsResponse:
    """An item's standard BOM expanded to parts (``/v2/items/{sku}/parts``, T13.3)."""
    with get_db() as db:
        found = expand_item_parts(db, sku)
    if found is None:
        raise DomainException(404, f"Item '{sku}' not found", "item_not_found", {"sku": sku})
    assembled, parts = found
    return ItemPartsResponse(
        sku=sku,
        assembled=assembled,
        parts=[ItemPartResponse(sku=s, item_name=n, quantity=q) for s, n, q in parts],
    )
