from ...exceptions import with_code
import logging
from typing import Iterable, List, Optional
from datetime import datetime, timedelta, UTC
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.orm import selectinload

from ...models import (
    SOURCE_SHOPEE,
    PickItemEntry,
    User,
    MarketplaceOrder,
    MarketplacePackage,
    MarketplaceRecipient,
    MarketplaceOrderLine,
    BOMHeader,
)
from ... import config
from ...permissions import Perm, has
from ...timezone import as_utc
from ...domain import order_times
from .engine import get_db
from .history import NO_FILTER, HistoryFilter, order_conditions
from .bom import get_marketplace_bom_node, get_standard_bom_node_internal

logger = logging.getLogger("backend.services.queries.orders")

ACTIVE_ORDER_STATUSES = ("READY_TO_SHIP", "PROCESSED", "RETRY_SHIP")


def active_orders_query():
    """Orders operators can still work on: not done here and still open on Shopee.

    Late orders (ship-by passed) stay in (V2_ORDERS_DELTA F4): the sync refreshes every open
    order whatever its age (``local_active_order_sns``), so one that shipped or was cancelled
    upstream leaves ``ACTIVE_ORDER_STATUSES`` on the next sync. The old ship-by cutoff only
    hid late work.
    """
    return (
        select(MarketplaceOrder)
        .filter(
            MarketplaceOrder.done == False,  # noqa: E712
            MarketplaceOrder.status.in_(ACTIVE_ORDER_STATUSES),
        )
        .order_by(MarketplaceOrder.ship_by.desc())
    )


def resolve_shopee_order_bom_tree(
    listing_id: Optional[str], sku: Optional[str], qty: int
) -> Optional[dict]:
    if listing_id:
        node = get_marketplace_bom_node(listing_id, qty)
        if node:
            return node
    if sku:
        with get_db() as db:
            hdr = db.execute(select(BOMHeader).filter(BOMHeader.sku == sku)).scalar_one_or_none()
            if hdr:
                return get_standard_bom_node_internal(sku, qty, False, db)
    return None


def get_shopee_order_data(username: str) -> List[MarketplaceOrder]:
    with get_db() as db:
        query = (
            active_orders_query()
            .filter(MarketplaceOrder.owner_user == username)
            .options(
                selectinload(MarketplaceOrder.info),
                selectinload(MarketplaceOrder.item_list),
                selectinload(MarketplaceOrder.recipient_address),
            )
        )
        return list(db.execute(query).scalars().all())


def get_all_shopee_order_data() -> List[MarketplaceOrder]:
    with get_db() as db:
        query = active_orders_query().options(
            selectinload(MarketplaceOrder.info),
            selectinload(MarketplaceOrder.item_list),
            selectinload(MarketplaceOrder.recipient_address),
        )
        return list(db.execute(query).scalars().all())


def get_shopee_orders_history(
    limit: Optional[int] = None, offset: int = 0, f: HistoryFilter = NO_FILTER
) -> tuple[List[MarketplaceOrder], int]:
    """History orders, one page at a time (T5.2): orders that left, and orders a close
    completed (``history.in_history``). Newest first by close time, else
    (shipped, never closed) by ship-by time.

    ``f`` narrows by completion (close) time and search on the server (Delta 9, Q40).
    """
    conditions = order_conditions(f)
    with get_db() as db:
        total = db.execute(
            select(func.count()).select_from(MarketplaceOrder).filter(*conditions)
        ).scalar_one()
        query = (
            select(MarketplaceOrder)
            .filter(*conditions)
            .order_by(
                func.coalesce(MarketplaceOrder.done_at, MarketplaceOrder.ship_by).desc(),
                MarketplaceOrder.order_sn,
            )
            .offset(offset)
            .limit(limit)
            .options(
                selectinload(MarketplaceOrder.info),
                selectinload(MarketplaceOrder.item_list),
                selectinload(MarketplaceOrder.recipient_address),
            )
        )
        return list(db.execute(query).scalars().all()), total


