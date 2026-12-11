"""What Shopee's ids, tracking numbers and our scans look like, masked (MARKETPLACE_DELTA R6).

Read-only, and meant to be pasted back: it prints counts, field names, fixed-choice values and
formats (``9x14`` = 14 digits), never an id, SKU, name or address. Nothing is stored. Needs no
deploy: pipe it into the running server container, from the ``backend`` directory on the server:

    docker compose -f compose.yaml -f compose.prod.yaml exec -T server \\
        python - --days 30 < shopee_format_report.py

Part 1 reads our database in a read-only transaction. Part 2 (skip it with ``--no-api``) asks
Shopee with the server's own access token. It **never renews that token**: refresh tokens are
single-use, and a second renewal could race the server's.
"""

import argparse
import asyncio
import hashlib
import hmac
import re
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.config import get_config_value
from src.services.queries.engine import get_db
from src.services.redis_service import redis_mgr

LIST_PATH = "/api/v2/order/get_order_list"
DETAIL_PATH = "/api/v2/order/get_order_detail"
TRACKING_PATH = "/api/v2/logistics/get_mass_tracking_number"  # a POST, but it only reads
ALLOWED_CALLS = {("GET", LIST_PATH), ("GET", DETAIL_PATH), ("POST", TRACKING_PATH)}

# No buyer fields are asked for: no recipient, user name, phone or note.
DETAIL_FIELDS = (
    "item_list,package_list,split_up,shipping_carrier,payment_method,pay_time,"
    "cancel_by,cancel_reason,fulfillment_flag,pickup_done_time"
)
TRACKING_FIELDS = "first_mile_tracking_number,last_mile_tracking_number,plp_number"
TOKEN_ERRORS = {"invalid_access_token", "invalid_acceess_token", "error_access_token"}

# Printed as they are: fixed choices, never something a buyer typed.
VALUE_PATHS = (
    "order_status",
    "region",
    "cod",
    "split_up",
    "shipping_carrier",
    "checkout_shipping_carrier",
    "payment_method",
    "fulfillment_flag",
    "cancel_by",
    "cancel_reason",
    "item_list[].promotion_type",
    "package_list[].logistics_status",
    "package_list[].shipping_carrier",
)
FORMAT_PATHS = (
    "order_sn",
    "package_list[].package_number",
    "item_list[].item_id",
    "item_list[].model_id",
    "item_list[].order_item_id",
)
TRACKING_KEYS = (
    "tracking_number",
    "first_mile_tracking_number",
    "last_mile_tracking_number",
    "plp_number",
    "pickup_code",
)
DEAD_PACKAGE = ("LOGISTICS_INVALID", "LOGISTICS_REQUEST_CANCELED")

WIB = timedelta(hours=7)
LIST_WINDOW_DAYS = 15  # the longest range Shopee's order list accepts
CHUNK = 50
# Seen on the other marketplace (findings F29, F32): a Shopee value of that shape is ambiguous.
TIKTOK_SHAPES = {
    "TikTok/Tokopedia order id (18 digits)": re.compile(r"\d{18}"),
    "TikTok/Tokopedia package id (19 digits)": re.compile(r"\d{19}"),
    "J&T Cargo tracking (12 digits)": re.compile(r"\d{12}"),
    "Gojek tracking (2 letters-2 digits-9 digits)": re.compile(r"[A-Z]{2}-\d{2}-\d{9}"),
    "Anteraja/Paxel tracking (3-4 letters-11 digits)": re.compile(r"[A-Z]{3,4}-\d{11}"),
    "J&T Express tracking (2 letters, 10 digits)": re.compile(r"[A-Z]{2}\d{10}"),
}
_SAFE_VALUE = re.compile(r"[A-Za-z0-9 _&().,/+:#-]{1,60}")
_SAFE_KEY = re.compile(r"[a-z][a-z0-9_]{0,50}")
_PREFIX = re.compile(r"[A-Za-z]{1,6}(?=[-_0-9])")
PREFIX_MIN = 5  # letters at the start are shown only when this many values share them


class Stop(RuntimeError):
    """Nothing more can be read; the message is safe to print."""


# --- masking -----------------------------------------------------------------------------


def _segment(seg: str) -> str:
    if re.fullmatch(r"\d+", seg):
        return f"9x{len(seg)}"
    if re.fullmatch(r"[A-Za-z]+", seg):
        return f"Ax{len(seg)}"
    if m := re.fullmatch(r"([A-Za-z]+)(\d+)", seg):
        return f"Ax{len(m[1])} 9x{len(m[2])}"
    if re.match(r"\d{6}", seg):
        return f"9x6 mixed x{len(seg) - 6}"
    return f"mixed x{len(seg)}"


