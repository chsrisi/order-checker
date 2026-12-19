"""Pick entries on top of the inventory engine (T4.2 unit of work, T4.3 allocations).

Every public function is one transaction: it commits once at the end or changes nothing.
Lock order: the order, the pick entry, its allocations, then stock rows (see queries/stocks.py).

A pick goes straight into an order and unassign returns its stock (``pick_for_order``,
``unassign_from_order``); an order has one line per SKU (``uq_pick_item_entries_order_sku``).
v1's pool of picks without an order, and the queries for it, left in 2.0.0 (T21.1, T21.3).

Task picks (``task_line_id`` set, queries/tasks.py) share the table and the stock engine but
none of these paths: every query here filters them out (``NOT_TASK``), so they are never in an
order payload and never cleared here (V2_TASKS_SPEC §8).
"""

from ...exceptions import with_code
import logging
from datetime import UTC, datetime
from typing import List, NamedTuple, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from ...models import (
    MarketplaceOrder,
    PickItemEntry,
    PickItemEntryResponse,
    PickStockAllocation,
    StocksLog,
)
from .engine import get_db
from .orders import ACTIVE_ORDER_STATUSES
from .stocks import deduct_for_pick, restore_pick_quantity
from .warehouse import item_names_for, resolve_barcode_to_item

logger = logging.getLogger("backend.services.queries.pick_items")

# Order picks only: task picks stay out of every path in this module.
NOT_TASK = PickItemEntry.task_line_id.is_(None)


class OrderLine(NamedTuple):
    """What an order has of one SKU after a v2 pick or unassign (``qty`` 0: nothing left)."""

    order_sn: str
    sku: str
    qty: int
    item_name: Optional[str]


class OrderClosedError(ValueError):
    """The order exists and belongs to the caller but is already done (HTTP 409)."""


class PickQuantityError(ValueError):
    """More than is picked was to be removed; nothing changes (HTTP 409)."""


def get_pie_data(
    username: Optional[str] = None,
    sku: Optional[str] = None,
    order_sn: Optional[str] = None,
    entry_id: Optional[int] = None,
    db: Optional[Session] = None,
) -> List[PickItemEntry]:
    query = select(PickItemEntry).filter(NOT_TASK)
    if username is not None:
        query = query.filter(PickItemEntry.owner_user == username)
    if sku is not None:
        query = query.filter(PickItemEntry.sku == sku)
    if order_sn is not None:
        query = query.filter(PickItemEntry.order_sn == order_sn)
    if entry_id is not None:
        query = query.filter(PickItemEntry.id == entry_id)
    query = query.order_by(PickItemEntry.timestamp.desc())

    if db is not None:
        return list(db.execute(query).scalars().all())
    with get_db() as db_session:
        return list(db_session.execute(query).scalars().all())


def pick_entry_responses(entries: List[PickItemEntry]) -> List[PickItemEntryResponse]:
    """Order picks as the ``pick_item_entries_update`` frame sends them, with item names."""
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


def order_pick_entries(order_sn: str) -> Optional[List[PickItemEntry]]:
    """Every pick of one order, done or not, by SKU; ``None`` when there is no such order."""
    with get_db() as db:
        if db.get(MarketplaceOrder, order_sn) is None:
            return None
        return list(
            db.execute(
                select(PickItemEntry)
                .filter(PickItemEntry.order_sn == order_sn, NOT_TASK)
                .order_by(PickItemEntry.sku, PickItemEntry.id)
            )
            .scalars()
            .all()
        )


def _lock_claimed_order(db: Session, order_sn: str, username: str) -> str:
    """Lock the caller's unfinished order and return its Shopee status. The lock serializes
    picks, unassigns and closes of one order, so a first pick cannot race into two entries and
    nothing changes behind a close. ``NO KEY UPDATE`` does not block foreign-key checks."""
    order = db.execute(
        select(MarketplaceOrder.owner_user, MarketplaceOrder.done, MarketplaceOrder.status)
        .where(MarketplaceOrder.order_sn == order_sn)
        .with_for_update(key_share=True)
    ).first()
    if order is None or order.owner_user != username:
        raise with_code(LookupError("Order not found or not claimed by you"), "order_not_claimed")
    if order.done:
        raise with_code(OrderClosedError("Order already completed"), "order_completed")
    return order.status


