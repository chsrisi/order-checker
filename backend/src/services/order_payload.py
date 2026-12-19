"""Batched order payloads (IMPLEMENTATION_PLAN T4.5, F-H2).

``build_order_responses`` turns a list of loaded ``MarketplaceOrder`` rows into API/WS payloads
with a bounded number of queries: marketplace BOMs (2), standard BOMs (2 per BOM depth
level), and warehouse items with their bins (2), independent of the number of orders.

The expansion matches the previous per-order implementation exactly:

* a sold item resolves to its marketplace BOM (by ``model_id`` or ``item_id``), else to the
  standard BOM of its SKU, else to the warehouse item itself
* BOM trees are flattened to leaves; a cycle or an empty BOM makes the node a leaf
* components are summed per ``(sku, name, location)`` in first-seen order

One deliberate change since: a line that resolves to no catalog item is named after the listing
*and its variant* (``_listing_name``), so variants of one listing no longer merge.

``_Catalog.expand_line`` is the one standard-BOM expansion of a line, shared by orders and
tasks (``expand_lines``, V2_TASKS_DELTA R1.4, P-28). A BOM generalization plugs in there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from . import order_times
from .queries.warehouse import item_names_for
from ..models import (
    BOMDetail,
    ListingBOMPart,
    BOMHeader,
    ListingBOM,
    MarketplaceOrder,
    PickItemEntry,
    PickItemEntryResponse,
    ShopeeOrderInfoResponse,
    ShopeeOrderItemBOMResponse,
    ShopeeOrderRecipientResponse,
    ShopeeOrderResponse,
    WarehouseItem,
)

Leaf = tuple[str, str, int, Optional[str]]  # sku, name, quantity, location

ListingKey = tuple[str, str]  # source, listing id


def listing_key(source: str, line) -> Optional[ListingKey]:
    """What a sold line's BOM is stored under: its variant, or the listing without variants."""
    listing_id = line.model_id or line.item_id
    return (source, listing_id) if listing_id else None