def shape(value: Any) -> str:
    """The format of an id, never its characters: ``JX123`` is ``Ax2 9x3``. ``mixed`` is
    letters and digits; separators are shown, anything else is ``?``."""
    raw = str(value)
    if raw != raw.strip():
        return "has spaces around it: " + shape(raw.strip()) if raw.strip() else "blank"
    if "\n" in raw or "\r" in raw:
        return "several lines"
    if raw.lower().startswith(("http://", "https://")):
        return "a web address"
    if len(raw) > 40:
        return "over 40 characters"
    parts = re.split(r"([^A-Za-z0-9])", raw)
    return "".join(
        _segment(p) if i % 2 == 0 and p else p if p in "-_/.:" else "?"
        for i, p in enumerate(parts)
        if p
    )


def shapes(values: Iterable[Any]) -> Counter[str]:
    """Formats with their counts; leading letters in clear only when PREFIX_MIN values share
    them, which makes them a courier's prefix and not somebody's id."""
    distinct = sorted({str(v) for v in values if v not in (None, "")})
    prefixes = Counter(m[0] for v in distinct if (m := _PREFIX.match(v)))
    out: Counter[str] = Counter()
    for v in distinct:
        m = _PREFIX.match(v)
        label = shape(v)
        if m and prefixes[m[0]] >= PREFIX_MIN and label.startswith(f"Ax{len(m[0])}"):
            label = m[0] + label.removeprefix(f"Ax{len(m[0])}")
        out[label] += 1
    return out


def safe_value(value: Any) -> str:
    raw = str(value)
    if not _SAFE_VALUE.fullmatch(raw) or len(re.findall(r"\d", raw)) >= 6:
        return "<masked>"
    return raw


def safe_message(value: Any) -> str:
    return re.sub(r"\d{4,}", "<n>", re.sub(r"\S{24,}", "<masked>", str(value)))[:200]


def tally(counts: Counter[str], top: int = 20) -> str:
    shown = ", ".join(f"{v} ({n})" for v, n in counts.most_common(top))
    return (shown or "none") + (f", and {len(counts) - top} more" if len(counts) > top else "")


def leaves(node: Any, path: str = "") -> Iterator[tuple[str, Any]]:
    """Every filled-in field as (path, value); lists become ``name[]``."""
    if isinstance(node, dict):
        for key, value in node.items():
            name = key if _SAFE_KEY.fullmatch(str(key)) else "<key>"
            yield from leaves(value, f"{path}.{name}" if path else name)
    elif isinstance(node, list):
        for value in node:
            yield from leaves(value, f"{path}[]")
    elif node not in (None, ""):
        yield path, node


def starts_with_date(sn: str) -> bool:
    try:
        datetime.strptime(sn[:6], "%y%m%d")
    except ValueError:
        return False
    return sn[:6].isdigit()


def ambiguous(values: Iterable[Any]) -> list[str]:
    """How many of these look like another marketplace's id or a courier's tracking number."""
    distinct = {str(v) for v in values if v not in (None, "")}
    out = [
        f"  looks like a {name}: {n}"
        for name, rx in TIKTOK_SHAPES.items()
        if (n := sum(bool(rx.fullmatch(v)) for v in distinct))
    ]
    return out or ["  looks like nothing seen on TikTok Shop / Tokopedia"]


# --- part 1: our database ----------------------------------------------------------------

