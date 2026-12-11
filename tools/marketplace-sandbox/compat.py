"""Schema compatibility check: does a TikTok Shop order fit today's Shopee tables?

Maps one 202309 order (as saved by ``sandbox.py``) onto the columns of ``shopee.orders``,
``shopee.order_info``, ``shopee.order_recipient_address`` and ``shopee.order_item_list``
(``backend/src/models.py``), and lists what doesn't fit. It is a probe for
MARKETPLACE_REVIEW F1 (generalise the key or add parallel tables), not a converter the
backend will use. Field names follow the 202309 Get Order List / Get Order Detail pages
(docs/external/tiktok-shop/); the sandbox confirms them on real responses.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

# The Android client claims an order when a scan matches this (ops/OrderLogic.kt).
ORDER_SN_PATTERN = re.compile(r"^\d{6}.*")
# PostgreSQL BIGINT, the type of order_item_list.item_id and model_id.
BIGINT_MAX = 2**63 - 1

# Backend status sets (queries/orders.py, queries/outbound.py).
SHOPEE_ACTIVE = ("READY_TO_SHIP", "PROCESSED", "RETRY_SHIP")
SHOPEE_SHIPPED = ("SHIPPED", "TO_CONFIRM_RECEIVE", "COMPLETED")

# The status set is the documented one (Get Order List). The Shopee twins are a working guess
# the maintainer confirms (spec §5.3). The order-status webhook says CANCEL, not CANCELLED.
STATUS_MAP: dict[str, str | None] = {
    "UNPAID": "UNPAID",
    "ON_HOLD": None,  # no Shopee twin: buyer can still cancel; not pickable yet?
    "AWAITING_SHIPMENT": "READY_TO_SHIP",
    "PARTIALLY_SHIPPING": None,  # split order, some packages out: closest is PROCESSED?
    "AWAITING_COLLECTION": "PROCESSED",
    "IN_TRANSIT": "SHIPPED",
    "DELIVERED": "TO_CONFIRM_RECEIVE",
    "COMPLETED": "COMPLETED",
    "CANCELLED": "CANCELLED",
}


# Statuses for which Get Order Detail documents no district_info.
NO_DISTRICT_INFO = ("UNPAID", "ON_HOLD", "CANCELLED")


@dataclass
class Finding:
    level: str  # "blocker" | "gap" | "note"
    code: str
    text: str


@dataclass
class Mapped:
    order: dict[str, Any] = field(default_factory=dict)
    info: list[dict[str, Any]] = field(default_factory=list)
    recipient: dict[str, Any] | None = None
    items: list[dict[str, Any]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def add(self, level: str, code: str, text: str) -> None:
        self.findings.append(Finding(level, code, text))


def orders_from(payload: Any) -> list[dict[str, Any]]:
    """Accept a saved envelope, its ``data``, an ``orders`` list or a single order."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if "data" in payload and isinstance(payload["data"], dict):
            return orders_from(payload["data"])
        if isinstance(payload.get("orders"), list):
            return payload["orders"]
        if "id" in payload:
            return [payload]
    raise ValueError("No orders found: expected an envelope, data, {orders: [...]} or one order")


def _ts(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), UTC) if value not in (None, "", 0) else None
    except TypeError, ValueError:
        return None


