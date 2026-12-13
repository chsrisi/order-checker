"""One TikTok Shop order (202309 Search Orders / Get Order Detail) → our order rows
(IMPLEMENTATION_PLAN T18.5; P-277–P-280; findings F18, F23, F25–F27, F33).

Pure: no database, no network, no clock. ``tiktok.sync`` stores what comes out.

- ``status`` holds the Shopee equivalent the rest of the code knows; ``marketplace_status``
  keeps TikTok's own. ``UNPAID`` and ``ON_HOLD`` are skipped quietly: nothing to ship yet and,
  for ``ON_HOLD``, no deadline (F27).
- An unfamiliar status or a virtual bundle makes the order ``NEEDS_ATTENTION``: stored, but not
  pickable and never closed by itself, with an issue (the "loudly" table, MARKETPLACE_DELTA D2).
- An order without a deadline can't be stored (``ship_by`` is required): an issue, unless it
  is cancelled or already gone, which F33 suggests is the usual case.
- An unfamiliar ``commerce_platform`` is still stored, with a dev-only issue.
- TikTok sends one line per unit: the quantity is the number of lines with the same
  ``sku_id``, leaving out cancelled lines (P-278).
- ``split_or_combine_tag`` is only reported; one order is one parcel (P-280).
- Never reads buyer data beyond what Shopee's sync stores: the recipient's name and city, and
  the buyer's note.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Optional

# P-277. Anything else is unfamiliar.
STATUS_MAP: dict[str, str] = {
    "AWAITING_SHIPMENT": "READY_TO_SHIP",
    "AWAITING_COLLECTION": "PROCESSED",
    "IN_TRANSIT": "SHIPPED",
    "DELIVERED": "TO_CONFIRM_RECEIVE",
    "COMPLETED": "COMPLETED",
    "CANCELLED": "CANCELLED",
}
SKIPPED_STATUSES = frozenset({"UNPAID", "ON_HOLD"})
# Not worth storing if we never had it: nothing left to pick or scan (P-277).
GONE_STATUSES = frozenset({"DELIVERED", "COMPLETED", "CANCELLED"})
NEEDS_ATTENTION = "NEEDS_ATTENTION"

PLATFORMS = {"TOKOPEDIA": "tokopedia", "TIKTOK_SHOP": "tiktok_shop"}
TOKOPEDIA = "tokopedia"

# Issue reasons (marketplace.order_issues). T18.8 shows the first five to admins and the last
# only to devs.
UNKNOWN_STATUS = "unknown_status"
MISSING_DEADLINE = "missing_deadline"
MISSING_FIELD = "missing_field"
BUNDLE = "bundle"
NUMBER_CONFLICT = "number_conflict"
NOT_FOUND = "not_found"
UNKNOWN_PLATFORM = "unknown_platform"

# Address levels that name the city (Indonesian addresses: kota or kabupaten).
_CITY_WORDS = ("city", "kota", "kabupaten", "regency")


@dataclass(frozen=True)
class Issue:
    reason: str
    detail: Optional[str] = None


@dataclass(frozen=True)
class Line:
    item_id: Optional[str]
    item_name: Optional[str]
    sku: Optional[str]
    model_id: Optional[str]
    model_name: Optional[str]
    quantity: int
    image_url: Optional[str]


@dataclass(frozen=True)
class Package:
    package_number: str
    logistics_status: Optional[str]
    tracking_number: Optional[str]


@dataclass
class MappedOrder:
    order_id: str
    marketplace_status: str
    status: str = NEEDS_ATTENTION
    platform: str = ""
    ship_by: Optional[datetime] = None
    carrier: Optional[str] = None
    delivery_option: Optional[str] = None
    note: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_city: Optional[str] = None
    lines: list[Line] = field(default_factory=list)
    packages: list[Package] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    # Why the order is not stored at all, if it isn't: "skipped" (quietly) or "unstorable".
    skip: Optional[str] = None
    split_or_combine: Optional[str] = None
    created_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None  # none for COD (T19.3)
    updated_at: Optional[datetime] = None

    @property
    def gone(self) -> bool:
        return self.marketplace_status in GONE_STATUSES


def _text(value: Any) -> Optional[str]:
    text = str(value).strip() if value is not None else ""
    return text or None


def _seconds(value: Any) -> Optional[datetime]:
    """``*_time`` fields are Unix seconds (``recommended_shipping_time`` is milliseconds and is
    not read, F23)."""
    try:
        number = int(value)
    except TypeError, ValueError:
        return None
    return datetime.fromtimestamp(number, UTC) if number > 0 else None


def _city(address: dict[str, Any]) -> Optional[str]:
    for level in address.get("district_info") or []:
        name = str(level.get("address_level_name") or "").lower()
        if any(word in name for word in _CITY_WORDS):
            return _text(level.get("address_name"))
    return None


def _lines(raw_lines: list[dict[str, Any]]) -> tuple[list[Line], bool]:
    """Folded per ``sku_id``; cancelled lines left out (P-278). Also: is there a bundle?"""
    counts: Counter[str] = Counter()
    first: dict[str, dict[str, Any]] = {}
    bundle = False
    for raw in raw_lines:
        if raw.get("combined_listing_skus") or raw.get("sub_item_info"):
            bundle = True
        if str(raw.get("display_status") or "").upper() == "CANCELLED":
            continue
        key = str(raw.get("sku_id") or raw.get("product_id") or raw.get("id") or "")
        counts[key] += int(raw.get("quantity") or 1)
        first.setdefault(key, raw)
    lines = []
    for key, raw in first.items():
        lines.append(
            Line(
                item_id=_text(raw.get("product_id")),
                item_name=_text(raw.get("product_name")),
                sku=_text(raw.get("seller_sku")),
                model_id=_text(raw.get("sku_id")),
                model_name=_text(raw.get("sku_name")),
                quantity=counts[key],
                image_url=_text(raw.get("sku_image")),
            )
        )
    return lines, bundle


def _packages(order: dict[str, Any]) -> list[Package]:
    """One row per package the order lists, tracking and status from its lines (F8, F26)."""
    lines = order.get("line_items") or []
    tracking: dict[str, str] = {}
    status: dict[str, str] = {}
    for line in lines:
        pkg = _text(line.get("package_id"))
        if pkg is None:
            continue
        if _text(line.get("tracking_number")):
            tracking.setdefault(pkg, str(line["tracking_number"]).strip())
        if _text(line.get("package_status")):
            status.setdefault(pkg, str(line["package_status"]).strip())
    ids = [str(p["id"]) for p in order.get("packages") or [] if _text(p.get("id"))]
    order_tracking = _text(order.get("tracking_number"))
    return [
        Package(
            package_number=pkg,
            logistics_status=status.get(pkg),
            tracking_number=tracking.get(pkg) or (order_tracking if len(ids) == 1 else None),
        )
        for pkg in dict.fromkeys(ids)
    ]


def map_order(order: dict[str, Any]) -> Optional[MappedOrder]:
    """``None`` for an id-less stub (F18): Get Order Detail's answer for an unknown id."""
    order_id = _text(order.get("id"))
    if order_id is None:
        return None
    raw_status = _text(order.get("status")) or ""
    m = MappedOrder(order_id=order_id, marketplace_status=raw_status)

    if raw_status in SKIPPED_STATUSES:
        m.skip = "skipped"
        return m

    raw_platform = _text(order.get("commerce_platform"))
    m.platform = PLATFORMS.get(raw_platform or "", raw_platform or "unknown")
    if raw_platform not in PLATFORMS:
        m.issues.append(Issue(UNKNOWN_PLATFORM, raw_platform))

    if raw_status in STATUS_MAP:
        m.status = STATUS_MAP[raw_status]
    else:
        m.issues.append(Issue(UNKNOWN_STATUS, raw_status or None))

    m.created_at = _seconds(order.get("create_time"))
    m.paid_at = _seconds(order.get("paid_time"))
    m.updated_at = _seconds(order.get("update_time"))
    m.ship_by = _seconds(order.get("rts_sla_time")) or _seconds(order.get("shipping_due_time"))
    m.carrier = _text(order.get("shipping_provider"))
    m.delivery_option = _text(order.get("delivery_option_name"))
    m.note = _text(order.get("buyer_message"))
    address = order.get("recipient_address") or {}
    m.recipient_name = _text(address.get("name"))
    m.recipient_city = _city(address)
    m.split_or_combine = _text(order.get("split_or_combine_tag"))

    raw_lines = order.get("line_items") or []
    m.lines, bundle = _lines(raw_lines)
    if bundle:
        m.issues.append(Issue(BUNDLE))
        m.status = NEEDS_ATTENTION
    if not raw_lines and raw_status not in GONE_STATUSES:
        m.issues.append(Issue(MISSING_FIELD, "line_items"))
        m.status = NEEDS_ATTENTION
    m.packages = _packages(order)

    if m.ship_by is None and not m.gone:
        m.issues.append(Issue(MISSING_DEADLINE, raw_status or None))
        m.skip = "unstorable"
    return m