class _Catalog:
    """Per-request cache of BOMs and warehouse items."""

    def __init__(self, db: Session):
        self.db = db
        self.items: dict[str, Optional[WarehouseItem]] = {}
        # sku -> [(component_sku, quantity_standard)], [] for an empty BOM, None for no BOM
        self.standard: dict[str, Optional[list[tuple[str, int]]]] = {}
        # (source, listing id) -> (name, multiplier, [(component_sku, qty)]), None for no BOM
        self.marketplace: dict[ListingKey, Optional[tuple[str, int, list[tuple[str, int]]]]] = {}

    def load_marketplace(self, keys: Iterable[ListingKey | None]) -> None:
        missing = {k for k in keys if k and k not in self.marketplace}
        if not missing:
            return
        headers = self.db.execute(
            select(ListingBOM).filter(tuple_(ListingBOM.source, ListingBOM.listing_id).in_(missing))
        ).scalars()
        found: dict[ListingKey, tuple[str, int, list[tuple[str, int]]]] = {
            (h.source, h.listing_id): (
                h.item_name or f"Marketplace Item {h.listing_id}",
                h.quantity_standard or 1,
                [],
            )
            for h in headers
        }
        if found:
            details = self.db.execute(
                select(ListingBOMPart)
                .filter(tuple_(ListingBOMPart.source, ListingBOMPart.listing_id).in_(list(found)))
                .order_by(ListingBOMPart.id)
            ).scalars()
            for d in details:
                found[(d.source, d.listing_id)][2].append(
                    (d.component_sku, d.quantity_standard or 1)
                )
        for key in missing:
            self.marketplace[key] = found.get(key)

    def load_standard_closure(self, skus: Iterable[str]) -> None:
        """Load standard BOMs for ``skus`` and, level by level, for all their components."""
        frontier = {s for s in skus if s and s not in self.standard}
        while frontier:
            headers = {
                h.id: h.sku
                for h in self.db.execute(
                    select(BOMHeader).filter(BOMHeader.sku.in_(frontier))
                ).scalars()
            }
            found: dict[str, list[tuple[str, int]]] = {sku: [] for sku in headers.values()}
            if headers:
                details = self.db.execute(
                    select(BOMDetail)
                    .filter(BOMDetail.bom_header_id.in_(list(headers)))
                    .order_by(BOMDetail.id)
                ).scalars()
                for d in details:
                    found[headers[d.bom_header_id]].append((d.component_sku, d.quantity_standard))
            for sku in frontier:
                self.standard[sku] = found.get(sku)
            frontier = {
                child
                for children in found.values()
                for child, _ in children
                if child not in self.standard
            }

    def load_items(self, skus: Iterable[str]) -> None:
        missing = {s for s in skus if s and s not in self.items}
        if not missing:
            return
        # WarehouseItem.stocks is lazy="selectin": one extra query for all bins.
        rows = self.db.execute(select(WarehouseItem).filter(WarehouseItem.sku.in_(missing)))
        found = {i.sku: i for i in rows.scalars()}
        for sku in missing:
            self.items[sku] = found.get(sku)

    def all_standard_skus(self) -> set[str]:
        skus = set(self.standard)
        for children in self.standard.values():
            skus.update(child for child, _ in children or [])
        return skus

    # ------------------------------------------------------------------ expansion
    def _item_location(self, sku: str) -> Optional[str]:
        item = self.items.get(sku)
        return item.location if item else None

    def standard_leaves(self, sku: str, qty: int, visited: frozenset = frozenset()) -> list[Leaf]:
        children = self.standard.get(sku)
        if sku in visited or not children:
            item = self.items.get(sku)
            name = (item.item_name if item else None) or sku
            return [(sku, name, qty, self._item_location(sku))]
        leaves: list[Leaf] = []
        for child, quantity_standard in children:
            leaves.extend(self.standard_leaves(child, quantity_standard * qty, visited | {sku}))
        return leaves

    def expand_line(self, sku: str, qty: int, fallback_name: Optional[str] = None) -> list[Leaf]:
        """A line by internal SKU: its standard BOM's leaves, else the SKU itself."""
        if sku and self.standard.get(sku) is not None:
            return self.standard_leaves(sku, qty)
        item = self.items.get(sku)
        name = (item.item_name if item else None) or fallback_name or sku
        return [(sku, name, qty, self._item_location(sku))]

    def marketplace_leaves(self, key: ListingKey, qty: int) -> Optional[list[Leaf]]:
        bom = self.marketplace.get(key)
        if bom is None:
            return None
        name, multiplier, children = bom
        total = qty * multiplier
        if not children:
            mp_sku = f"MP:{key[1]}"
            return [(mp_sku, name, total, None)]
        leaves: list[Leaf] = []
        for child, quantity in children:
            leaves.extend(self.standard_leaves(child, quantity * total))
        return leaves


def _listing_name(raw) -> Optional[str]:
    """The Shopee name of a line that resolves to no catalog item: the listing name plus the
    variant, so two variants of one listing stay two lines (BOM_RESOLUTION_TEST_REVIEW Q6)."""
    if raw.item_name and raw.model_name:
        return f"{raw.item_name} · {raw.model_name}"
    return raw.item_name or raw.model_name


def _components(order: MarketplaceOrder, catalog: _Catalog) -> list[ShopeeOrderItemBOMResponse]:
    totals: dict[tuple[str, str, Optional[str]], int] = {}
    for raw in order.item_list or []:
        sku = raw.model_sku or raw.item_sku or ""
        listing = listing_key(order.source, raw)
        qty = raw.model_quantity_purchased or 1
        leaves = catalog.marketplace_leaves(listing, qty) if listing else None
        if leaves is None:
            leaves = catalog.expand_line(sku, qty, _listing_name(raw))
        for leaf_sku, name, quantity, location in leaves:
            key = (leaf_sku, name, location)
            totals[key] = totals.get(key, 0) + quantity
    return [
        ShopeeOrderItemBOMResponse(
            component_sku=sku, component_name=name, quantity=qty, location=location
        )
        for (sku, name, location), qty in totals.items()
    ]