# One row of counts each. Read-only: `database_report` opens a READ ONLY transaction.
_LINES = text(
    """
WITH lines AS (
  SELECT l.id, coalesce(nullif(l.model_id, 0), l.item_id) AS listing, l.item_id,
         coalesce(nullif(l.model_sku, ''), nullif(l.item_sku, '')) AS sku
  FROM shopee.order_item_list l JOIN shopee.orders o ON o.order_sn = l.order_sn
  WHERE o.ship_by > :since
), marked AS (
  SELECT lines.*,
    listing IN (SELECT shopee_id FROM warehouse.bom_headers_marketplace) AS bom,
    listing IN (SELECT shopee_id FROM warehouse.bom_details_marketplace) AS parts,
    item_id <> listing
      AND item_id IN (SELECT shopee_id FROM warehouse.bom_headers_marketplace) AS item_bom,
    sku IN (SELECT i.sku FROM warehouse.items i) AS known,
    upper(trim(sku)) IN (SELECT upper(trim(i.sku)) FROM warehouse.items i) AS nearly
  FROM lines
)
SELECT CASE
    WHEN bom AND parts THEN '1 listing BOM with parts'
    WHEN bom THEN '2 listing BOM without parts (cannot be picked)'
    WHEN known THEN '3 own SKU, in our items'
    WHEN nearly THEN '4 SKU differs from ours only by case or spaces'
    WHEN sku IS NOT NULL THEN '5 SKU not in our items'
    WHEN item_bom THEN '6 no SKU; a BOM exists for the listing but not the variant'
    ELSE '7 no SKU and no BOM' END AS how,
  count(*) AS lines, count(DISTINCT listing) AS listings
FROM marked GROUP BY 1 ORDER BY 1
"""
)

_CATALOG = {
    "items": "SELECT count(*) FROM warehouse.items",
    "items without a name": "SELECT count(*) FROM warehouse.items "
    "WHERE coalesce(trim(item_name), '') = ''",
    "items whose SKU has spaces around it": "SELECT count(*) FROM warehouse.items "
    "WHERE sku <> trim(sku)",
    "SKUs that differ only by case or spaces": "SELECT count(*) FROM (SELECT 1 "
    "FROM warehouse.items GROUP BY upper(trim(sku)) HAVING count(*) > 1) x",
    "supplier barcodes on several items": "SELECT count(*) FROM (SELECT 1 FROM warehouse.items "
    "WHERE coalesce(trim(supplier_barcode), '') <> '' "
    "GROUP BY trim(supplier_barcode) HAVING count(*) > 1) x",
    "items with stock": "SELECT count(DISTINCT sku) FROM warehouse.stocks",
    "standard BOMs": "SELECT count(*) FROM warehouse.bom_headers",
    "standard BOMs without parts": "SELECT count(*) FROM warehouse.bom_headers h WHERE NOT EXISTS "
    "(SELECT 1 FROM warehouse.bom_details d WHERE d.bom_header_id = h.id)",
    "standard BOMs with a batch size other than 1": "SELECT count(*) FROM warehouse.bom_headers "
    "WHERE coalesce(quantity_standard, 1) <> 1",
    "assembled items that hold their own stock": "SELECT count(*) FROM warehouse.bom_headers h "
    "WHERE EXISTS (SELECT 1 FROM warehouse.stocks s WHERE s.sku = h.sku AND s.stock <> 0)",
    "listing BOMs": "SELECT count(*) FROM warehouse.bom_headers_marketplace",
    "listing BOMs without parts": "SELECT count(*) FROM warehouse.bom_headers_marketplace h "
    "WHERE NOT EXISTS (SELECT 1 FROM warehouse.bom_details_marketplace d "
    "WHERE d.shopee_id = h.shopee_id)",
    "listing BOMs of one item, quantity 1 (only a rename)": "SELECT count(*) FROM (SELECT 1 "
    "FROM warehouse.bom_details_marketplace GROUP BY shopee_id "
    "HAVING count(*) = 1 AND max(coalesce(quantity_standard, 1)) = 1) x",
    "listing BOMs of one item, quantity over 1": "SELECT count(*) FROM (SELECT 1 "
    "FROM warehouse.bom_details_marketplace GROUP BY shopee_id "
    "HAVING count(*) = 1 AND max(coalesce(quantity_standard, 1)) > 1) x",
    "listing BOMs of several items": "SELECT count(*) FROM (SELECT 1 "
    "FROM warehouse.bom_details_marketplace GROUP BY shopee_id HAVING count(*) > 1) x",
    "listing BOMs naming one part twice": "SELECT count(DISTINCT shopee_id) FROM (SELECT shopee_id "
    "FROM warehouse.bom_details_marketplace GROUP BY shopee_id, component_sku "
    "HAVING count(*) > 1) x",
    "BOM quantities that are zero or negative": "SELECT (SELECT count(*) "
    "FROM warehouse.bom_details WHERE quantity_standard <= 0) + (SELECT count(*) "
    "FROM warehouse.bom_details_marketplace WHERE quantity_standard <= 0)",
    "Shopee listings (reference table, not read)": "SELECT count(*) FROM warehouse.shopee_items",
    "of those, without a SKU": "SELECT count(*) FROM warehouse.shopee_items "
    "WHERE coalesce(trim(sku), '') = ''",
}