def _order_line(db: Session, order_sn: str, sku: str, username: str) -> Optional[PickItemEntry]:
    """The order's line for ``sku``, locked (at most one: the unique index, T21.3)."""
    return db.execute(
        select(PickItemEntry)
        .options(selectinload(PickItemEntry.allocations))
        .filter(
            PickItemEntry.order_sn == order_sn,
            PickItemEntry.sku == sku,
            PickItemEntry.owner_user == username,
            NOT_TASK,
        )
        .with_for_update(of=PickItemEntry)
    ).scalar_one_or_none()


def pick_for_order(order_sn: str, sku: str, qty: int, username: str) -> OrderLine:
    """Pick ``qty`` of a scanned SKU or barcode straight into an order."""
    item = resolve_barcode_to_item(sku)
    if not item:
        raise with_code(
            LookupError(f"Item with SKU or barcode '{sku}' not found"), "item_not_found", sku=sku
        )
    with get_db() as db:
        status = _lock_claimed_order(db, order_sn, username)
        if status not in ACTIVE_ORDER_STATUSES:
            raise with_code(
                OrderClosedError(f"Order is {status} on Shopee: picking is closed"),
                "order_picking_closed",
                status=status,
            )
        line = _order_line(db, order_sn, item.sku, username)
        if line is None:
            line = PickItemEntry(sku=item.sku, qty=0, order_sn=order_sn, owner_user=username)
            db.add(line)
            db.flush()
        line.qty += qty
        line.timestamp = datetime.now(UTC)
        deduct_for_pick(db, line, qty, actor=username)
        result = OrderLine(order_sn, item.sku, line.qty, item.item_name)
        db.commit()
        return result


def unassign_from_order(order_sn: str, sku: str, qty: int, username: str) -> OrderLine:
    """Take ``qty`` of a picked SKU off an order and return it to stock. Allowed on an order
    Shopee cancelled (its goods come back), not on a completed one."""
    with get_db() as db:
        _lock_claimed_order(db, order_sn, username)
        line = _order_line(db, order_sn, sku, username)
        if line is None:
            raise with_code(
                LookupError(f"Nothing of {sku} is picked for this order"), "nothing_picked", sku=sku
            )
        if qty > line.qty:
            raise with_code(
                PickQuantityError(f"Only {line.qty} of {sku} picked, {qty} requested"),
                "pick_quantity_exceeded",
                sku=sku,
                picked=line.qty,
                requested=qty,
            )
        left = line.qty - qty
        line.timestamp = datetime.now(UTC)
        restore_pick_quantity(db, line, qty, actor=username)
        db.commit()
    item = resolve_barcode_to_item(sku)
    return OrderLine(order_sn, sku, left, item.item_name if item else None)


# ------------------------------------------------------------------------ maintenance
def clear_open_pick_entries(actor: str) -> int:
    """T4.4 / D5 cutover: delete all order picks WITHOUT restoring stock. Task picks are kept:
    they belong to their task."""
    with get_db() as db:
        count = db.execute(
            select(func.count()).select_from(PickItemEntry).where(NOT_TASK)
        ).scalar_one()
        entry_ids = select(PickItemEntry.id).where(NOT_TASK)
        db.execute(
            delete(PickStockAllocation).where(PickStockAllocation.pick_entry_id.in_(entry_ids))
        )
        db.execute(delete(PickItemEntry).where(NOT_TASK))
        db.add(
            StocksLog(
                message=f"cutover_clear: deleted {count} open pick entries without restoring stock",
                delta=0,
                reason="cutover_clear",
                actor=actor,
                ref_type="pick_entries",
                ref_id=str(count),
            )
        )
        db.commit()
        return count
