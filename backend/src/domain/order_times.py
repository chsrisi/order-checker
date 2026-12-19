"""Order times (IMPLEMENTATION_PLAN T19.3, P-290, P-292; CONSOLE_COMPACT_DELTA round 5).

Four nullable columns on ``marketplace.orders``:

- ``marketplace_created_at`` and ``paid_at``: as the marketplace gives them (Shopee
  ``create_time`` / ``pay_time``, TikTok ``create_time`` / ``paid_time``); a COD order has no
  payment time.
- ``first_seen_at``: our clock, when a sync first stored the order. Unknown for orders stored
  before T19.3.
- ``ready_at``: when the order became processable, *Our order created* on the console. Set
  once and never moved by a later sync.

The ready time (delta round 5):

- **Shopee:** ``pay_time``, else ``create_time`` (COD is ready when placed), once the order is
  past ``UNPAID``.
- **TikTok Shop / Tokopedia:** TikTok holds an order about 8½ minutes before it moves to
  ``AWAITING_SHIPMENT``, and that move is its last update; so the ``update_time`` our sync sees
  the first time the order is awaiting shipment. Not before the payment (``paid_time``, else
  ``create_time``), and not more than :data:`HOLD_LIMIT` after it (a later update, for example
  after the sync was down): then the payment time. An order first seen past awaiting shipment
  gets the payment time.

Shown as ``ready_at``, else ``first_seen_at``; ``after_cutoff`` says whether that is at or after
``ORDER_DAY_CUTOFF`` (business time, default 17:00) on its day: the order is worked on the next
day.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, time, timedelta
from typing import Optional, Protocol

from ..config import get_config_value
from ..timezone import as_utc, business_time

logger = logging.getLogger("backend.order_times")

DEFAULT_ORDER_DAY_CUTOFF = "17:00"
# Longer than TikTok's hold (about 8½ minutes, delta round 5) with room for a slow sync.
HOLD_LIMIT = timedelta(hours=1)
TIKTOK_AWAITING = "AWAITING_SHIPMENT"
SHOPEE_NOT_READY = frozenset({"UNPAID"})


def parse_cutoff(raw: str) -> time:
    return time.fromisoformat(raw.strip())


def _cutoff() -> time:
    raw = get_config_value("ORDER_DAY_CUTOFF", DEFAULT_ORDER_DAY_CUTOFF)
    try:
        return parse_cutoff(raw)
    except ValueError:
        logger.warning("Invalid ORDER_DAY_CUTOFF %r; using %s", raw, DEFAULT_ORDER_DAY_CUTOFF)
        return parse_cutoff(DEFAULT_ORDER_DAY_CUTOFF)


ORDER_DAY_CUTOFF: time = _cutoff()


def from_seconds(value: object) -> Optional[datetime]:
    """Unix seconds as UTC; 0, missing or not a number is None (Shopee sends 0 for "not yet")."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    return datetime.fromtimestamp(value, UTC)


class Timed(Protocol):
    marketplace_created_at: Optional[datetime]
    paid_at: Optional[datetime]
    first_seen_at: Optional[datetime]
    ready_at: Optional[datetime]


def shopee_ready(
    status: str, created: Optional[datetime], paid: Optional[datetime]
) -> Optional[datetime]:
    if status in SHOPEE_NOT_READY:
        return None
    return paid or created


def tiktok_ready(
    marketplace_status: Optional[str],
    created: Optional[datetime],
    paid: Optional[datetime],
    updated: Optional[datetime],
) -> Optional[datetime]:
    base = paid or created
    if marketplace_status == TIKTOK_AWAITING and updated is not None:
        if base is None or base <= updated <= base + HOLD_LIMIT:
            return updated
    return base


def apply_times(
    order: Timed,
    *,
    created: Optional[datetime],
    paid: Optional[datetime],
    ready: Optional[datetime],
    now: datetime,
    inserted: bool,
) -> None:
    """Store a sync's times on [order]. ``ready_at`` only while it is empty."""
    if created is not None:
        order.marketplace_created_at = created
    if paid is not None:
        order.paid_at = paid
    if inserted and order.first_seen_at is None:
        order.first_seen_at = now
    if order.ready_at is None and ready is not None:
        order.ready_at = ready


def shown_time(order: Timed) -> Optional[datetime]:
    return order.ready_at or order.first_seen_at


def after_cutoff(when: Optional[datetime], cutoff: Optional[time] = None) -> bool:
    if when is None:
        return False
    return business_time(as_utc(when)).time() >= (cutoff or ORDER_DAY_CUTOFF)