def _column(db: Session, sql: str, **params: Any) -> list[Any]:
    return list(db.execute(text(sql), params).scalars())


def database_report(db: Session, days: int) -> list[str]:
    db.execute(text("SET TRANSACTION READ ONLY"))
    db.execute(text("SET LOCAL statement_timeout = '60s'"))
    since = datetime.now(UTC) - timedelta(days=days)
    out = ["===== PART 1: our database (all stored orders) ====="]

    sns = [str(v) for v in _column(db, "SELECT order_sn FROM shopee.orders")]
    out += ["", f"order numbers: {tally(shapes(sns))}", *_sn_facts(sns), *ambiguous(sns)]

    packages = _column(db, "SELECT DISTINCT package_number FROM shopee.order_info")
    out += ["", f"package numbers: {tally(shapes(packages))}", *ambiguous(packages)]
    shared = _column(
        db,
        "SELECT count(*) FROM (SELECT 1 FROM shopee.order_info WHERE package_number IS NOT NULL "
        "GROUP BY package_number HAVING count(DISTINCT order_sn) > 1) x",
    )
    out.append(f"package numbers on more than one order: {shared[0]}")
    for what in ("item_id", "model_id"):
        ids = _column(db, f"SELECT DISTINCT {what} FROM shopee.order_item_list")  # noqa: S608
        out.append(f"{what}: {tally(shapes(ids))}")

    out += ["", "tracking numbers, by courier:"]
    by_courier: dict[str, list[str]] = defaultdict(list)
    rows = db.execute(
        text(
            "SELECT o.shipping_carrier, i.tracking_number FROM shopee.order_info i "
            "JOIN shopee.orders o ON o.order_sn = i.order_sn "
            "WHERE coalesce(i.tracking_number, '') <> ''"
        )
    ).all()
    for courier, number in rows:
        by_courier[safe_value(courier or "(no courier)")].append(number)
    out += [f"  {c}: {tally(shapes(v), 8)}" for c, v in sorted(by_courier.items())]
    trackings = {n for v in by_courier.values() for n in v}
    out += ambiguous(trackings)

    split = db.execute(
        text(
            "SELECT o.split_up, count(i.id) FILTER (WHERE i.superseded_at IS NULL "
            "AND coalesce(i.logistics_status, '') <> ALL(:dead)) AS live "
            "FROM shopee.orders o LEFT JOIN shopee.order_info i ON i.order_sn = o.order_sn "
            "GROUP BY o.order_sn, o.split_up"
        ),
        {"dead": list(DEAD_PACKAGE)},
    ).all()
    pairs = Counter(f"split_up {s} / {live} live package(s)" for s, live in split)
    out += ["", f"split orders: {tally(pairs)}"]

    out += ["", f"order lines of the last {days} days, by how they find an item:"]
    for how, lines, listings in db.execute(_LINES, {"since": since}).all():
        out.append(f"  {how}: {lines} lines, {listings} listings")

    out += ["", "item and BOM data:"]
    out += [f"  {name}: {_column(db, sql)[0]}" for name, sql in _CATALOG.items()]
    kinds = _column(db, "SELECT marketplace FROM warehouse.bom_headers_marketplace")
    out.append(
        f"  listing BOMs by marketplace: {tally(Counter(safe_value(k or '(empty)') for k in kinds))}"
    )

    out += ["", *_scan_report(db, since, set(sns), trackings, days)]
    db.rollback()
    return out


def _sn_facts(sns: list[str]) -> list[str]:
    return [
        f"  start with a real date: {sum(map(starts_with_date, sns))} of {len(sns)}",
        f"  digits only: {sum(sn.isdigit() for sn in sns)}",
        f"  other than 14 characters: {sum(len(sn) != 14 for sn in sns)}",
    ]