def acquire_order(order_sn: str, username: str) -> bool:
    """Claim an order for ``username`` atomically (F-H4).

    A single conditional ``UPDATE`` decides the winner, so two operators claiming at the same
    time can never both succeed. Returns ``False`` when the order does not exist; raises
    ``ValueError`` (mapped to 409) when another operator owns it or it is already completed.
    """
    with get_db() as db:
        claimed = db.execute(
            update(MarketplaceOrder)
            .where(
                MarketplaceOrder.order_sn == order_sn,
                or_(MarketplaceOrder.owner_user.is_(None), MarketplaceOrder.owner_user == username),
                MarketplaceOrder.done == False,  # noqa: E712
            )
            .values(owner_user=username)
            .returning(MarketplaceOrder.order_sn)
        ).first()
        db.commit()
        if claimed:
            return True

        current = db.execute(
            select(MarketplaceOrder.owner_user, MarketplaceOrder.done).filter(
                MarketplaceOrder.order_sn == order_sn
            )
        ).first()
        if current is None:
            return False
        if current.done:
            raise with_code(ValueError("Order already completed"), "order_completed")
        # The holder's name, so the worker knows whom to ask (T12.3, P-63); v1 bodies don't
        # carry params, so its text is unchanged.
        raise with_code(
            ValueError("Order is already assigned to another operator"),
            "order_claimed_by_other",
            owner=current.owner_user,
            order_sn=order_sn,  # a claim by tracking number names the order it found
        )


def order_for_tracking(tracking_number: str) -> Optional[str]:
    """The order whose package carries ``tracking_number``, for a claim scanned from a label that
    holds only the courier's tracking number (TikTok Shop and Tokopedia regular labels, a Shopee
    regular label's courier code). An open order wins over a done one; a number on two open orders
    names none (the worker scans the order number instead)."""
    with get_db() as db:
        rows = db.execute(
            select(MarketplaceOrder.order_sn, MarketplaceOrder.done)
            .join(MarketplacePackage, MarketplacePackage.order_sn == MarketplaceOrder.order_sn)
            .where(MarketplacePackage.tracking_number == tracking_number)
            .distinct()
        ).all()
    open_ = sorted(r.order_sn for r in rows if not r.done)
    if len(open_) > 1:
        return None
    return open_[0] if open_ else min((r.order_sn for r in rows), default=None)


def transfer_order(order_sn: str, to: Optional[str]) -> Optional[str]:
    """Give an order and its order picks to ``to``, or release it (``None``), in one
    transaction (T12.4, P-66, P-68). Returns who held it before.

    Every order pick of the order moves (task picks never do): picks are found by their
    picker, so the new holder can remove what was picked before. Duplicates by SKU are merged
    on the next pick or unassign (``pick_items._order_line``). Stock does not change. A release
    is refused while the order has picks: a pick must have an owner (``ck_pick_item_entries_owner``).
    """
    with get_db() as db:
        # The same row lock as picks and unassigns, so none runs halfway through a move.
        order = db.execute(
            select(MarketplaceOrder)
            .where(MarketplaceOrder.order_sn == order_sn)
            .with_for_update(key_share=True)
        ).scalar_one_or_none()
        if order is None:
            raise with_code(LookupError("Order not found"), "order_not_found")
        if order.done:
            raise with_code(ValueError("Order already completed"), "order_completed")
        if to is not None:
            worker = db.get(User, to)
            if worker is None or not has(worker, Perm.ORDERS_WORK):
                raise with_code(
                    LookupError(f"Worker '{to}' not found"), "worker_not_found", username=to
                )
        previous = order.owner_user
        picks = (
            db.execute(
                select(PickItemEntry)
                .where(PickItemEntry.order_sn == order_sn, PickItemEntry.task_line_id.is_(None))
                .with_for_update()
            )
            .scalars()
            .all()
        )
        if to is None and picks:
            raise with_code(
                ValueError("The order has picks; reassign it instead"),
                "order_has_picks",
                count=len(picks),
            )
        order.owner_user = to
        for entry in picks:
            entry.owner_user = to
        db.commit()
        return previous


