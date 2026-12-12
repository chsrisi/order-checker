import logging
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from ...models import (
    SOURCE_SHOPEE,
    BOMHeader,
    BOMDetail,
    ListingBOM,
    ListingBOMPart,
    WarehouseItem,
)
from .engine import get_db

logger = logging.getLogger("backend.services.queries.bom")


def get_standard_bom_node_internal(
    sku: str,
    qty: int,
    is_not_primary_child: Optional[bool],
    db: Session,
    visited: Optional[set] = None,
) -> dict:
    if visited is None:
        visited = set()

    item = db.execute(select(WarehouseItem).filter(WarehouseItem.sku == sku)).scalar_one_or_none()
    name = (item.item_name if item else None) or sku

    node = {
        "sku": sku,
        "name": name,
        "quantity": qty,
        "is_not_primary_child": is_not_primary_child or False,
        "type": "standard",
        "children": [],
    }

    if sku in visited:
        return node

    new_visited = visited | {sku}

    hdr = db.execute(select(BOMHeader).filter(BOMHeader.sku == sku)).scalar_one_or_none()
    if hdr:
        details = (
            db.execute(select(BOMDetail).filter(BOMDetail.bom_header_id == hdr.id)).scalars().all()
        )
        for detail in details:
            child_node = get_standard_bom_node_internal(
                detail.component_sku,
                detail.quantity_standard * qty,
                detail.is_not_primary_child,
                db,
                new_visited,
            )
            node["children"].append(child_node)

    return node


def get_bom_headers() -> List[dict]:
    """Standard BOM roots with their item name and note, in one query (T5.4)."""
    with get_db() as db:
        rows = db.execute(
            select(BOMHeader.id, BOMHeader.sku, WarehouseItem.item_name, WarehouseItem.note)
            .outerjoin(WarehouseItem, WarehouseItem.sku == BOMHeader.sku)
            .order_by(BOMHeader.id)
        ).all()
        return [
            {"id": id_, "sku": sku, "item_name": name, "note": note}
            for id_, sku, name, note in rows
        ]


def get_marketplace_bom_headers() -> List[dict]:
    with get_db() as db:
        headers = (
            db.execute(select(ListingBOM).filter(ListingBOM.source == SOURCE_SHOPEE))
            .scalars()
            .all()
        )
        return [
            {
                "shopee_id": h.listing_id,
                "item_name": h.item_name,
                "quantity_standard": h.quantity_standard,
            }
            for h in headers
        ]


def get_standard_bom_node(sku: str, qty: int, is_not_primary_child: Optional[bool] = None) -> dict:
    with get_db() as db:
        return get_standard_bom_node_internal(sku, qty, is_not_primary_child, db)


def get_marketplace_bom_node(listing_id: str, qty: int = 1) -> Optional[dict]:
    with get_db() as db:
        hdr = db.execute(
            select(ListingBOM).filter(
                ListingBOM.source == SOURCE_SHOPEE, ListingBOM.listing_id == listing_id
            )
        ).scalar_one_or_none()
        if not hdr:
            return None

        mult_qty = qty * (hdr.quantity_standard or 1)
        name = hdr.item_name or f"Marketplace Item {listing_id}"
        node = {
            "sku": f"MP:{listing_id}",
            "name": name,
            "quantity": mult_qty,
            "type": "marketplace",
            "children": [],
        }

        details = (
            db.execute(
                select(ListingBOMPart).filter(
                    ListingBOMPart.source == SOURCE_SHOPEE,
                    ListingBOMPart.listing_id == listing_id,
                )
            )
            .scalars()
            .all()
        )
        for detail in details:
            child_node = get_standard_bom_node_internal(
                detail.component_sku,
                (detail.quantity_standard or 1) * mult_qty,
                detail.is_not_primary_child,
                db,
            )
            node["children"].append(child_node)

        return node