def _scan_report(
    db: Session, since: datetime, sns: set[str], trackings: set[str], days: int
) -> list[str]:
    """The labels scanned at outbound. A scan no Shopee order explains may be Tokopedia's."""
    rows = db.execute(
        text("SELECT id, content FROM orders.outbound_items WHERE created_at > :since"),
        {"since": since},
    ).all()
    groups: dict[str, list[str]] = {"Shopee order number": [], "Shopee tracking number": []}
    strays: dict[int, str] = {}
    for id_, content in rows:
        if content in sns:
            groups["Shopee order number"].append(content)
        elif content in trackings:
            groups["Shopee tracking number"].append(content)
        else:
            strays[id_] = content
    out = [f"labels scanned at outbound, last {days} days (different labels):"]
    out += [f"  {name}: {tally(shapes(v))}" for name, v in groups.items()]
    out.append(f"  NO Shopee order: {tally(shapes(strays.values()), 40)}")
    out += ["  of those, " + line.strip() for line in ambiguous(strays.values())]
    tags = db.execute(text("SELECT outbound_id, content FROM orders.tags")).all()
    by_tag: dict[str, set[str]] = defaultdict(set)
    for id_, tag in tags:
        if id_ in strays:
            by_tag[safe_value(tag)].add(strays[id_])
    for tag, contents in sorted(by_tag.items(), key=lambda kv: -len(kv[1])):
        if len(contents) >= PREFIX_MIN:
            out.append(f"  no Shopee order, tagged {tag}: {tally(shapes(contents), 8)}")
    return out


# --- part 2: Shopee ----------------------------------------------------------------------


