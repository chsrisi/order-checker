"""Order and pick payloads for the API and the WebSocket frames (IMPLEMENTATION_PLAN T4.5).

The orders resolve through the catalog (``queries/catalog.py``): ``build_order_responses``
loads it once for all the orders it is given, so the number of queries does not grow with them.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..domain import order_times
from ..models import (
    MarketplaceOrder,
    PickItemEntry,
    PickItemEntryResponse,
    ShopeeOrderInfoResponse,
    ShopeeOrderItemBOMResponse,
    ShopeeOrderRecipientResponse,
    ShopeeOrderResponse,
)
from .queries.catalog import Catalog, load_for_orders, order_leaves
from .queries.warehouse import item_names_for


def components(order: MarketplaceOrder, catalog: Catalog) -> list[ShopeeOrderItemBOMResponse]:
    """An order's ``item_list``: its parts (``catalog.order_leaves``)."""
    return [
        ShopeeOrderItemBOMResponse(
            component_sku=sku, component_name=name, quantity=qty, location=location
        )
        for sku, name, location, qty in order_leaves(order, catalog)
    ]


def build_order_responses(db: Session, orders: list[MarketplaceOrder]) -> list[ShopeeOrderResponse]:
    catalog = load_for_orders(db, orders)

    responses = []
    for order in orders:
        infos = sorted(order.info or [], key=lambda i: i.id)
        responses.append(
            ShopeeOrderResponse(
                order_sn=order.order_sn,
                platform=order.platform,
                delivery_option=order.delivery_option,
                split_up=order.split_up,
                status=order.status,
                ship_by=order.ship_by,
                owner_user=order.owner_user,
                shipping_carrier=order.shipping_carrier,
                done=order.done,
                done_at=order.done_at,
                marketplace_created_at=order.marketplace_created_at,
                paid_at=order.paid_at,
                first_seen_at=order.first_seen_at,
                ready_at=order.ready_at,
                after_cutoff=order_times.after_cutoff(order_times.shown_time(order)),
                info=[ShopeeOrderInfoResponse.model_validate(i) for i in infos],
                recipient_address=(
                    ShopeeOrderRecipientResponse.model_validate(order.recipient_address)
                    if order.recipient_address
                    else None
                ),
                item_list=components(order, catalog),
            )
        )
    return responses


def pick_entry_responses(entries: list[PickItemEntry]) -> list[PickItemEntryResponse]:
    """Order picks as the ``pick_item_entries_update`` frame and ``GET /admin/orders/{sn}/picks``
    send them, with item names (one query for all of them)."""
    names = item_names_for(e.sku for e in entries)
    return [
        PickItemEntryResponse(
            id=entry.id,
            sku=entry.sku or "",
            qty=entry.qty or 0,
            order_sn=entry.order_sn,
            timestamp=entry.timestamp,
            owner_user=entry.owner_user,  # ty: ignore[invalid-argument-type]  # NOT_TASK: only task picks have no owner (ck_pick_item_entries_owner)
            item_name=names.get(entry.sku or ""),
        )
        for entry in entries
    ]