def _item_rows(order_detail) -> list[MarketplaceOrderLine]:
    rows = []
    for item in order_detail.item_list:
        if item.model_id == 0:  # Shopee: the listing has no variants
            item.model_id = item.model_name = item.model_sku = None
        rows.append(
            MarketplaceOrderLine(
                order_sn=order_detail.order_sn,
                item_id=str(item.item_id),
                item_name=item.item_name,
                item_sku=item.item_sku,
                model_id=str(item.model_id) if item.model_id is not None else None,
                model_name=item.model_name,
                model_sku=item.model_sku,
                model_quantity_purchased=item.model_quantity_purchased,
                image_url=item.image_info.image_url if item.image_info else None,
            )
        )
    return rows


def _past_retention(order: MarketplaceOrder, cutoff: datetime) -> bool:
    """Same rule as purge_recipient_data: never re-store buyer data the purge removed."""
    if order.done_at is not None:
        return as_utc(order.done_at) < cutoff
    return not order.done and order.ship_by is not None and as_utc(order.ship_by) < cutoff


# Serializes the upsert below across processes: the API's background and requested syncs, the
# refresh on claim, `scripts.reconcile_packages` and any second worker. The in-process
# `cache_mgr.lock` cannot reach a script run with `docker compose exec`. Without it two writers
# can insert the same new package and one fails on the unique (order_sn, package_number).
# Transaction-scoped: released at commit or rollback. The value is arbitrary ("OCSY").
SYNC_UPSERT_LOCK_KEY = 0x4F435359


