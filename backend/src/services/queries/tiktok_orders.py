"""Storing TikTok Shop orders and the issues a sync meets (IMPLEMENTATION_PLAN T18.5).

Same rules as Shopee's ``sync_shopee_orders_to_db``: writers take turns through
``SYNC_UPSERT_LOCK_KEY``; buyer data stays inside the retention window and a purged recipient is
never recreated; a stored package the order no longer lists is superseded, never deleted
(T16.3); owners of an order that left the active list are returned so their lists refresh.
A number another source owns is an issue and is never overwritten (P-286).
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Iterable, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from ... import config
from ...models import (
    SOURCE_TIKTOK,
    MarketplaceOrder,
    MarketplaceOrderIssue,
    MarketplaceOrderLine,
    MarketplacePackage,
    MarketplaceRecipient,
)
from ...timezone import as_utc
from ...domain import order_times
from ...domain.tiktok_mapping import NEEDS_ATTENTION, NOT_FOUND, NUMBER_CONFLICT, Issue, MappedOrder
from .engine import get_db
from .orders import ACTIVE_ORDER_STATUSES, _lock_sync_upsert, _past_retention

logger = logging.getLogger("backend.services.queries.tiktok_orders")


@dataclass
class StoreResult:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0  # unpaid, on hold, or already gone when we first saw it
    unstorable: int = 0  # no deadline
    conflicts: int = 0
    issues_opened: int = 0
    stale_owners: list[str] = field(default_factory=list)


def _issue_rows(db, order_ids: Iterable[str]) -> dict[str, dict[str, MarketplaceOrderIssue]]:
    rows: dict[str, dict[str, MarketplaceOrderIssue]] = {}
    for row in db.execute(
        select(MarketplaceOrderIssue).where(
            MarketplaceOrderIssue.source == SOURCE_TIKTOK,
            MarketplaceOrderIssue.order_id.in_(list(order_ids)),
        )
    ).scalars():
        rows.setdefault(row.order_id, {})[row.reason] = row
    return rows


def _set_issues(
    db,
    order_id: str,
    issues: list[Issue],
    known: dict[str, MarketplaceOrderIssue],
    now: datetime,
    *,
    resolve_others: bool = True,
) -> int:
    """Open or touch ``issues``; resolve this order's other open ones. Returns how many were
    opened (new or reopened), each logged once at ERROR: the "loudly" rule (D2)."""
    opened = 0
    current = {issue.reason: issue for issue in issues}
    for reason, issue in current.items():
        row = known.get(reason)
        if row is None:
            row = MarketplaceOrderIssue(
                source=SOURCE_TIKTOK, order_id=order_id, reason=reason, first_seen=now
            )
            db.add(row)
            known[reason] = row
        elif row.resolved_at is None:
            row.last_seen, row.detail = now, issue.detail
            continue
        row.detail, row.last_seen, row.resolved_at = issue.detail, now, None
        opened += 1
        logger.error(
            "marketplace_order_issue",
            extra={
                "event": "marketplace.order_issue",
                "source": SOURCE_TIKTOK,
                "order_sn": order_id,
                "reason": reason,
                "detail": issue.detail,
            },
        )
    if resolve_others:
        for reason, row in known.items():
            if reason not in current and row.resolved_at is None:
                row.resolved_at = now
    return opened


def store_tiktok_orders(orders: list[MappedOrder], now: Optional[datetime] = None) -> StoreResult:
    result = StoreResult()
    stamp = as_utc(now or datetime.now(UTC))
    cutoff = stamp - timedelta(days=config.RECIPIENT_RETENTION_DAYS)
    by_id = {m.order_id: m for m in orders}  # a later copy of the same order wins
    left_active: set[str] = set()

    with get_db() as db:
        _lock_sync_upsert(db)
        existing = {
            o.order_sn: o
            for o in db.execute(
                select(MarketplaceOrder)
                .where(MarketplaceOrder.order_sn.in_(list(by_id)))
                .options(selectinload(MarketplaceOrder.recipient_address))
            ).scalars()
        }
        packages: dict[str, dict[str, MarketplacePackage]] = {}
        for pkg in db.execute(
            select(MarketplacePackage).where(MarketplacePackage.order_sn.in_(list(by_id)))
        ).scalars():
            if pkg.package_number is not None:
                packages.setdefault(pkg.order_sn, {})[pkg.package_number] = pkg
        issues = _issue_rows(db, by_id)

        for m in by_id.values():
            known = issues.setdefault(m.order_id, {})
            db_order = existing.get(m.order_id)
            if db_order is not None and db_order.source != SOURCE_TIKTOK:
                result.conflicts += 1
                result.issues_opened += _set_issues(
                    db,
                    m.order_id,
                    [Issue(NUMBER_CONFLICT, db_order.source)],
                    known,
                    stamp,
                    resolve_others=False,
                )
                continue
            if m.skip == "skipped" or (db_order is None and m.gone):
                result.skipped += 1
                result.issues_opened += _set_issues(db, m.order_id, [], known, stamp)
                continue
            if db_order is None and m.skip == "unstorable":
                result.unstorable += 1
                result.issues_opened += _set_issues(db, m.order_id, m.issues, known, stamp)
                continue
            result.issues_opened += _set_issues(db, m.order_id, m.issues, known, stamp)

            keep_buyer_data = True
            inserted = db_order is None
            if db_order is None:
                if m.ship_by is None:  # unreachable: unstorable above; keeps the type exact
                    continue
                db_order = MarketplaceOrder(
                    order_sn=m.order_id,
                    source=SOURCE_TIKTOK,
                    owner_user=None,
                    ship_by=m.ship_by,
                    done=False,
                )
                db.add(db_order)
                db.add(
                    MarketplaceRecipient(
                        order_sn=m.order_id, name=m.recipient_name, city=m.recipient_city
                    )
                )
                result.inserted += 1
            else:
                keep_buyer_data = not _past_retention(db_order, cutoff)
                db.execute(
                    delete(MarketplaceOrderLine).where(MarketplaceOrderLine.order_sn == m.order_id)
                )
                recipient = db_order.recipient_address
                if recipient is not None and keep_buyer_data:
                    recipient.name = m.recipient_name or recipient.name
                    recipient.city = m.recipient_city or recipient.city
                if (
                    not db_order.done
                    and db_order.status in ACTIVE_ORDER_STATUSES
                    and m.status not in ACTIVE_ORDER_STATUSES
                ):
                    left_active.add(m.order_id)
                result.updated += 1

            db_order.platform = m.platform
            db_order.status = m.status
            db_order.marketplace_status = m.marketplace_status
            db_order.ship_by = m.ship_by or db_order.ship_by
            db_order.split_up = False  # one order is one parcel (P-280)
            db_order.shipping_carrier = m.carrier
            db_order.delivery_option = m.delivery_option
            order_times.apply_times(
                db_order,
                created=m.created_at,
                paid=m.paid_at,
                ready=order_times.tiktok_ready(
                    m.marketplace_status, m.created_at, m.paid_at, m.updated_at
                ),
                now=stamp,
                inserted=inserted,
            )
            db.add_all(
                MarketplaceOrderLine(
                    order_sn=m.order_id,
                    item_id=line.item_id,
                    item_name=line.item_name,
                    item_sku=line.sku,
                    model_id=line.model_id,
                    model_name=line.model_name,
                    model_sku=line.sku,
                    model_quantity_purchased=line.quantity,
                    image_url=line.image_url,
                )
                for line in m.lines
            )

            note = m.note if keep_buyer_data else None
            stored = packages.get(m.order_id, {})
            returned = {p.package_number for p in m.packages}
            if returned:  # T16.3: an empty list proves nothing
                for number, old in stored.items():
                    if number in returned:
                        old.superseded_at = None
                    elif old.superseded_at is None:
                        old.superseded_at = stamp
            for pkg in m.packages:
                row = stored.get(pkg.package_number)
                if row is None:
                    db.add(
                        MarketplacePackage(
                            order_sn=m.order_id,
                            package_number=pkg.package_number,
                            logistics_status=pkg.logistics_status,
                            tracking_number=pkg.tracking_number,
                            note=note,
                        )
                    )
                else:
                    row.logistics_status = pkg.logistics_status
                    row.tracking_number = pkg.tracking_number or row.tracking_number
                    row.note = note

        db.flush()
        owners = db.execute(
            select(MarketplaceOrder.owner_user)
            .where(
                MarketplaceOrder.order_sn.in_(left_active), MarketplaceOrder.owner_user.isnot(None)
            )
            .distinct()
        ).scalars()
        result.stale_owners = sorted(owner for owner in owners if owner)
        db.commit()
    return result


def open_tiktok_order_ids() -> list[str]:
    """Our TikTok orders still waiting to ship, or waiting for somebody's attention: the hourly
    re-read asks for them by id, whatever their age (P-276)."""
    with get_db() as db:
        return list(
            db.execute(
                select(MarketplaceOrder.order_sn)
                .where(
                    MarketplaceOrder.source == SOURCE_TIKTOK,
                    MarketplaceOrder.done == False,  # noqa: E712
                    MarketplaceOrder.status.in_((*ACTIVE_ORDER_STATUSES, NEEDS_ATTENTION)),
                )
                .order_by(MarketplaceOrder.order_sn)
            ).scalars()
        )


def record_tiktok_not_found(order_ids: list[str], now: Optional[datetime] = None) -> int:
    """Open orders TikTok no longer returns by id: an issue each; resolved once read again."""
    if not order_ids:
        return 0
    stamp = as_utc(now or datetime.now(UTC))
    with get_db() as db:
        issues = _issue_rows(db, order_ids)
        opened = sum(
            _set_issues(
                db,
                order_id,
                [Issue(NOT_FOUND)],
                issues.setdefault(order_id, {}),
                stamp,
                resolve_others=False,
            )
            for order_id in order_ids
        )
        db.commit()
    return opened