class Shopee:
    """Three reads, with the server's current access token. Never renews it."""

    def __init__(self, session: aiohttp.ClientSession, token: str, pause: float = 0.3):
        self.session, self.token, self.pause = session, token, pause
        self.config: dict[str, str] = {}
        for key in ("SHOPEE_URL", "PARTNER_ID", "PARTNER_KEY", "SHOP_ID"):
            if not (value := get_config_value(key)):
                raise Stop(f"{key} is not configured here; run it in the server container")
            self.config[key] = value

    async def call(self, method: str, path: str, params: dict | None = None, body=None) -> dict:
        if (method, path) not in ALLOWED_CALLS:
            raise Stop(f"not a read this script allows: {method} {path}")
        await asyncio.sleep(self.pause)  # the live sync shares the rate limit
        c, now = self.config, int(time.time())
        base = f"{c['PARTNER_ID']}{path}{now}{self.token}{c['SHOP_ID']}"
        query = {
            "partner_id": c["PARTNER_ID"],
            "timestamp": now,
            "access_token": self.token,
            "shop_id": c["SHOP_ID"],
            "sign": hmac.new(c["PARTNER_KEY"].encode(), base.encode(), hashlib.sha256).hexdigest(),
            **(params or {}),
        }
        async with self.session.request(
            method, f"{c['SHOPEE_URL']}{path}", params=query, json=body
        ) as resp:
            raw = await resp.json()
        error = raw.get("error")
        if error in TOKEN_ERRORS:
            raise Stop(
                "the server's Shopee token has expired. This script never renews it; the server "
                "does at its next sync (not at night). Press Sync Shopee in the console, then "
                "run this again"
            )
        if error:
            raise Stop(f"Shopee answered {safe_value(error)}: {safe_message(raw.get('message'))}")
        return raw.get("response") or {}

    async def order_sns(self, days: int, limit: int) -> list[str]:
        """The newest orders first, in windows Shopee accepts."""
        found: dict[str, None] = {}
        end = int(time.time())
        oldest = end - days * 86400
        while end > oldest and len(found) < limit:
            start = max(oldest, end - LIST_WINDOW_DAYS * 86400)
            cursor = ""
            while len(found) < limit:
                params = {
                    "time_range_field": "create_time",
                    "time_from": start,
                    "time_to": end,
                    "page_size": 100,
                }
                data = await self.call(
                    "GET", LIST_PATH, params | ({"cursor": cursor} if cursor else {})
                )
                found |= {o["order_sn"]: None for o in data.get("order_list") or []}
                cursor = data.get("next_cursor") or ""
                if not data.get("more") or not cursor:
                    break
            end = start
        if len(found) >= limit:
            print(f"!!! stopped at {limit} orders; raise --max-orders to see more")
        return list(found)[:limit]

    async def orders(self, sns: list[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for i in range(0, len(sns), CHUNK):
            data = await self.call(
                "GET",
                DETAIL_PATH,
                {
                    "order_sn_list": ",".join(sns[i : i + CHUNK]),
                    "response_optional_fields": DETAIL_FIELDS,
                },
            )
            out += data.get("order_list") or []
            print(f"  fetched {len(out)} orders", file=sys.stderr, flush=True)
        return out

    async def tracking(self, orders: list[dict[str, Any]]) -> tuple[dict[str, dict], Counter[str]]:
        """package number -> its tracking fields, and why the others have none."""
        numbers = [
            p["package_number"]
            for o in orders
            if o.get("order_status") not in ("UNPAID", "READY_TO_SHIP", "CANCELLED")
            for p in o.get("package_list") or []
            if p.get("package_number")
        ]
        got: dict[str, dict] = {}
        failed: Counter[str] = Counter()
        for i in range(0, len(numbers), CHUNK):
            data = await self.call(
                "POST",
                TRACKING_PATH,
                {"response_optional_fields": TRACKING_FIELDS},
                {"package_list": [{"package_number": n} for n in numbers[i : i + CHUNK]]},
            )
            got |= {p["package_number"]: p for p in data.get("success_list") or []}
            failed.update(
                safe_message(p.get("fail_reason") or p.get("fail_error") or "?")
                for p in data.get("fail_list") or []
            )
        return got, failed


def api_report(
    orders: list[dict[str, Any]], tracking: dict[str, dict], failed: Counter[str]
) -> list[str]:
    out = [f"===== PART 2: Shopee, {len(orders)} orders ====="]
    values: dict[str, Counter[str]] = defaultdict(Counter)
    ids: dict[str, list[Any]] = defaultdict(list)
    present: Counter[str] = Counter()
    per_order: Counter[str] = Counter()
    by_courier: dict[str, dict[str, list[Any]]] = defaultdict(lambda: defaultdict(list))
    same_day = lines = no_sku = 0
    for order in orders:
        found = list(leaves(order))
        present.update({p for p, _ in found})
        for path, value in found:
            if path in VALUE_PATHS:
                values[path][safe_value(value)] += 1
            elif path in FORMAT_PATHS:
                ids[path].append(value)
        packages = order.get("package_list") or []
        per_order[f"split_up {order.get('split_up')} / {len(packages)} package(s)"] += 1
        if created := order.get("create_time"):
            local = datetime.fromtimestamp(int(created), UTC) + WIB
            same_day += str(order.get("order_sn", ""))[:6] == local.strftime("%y%m%d")
        for line in order.get("item_list") or []:
            lines += 1
            no_sku += not (line.get("model_sku") or line.get("item_sku"))
        for package in packages:
            courier = safe_value(package.get("shipping_carrier") or "(no courier)")
            for key in TRACKING_KEYS:
                if value := (tracking.get(package.get("package_number")) or {}).get(key):
                    by_courier[courier][key].append(value)
    out.append(f"order number starts with the day it was created: {same_day} of {len(orders)}")
    out.append(f"order lines: {lines}; without a SKU: {no_sku}")
    out.append(f"split orders: {tally(per_order)}")
    out += [f"{p} (format): {tally(shapes(v))}" for p, v in sorted(ids.items())]
    out += [f"{p}: {tally(c)}" for p, c in sorted(values.items())]
    out += ["", "tracking, by courier:"]
    for courier, keys in sorted(by_courier.items()):
        out += [f"  {courier} / {key}: {tally(shapes(v), 8)}" for key, v in sorted(keys.items())]
    everything = [v for k in by_courier.values() for v in k["tracking_number"]]
    out += ambiguous(everything)
    out.append(f"packages without an answer: {tally(failed)}")
    out += ["", "fields, in how many orders:"]
    out += [f"  {path}: {n}/{len(orders)}" for path, n in sorted(present.items())]
    return out


async def ask_shopee(days: int, limit: int) -> list[str]:
    try:
        # Straight from Redis: token_mgr.get_token would write when the key is missing.
        token = await redis_mgr.get("shopee:access_token")
        if not token:
            raise Stop("the server has no Shopee access token")
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            shopee = Shopee(session, token)
            orders = await shopee.orders(await shopee.order_sns(days, limit))
            return api_report(orders, *await shopee.tracking(orders))
    finally:
        await redis_mgr.close()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Masked report on Shopee ids, tracking and scans.")
    p.add_argument("--days", type=int, default=30, choices=range(1, 91), metavar="1-90")
    p.add_argument("--max-orders", type=int, default=1000, help="from Shopee (default 1000)")
    p.add_argument("--no-api", action="store_true", help="only our database")
    args = p.parse_args(argv)
    try:
        with get_db() as db:
            print("\n".join(database_report(db, args.days)), flush=True)
        if not args.no_api:
            print("\n" + "\n".join(asyncio.run(ask_shopee(args.days, args.max_orders))))
        print("\n----- end -----")
        return 0
    except Stop as e:
        print(f"\nStopped: {e}.", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 - a traceback could carry the signed URL or buyer data
        print(f"\nStopped by an unexpected {type(e).__name__}.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