def _lock_sync_upsert(db) -> None:
    """Wait for any other writer of the Shopee order tables (PostgreSQL only)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(SYNC_UPSERT_LOCK_KEY)))


def sync_shopee_orders_to_db(chunk_results, now: Optional[datetime] = None) -> list[str]:
    """Upsert order details from Shopee (T4.8 / F-M3).

    New orders are inserted with items, recipient and packages. Existing orders get their
    status, ship-by, split flag, carrier and items refreshed; their recipient row and buyer
    note are updated only while the order is inside the retention window (A-10b), and a
    purged recipient row is never recreated. Packages whose tracking lookup failed are
    skipped and keep their previous values. For an order whose answer lists packages, the
    stored packages Shopee no longer returns get ``superseded_at`` (a re-arranged shipment
    has a new package number); nothing is deleted, an empty list changes nothing and a
    returned package loses the mark (T16.3). Writers take turns through a PostgreSQL advisory
    lock (``SYNC_UPSERT_LOCK_KEY``), held until the commit.

    Returns who claimed an order that left the active list here, for example one cancelled or
    shipped on Shopee: their lists are stale (V2_PICKING_DELTA Q83).
    """
    left_active: set[str] = set()
    cutoff = as_utc(now or datetime.now(UTC)) - timedelta(days=config.RECIPIENT_RETENTION_DAYS)
    details = [d for chunk, _, _ in chunk_results for d in chunk]
    order_sns = [d.order_sn for d in details]
    stamp = as_utc(now or datetime.now(UTC))

    with get_db() as db:
        # Before reading: a writer that waited must see the rows the other one committed.
        _lock_sync_upsert(db)
        existing_orders = {
            o.order_sn: o
            for o in db.execute(
                select(MarketplaceOrder)
                .filter(MarketplaceOrder.order_sn.in_(order_sns))
                .options(selectinload(MarketplaceOrder.recipient_address))
            ).scalars()
        }
        # Keyed by order too: the same package number is unique only within an order (T16.2).
        existing_infos: dict[tuple[str, str], MarketplacePackage] = {}
        infos_by_order: dict[str, list[MarketplacePackage]] = {}
        for info in db.execute(
            select(MarketplacePackage).filter(MarketplacePackage.order_sn.in_(order_sns))
        ).scalars():
            infos_by_order.setdefault(info.order_sn, []).append(info)
            if info.package_number is not None:
                existing_infos[(info.order_sn, info.package_number)] = info

        for order_details_list, tracking_map, fail_pkgs in chunk_results:
            for order_detail in order_details_list:
                db_order = existing_orders.get(order_detail.order_sn)
                if db_order is not None and db_order.source != SOURCE_SHOPEE:
                    # Two marketplaces with one number (P-286): keep the order we have.
                    logger.error(
                        "marketplace_order_conflict",
                        extra={
                            "event": "marketplace.order_conflict",
                            "order_sn": order_detail.order_sn,
                            "source": SOURCE_SHOPEE,
                            "kept": db_order.source,
                        },
                    )
                    continue
                carrier = (
                    order_detail.package_list[0].shipping_carrier
                    if order_detail.package_list
                    else None
                )
                keep_buyer_data = True
                inserted = not db_order

                if not db_order:
                    db_order = MarketplaceOrder(
                        order_sn=order_detail.order_sn,
                        source=SOURCE_SHOPEE,
                        platform="shopee",
                        owner_user=None,
                    )
                    db.add(db_order)
                    if order_detail.recipient_address:
                        db.add(
                            MarketplaceRecipient(
                                order_sn=order_detail.order_sn,
                                name=order_detail.recipient_address.name,
                                city=order_detail.recipient_address.city,
                            )
                        )
                else:
                    keep_buyer_data = not _past_retention(db_order, cutoff)
                    db.execute(
                        delete(MarketplaceOrderLine).where(
                            MarketplaceOrderLine.order_sn == order_detail.order_sn
                        )
                    )
                    recipient = db_order.recipient_address
                    if recipient and keep_buyer_data and order_detail.recipient_address:
                        recipient.name = order_detail.recipient_address.name
                        recipient.city = order_detail.recipient_address.city

                if (
                    not db_order.done
                    and db_order.status in ACTIVE_ORDER_STATUSES
                    and order_detail.order_status not in ACTIVE_ORDER_STATUSES
                ):
                    left_active.add(db_order.order_sn)
                db_order.split_up = order_detail.split_up
                db_order.status = order_detail.order_status
                db_order.ship_by = order_detail.ship_by_date
                db_order.shipping_carrier = carrier
                created = order_times.from_seconds(order_detail.create_time)
                paid = order_times.from_seconds(order_detail.pay_time)
                order_times.apply_times(
                    db_order,
                    created=created,
                    paid=paid,
                    ready=order_times.shopee_ready(order_detail.order_status, created, paid),
                    now=stamp,
                    inserted=inserted,
                )
                db.add_all(_item_rows(order_detail))
                note = order_detail.note if keep_buyer_data else None

                # T16.3: Shopee gives a re-arranged shipment a new package number and stops
                # returning the old one. Mark such rows superseded, only when the answer lists
                # packages at all (an empty list proves nothing) and clear the mark of a package
                # that is returned again. Dead packages Shopee still returns stay as they are.
                returned = {pkg.package_number for pkg in order_detail.package_list or []}
                if returned:
                    for old in infos_by_order.get(order_detail.order_sn, []):
                        if old.package_number is None:
                            continue
                        if old.package_number in returned:
                            old.superseded_at = None
                        elif old.superseded_at is None:
                            old.superseded_at = stamp

                for pkg in order_detail.package_list or []:
                    if pkg.package_number in fail_pkgs:
                        continue
                    info = existing_infos.get((order_detail.order_sn, pkg.package_number))
                    tracking_number = pickup_code = None
                    if (
                        order_detail.order_status != "READY_TO_SHIP"
                        and pkg.package_number in tracking_map
                    ):
                        tracking_number, pickup_code = tracking_map[pkg.package_number]

                    if not info:
                        db.add(
                            MarketplacePackage(
                                order_sn=order_detail.order_sn,
                                package_number=pkg.package_number,
                                logistics_status=pkg.logistics_status,
                                tracking_number=tracking_number,
                                pickup_code=pickup_code,
                                note=note,
                            )
                        )
                    else:
                        info.logistics_status = pkg.logistics_status
                        if order_detail.order_status != "READY_TO_SHIP":
                            info.tracking_number = tracking_number
                            info.pickup_code = pickup_code
                        info.note = note

        # Read after the updates hold the rows, so a claim made meanwhile counts too.
        db.flush()
        owners = db.execute(
            select(MarketplaceOrder.owner_user)
            .where(
                MarketplaceOrder.order_sn.in_(left_active), MarketplaceOrder.owner_user.isnot(None)
            )
            .distinct()
        ).scalars()
        stale = sorted(owner for owner in owners if owner)
        db.commit()
        return stale


def local_active_order_sns(exclude: Iterable[str] = ()) -> list[str]:
    """Orders the database still treats as open, whatever their age (T4.8 / F-M2), so a
    sync can refresh them even when they fall outside the Shopee list window. Shopee's own
    orders only: another marketplace's number must never reach Shopee (P-272)."""
    excluded = set(exclude)
    with get_db() as db:
        sns = db.execute(
            select(MarketplaceOrder.order_sn).filter(
                MarketplaceOrder.source == SOURCE_SHOPEE,
                MarketplaceOrder.done == False,  # noqa: E712
                MarketplaceOrder.status.in_(ACTIVE_ORDER_STATUSES),
            )
        ).scalars()
        return [sn for sn in sns if sn not in excluded]