def expand_lines(db: Session, lines: Iterable[tuple[str, int]]) -> list[tuple[str, int]]:
    """Leaf SKUs and quantities of internal-SKU lines, summed per SKU in first-seen order.
    The same expansion as an order line without a marketplace BOM (P-28)."""
    lines = list(lines)
    catalog = _Catalog(db)
    catalog.load_standard_closure(sku for sku, _ in lines)
    totals: dict[str, int] = {}
    for sku, qty in lines:
        for leaf_sku, _, quantity, _ in catalog.expand_line(sku, qty):
            totals[leaf_sku] = totals.get(leaf_sku, 0) + quantity
    return list(totals.items())


def item_parts(
    db: Session, sku: str
) -> Optional[tuple[bool, list[tuple[str, Optional[str], int]]]]:
    """T13.3 (P-81): what one item is made of, by the standard BOM down to parts, like an order
    line by that SKU. ``(assembled, [(part_sku, name, quantity)])``; a plain item (no BOM, or a
    BOM without details) is ``(False, [])``. None for an unknown SKU (exact match)."""
    if db.get(WarehouseItem, sku) is None:
        return None
    catalog = _Catalog(db)
    catalog.load_standard_closure([sku])
    if not catalog.standard.get(sku):
        return False, []
    catalog.load_items(catalog.all_standard_skus())
    totals: dict[str, int] = {}
    for leaf_sku, _, quantity, _ in catalog.standard_leaves(sku, 1):
        totals[leaf_sku] = totals.get(leaf_sku, 0) + quantity
    names = {s: (it.item_name if (it := catalog.items.get(s)) else None) for s in totals}
    return True, [(s, names[s], q) for s, q in totals.items()]


def build_order_responses(db: Session, orders: list[MarketplaceOrder]) -> list[ShopeeOrderResponse]:
    catalog = _Catalog(db)
    raws = [raw for order in orders for raw in order.item_list or []]
    catalog.load_marketplace(
        listing_key(order.source, raw) for order in orders for raw in order.item_list or []
    )
    mp_children = [c for bom in catalog.marketplace.values() if bom for c, _ in bom[2]]
    raw_skus = [raw.model_sku or raw.item_sku or "" for raw in raws]
    catalog.load_standard_closure([*mp_children, *raw_skus])
    catalog.load_items([*catalog.all_standard_skus(), *raw_skus])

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
                item_list=_components(order, catalog),
            )
        )
    return responses


@dataclass(frozen=True)
class UnmappedLine:
    """An order line that resolves to no item (T18.8, CATALOG_DATA_DISCUSSION revision 2): no
    listing BOM for it, and its SKU is neither an item nor a standard BOM. It shows by its
    listing name and can't be picked."""

    order_sn: str
    platform: str
    listing_id: Optional[str]
    sku: Optional[str]
    name: Optional[str]
    quantity: int


def unmapped_lines(db: Session, orders: list[MarketplaceOrder]) -> list[UnmappedLine]:
    catalog = _Catalog(db)
    pairs = [(order, raw) for order in orders for raw in order.item_list or []]
    catalog.load_marketplace(listing_key(order.source, raw) for order, raw in pairs)
    skus = [raw.model_sku or raw.item_sku or "" for _, raw in pairs]
    catalog.load_standard_closure(skus)
    catalog.load_items(skus)
    found = []
    for (order, raw), sku in zip(pairs, skus):
        key = listing_key(order.source, raw)
        bom = catalog.marketplace.get(key) if key is not None else None
        if bom is not None and bom[2]:  # a listing BOM without parts resolves to nothing
            continue
        if sku and (catalog.items.get(sku) is not None or catalog.standard.get(sku) is not None):
            continue
        found.append(
            UnmappedLine(
                order_sn=order.order_sn,
                platform=order.platform,
                listing_id=key[1] if key else None,
                sku=sku or None,
                name=_listing_name(raw),
                quantity=raw.model_quantity_purchased or 1,
            )
        )
    return found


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