def _bigint(m: Mapped, label: str, value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except TypeError, ValueError:
        m.add(
            "blocker",
            f"{label}_not_numeric",
            f"{label} {value!r} is not numeric; the column is BIGINT",
        )
        return None
    if number > BIGINT_MAX:
        m.add("blocker", f"{label}_overflow", f"{label} {value} does not fit BIGINT")
        return None
    return number


def _city(address: dict[str, Any]) -> str | None:
    """Pick the city level from ``district_info`` (levels L0-L4 with a level name).

    VERIFY: which level and name an Indonesian address uses for the city.
    """
    for level in address.get("district_info") or []:
        name = str(level.get("address_level_name", "")).lower()
        if any(k in name for k in ("city", "kota", "kabupaten", "regency")):
            return level.get("address_name")
    return None


def map_order(order: dict[str, Any]) -> Mapped:
    m = Mapped()
    order_id = str(order.get("id", ""))
    status = order.get("status")
    mapped_status = STATUS_MAP.get(status) if status else None
    ship_by = _ts(order.get("rts_sla_time")) or _ts(order.get("shipping_due_time"))
    lines = order.get("line_items") or []
    packages = order.get("packages") or []

    if ORDER_SN_PATTERN.match(order_id):
        m.add(
            "blocker",
            "id_matches_sn_pattern",
            f"order id {order_id} matches the client's ^\\d{{6}} rule: a scanned label would be "
            "treated as a Shopee SN (barcode rules must tell them apart)",
        )
    if status not in STATUS_MAP:
        m.add("gap", "status_unknown", f"status {status!r} is not in STATUS_MAP")
    elif mapped_status is None:
        m.add("gap", "status_no_twin", f"status {status} has no Shopee equivalent")
    if ship_by is None:
        m.add("gap", "no_ship_by", "no rts_sla_time / shipping_due_time: ship_by is NOT NULL today")

    m.order = {
        "order_sn": order_id,
        "status": mapped_status or status,
        "ship_by": ship_by.isoformat() if ship_by else None,
        "split_up": len(packages) > 1,
        "shipping_carrier": order.get("shipping_provider"),
    }

    # Packages → order_info rows, with tracking from the order or its lines.
    tracking_by_pkg: dict[str, str] = {}
    status_by_pkg: dict[str, str] = {}
    for line in lines:
        pkg = line.get("package_id")
        if pkg and line.get("tracking_number"):
            tracking_by_pkg.setdefault(str(pkg), line["tracking_number"])
        if pkg and line.get("package_status"):
            status_by_pkg.setdefault(str(pkg), line["package_status"])
    package_ids = [str(p.get("id")) for p in packages if p.get("id")] or list(tracking_by_pkg)
    if not package_ids and order.get("tracking_number"):
        package_ids = [""]
    for pkg in package_ids:
        tracking = tracking_by_pkg.get(pkg) or (
            order.get("tracking_number") if len(package_ids) == 1 else None
        )
        m.info.append(
            {
                "package_number": pkg or None,
                "logistics_status": status_by_pkg.get(pkg),
                "tracking_number": tracking,
                "pickup_code": None,
                "note": order.get("buyer_message") or None,
            }
        )
        if tracking and ORDER_SN_PATTERN.match(tracking):
            m.add(
                "note",
                "tracking_matches_sn_pattern",
                f"tracking number {tracking} also starts with 6 digits",
            )
    if mapped_status in SHOPEE_SHIPPED + ("PROCESSED",) and not any(
        i["tracking_number"] for i in m.info
    ):
        m.add(
            "gap",
            "no_tracking",
            f"status {status} but no tracking number: outbound can't match the label",
        )
    if not packages and lines:
        m.add("note", "no_packages", "order has no packages[]; package ids taken from line_items")

    address = order.get("recipient_address") or {}
    if address:
        m.recipient = {"name": address.get("name"), "city": _city(address)}
        if m.recipient["city"] is None:
            if status in NO_DISTRICT_INFO:
                m.add("note", "no_city_expected", f"status {status}: district_info is not provided")
            else:
                m.add("gap", "no_city", "no city level found in recipient_address.district_info")

    # Line items → order_item_list. One line per unit (the docs list no quantity), so count per SKU.
    if any("quantity" in line for line in lines):
        m.add(
            "note", "has_quantity", "line_items carry a quantity: use it instead of counting lines"
        )
        counts: Counter[str] = Counter()
        for line in lines:
            counts[str(line.get("sku_id"))] += int(line.get("quantity") or 1)
    else:
        counts = Counter(str(line.get("sku_id")) for line in lines)
    seen: set[str] = set()
    for line in lines:
        sku_id = str(line.get("sku_id"))
        if sku_id in seen:
            continue
        seen.add(sku_id)
        seller_sku = (line.get("seller_sku") or "").strip() or None
        parts = line.get("combined_listing_skus") or []
        if parts or line.get("sub_item_info"):
            shape = ", ".join(
                f"{p.get('seller_sku') or p.get('sku_id')} x{p.get('sku_count', 1)}" for p in parts
            )
            m.add(
                "note",
                "virtual_bundle",
                f"line {line.get('id')} ({seller_sku}) is a TikTok virtual bundle: {shape or 'see sub_item_info'}",
            )
        if line.get("is_gift"):
            m.add("note", "gift_line", f"line {line.get('id')} ({seller_sku}) is a gift")
        if seller_sku is None:
            m.add(
                "gap",
                "no_seller_sku",
                f"line {line.get('id')} ({line.get('product_name')}) has no seller_sku",
            )
        m.items.append(
            {
                "item_id": _bigint(m, "product_id", line.get("product_id")),
                "item_name": line.get("product_name"),
                "item_sku": seller_sku,
                "model_id": _bigint(m, "sku_id", line.get("sku_id")),
                "model_name": line.get("sku_name"),
                "model_sku": seller_sku,
                "model_quantity_purchased": counts[sku_id],
                "image_url": line.get("sku_image"),
            }
        )
    if len(lines) > len(m.items):
        m.add(
            "note",
            "lines_per_unit",
            f"{len(lines)} line_items folded into {len(m.items)} item rows",
        )
    return m


# Not seen on a real order yet (findings F28): must be reported loudly, never skipped silently.
PLATFORMS_SEEN = ("TIKTOK_SHOP",)
STATUSES_UNVERIFIED = ("UNPAID",)


def unknowns(order: dict[str, Any]) -> list[Finding]:
    """What this order carries that no call has confirmed. Tokopedia is the main focus."""
    found: list[Finding] = []
    if not order.get("id"):  # Get Order Detail's stub for an id it doesn't know (F18)
        return [Finding("unknown", "order_without_id", "an id-less stub: order not found")]
    platform, status = order.get("commerce_platform"), order.get("status")
    if platform == "TOKOPEDIA":
        text = "a Tokopedia order: record its ids, label, carrier and SKUs in the findings"
        found.append(Finding("unknown", "tokopedia_unverified", text))
    elif platform not in PLATFORMS_SEEN:
        found.append(Finding("unknown", "platform_unknown", f"commerce_platform {platform!r}"))
    if status not in STATUS_MAP:
        found.append(Finding("unknown", "status_unknown", f"status {status!r}"))
    elif status in STATUSES_UNVERIFIED:
        found.append(Finding("unknown", "status_unverified", f"status {status!r}"))
    if any(
        line.get("combined_listing_skus") or line.get("sub_item_info")
        for line in order.get("line_items") or []
    ):
        found.append(Finding("unknown", "bundle_unverified", "a virtual bundle line"))
    return found


def report(orders: list[dict[str, Any]]) -> dict[str, Any]:
    """Every order mapped, plus a tally of findings and the TikTok keys we never read."""
    used = {
        "id",
        "status",
        "rts_sla_time",
        "shipping_due_time",
        "line_items",
        "packages",
        "shipping_provider",
        "tracking_number",
        "buyer_message",
        "recipient_address",
    }
    mapped = [map_order(o) for o in orders]
    tally = Counter((f.level, f.code) for m in mapped for f in m.findings)
    unread = sorted({k for o in orders for k in o} - used)
    return {
        "orders": len(orders),
        "findings": [{"level": lv, "code": c, "count": n} for (lv, c), n in sorted(tally.items())],
        "unread_order_keys": unread,
        "mapped": [
            {
                "order": m.order,
                "info": m.info,
                "recipient": m.recipient,
                "items": m.items,
                "findings": [f.__dict__ for f in m.findings],
            }
            for m in mapped
        ],
    }