def multi_package_order_sns() -> list[str]:
    """Shopee orders with more than one stored package row: the ones a re-arranged shipment may have
    left a stale row on (T16.5). Read by `scripts.reconcile_packages`."""
    with get_db() as db:
        return list(
            db.execute(
                select(MarketplacePackage.order_sn)
                .join(MarketplaceOrder, MarketplaceOrder.order_sn == MarketplacePackage.order_sn)
                .where(MarketplaceOrder.source == SOURCE_SHOPEE)
                .group_by(MarketplacePackage.order_sn)
                .having(func.count(MarketplacePackage.id) > 1)
                .order_by(MarketplacePackage.order_sn)
            ).scalars()
        )


def count_superseded_packages() -> int:
    with get_db() as db:
        return db.execute(
            select(func.count(MarketplacePackage.id)).where(
                MarketplacePackage.superseded_at.isnot(None)
            )
        ).scalar_one()


def purge_recipient_data(cutoff: datetime) -> tuple[int, int]:
    """Delete recipient addresses and clear buyer notes of orders past retention (A-10b).

    An order is past retention when it was completed before ``cutoff``, or, if it was
    never completed, when its ship-by date is before ``cutoff``. Order numbers, items and
    tracking numbers are kept. Returns ``(addresses_deleted, notes_cleared)``.
    """
    expired = select(MarketplaceOrder.order_sn).where(
        or_(
            MarketplaceOrder.done_at < cutoff,
            and_(MarketplaceOrder.done == False, MarketplaceOrder.ship_by < cutoff),  # noqa: E712
        )
    )
    with get_db() as db:
        addresses = db.execute(
            delete(MarketplaceRecipient)
            .where(MarketplaceRecipient.order_sn.in_(expired))
            .returning(MarketplaceRecipient.id)
        ).all()
        notes = db.execute(
            update(MarketplacePackage)
            .where(MarketplacePackage.order_sn.in_(expired), MarketplacePackage.note.isnot(None))
            .values(note=None)
            .returning(MarketplacePackage.id)
        ).all()
        db.commit()
        return len(addresses), len(notes)
