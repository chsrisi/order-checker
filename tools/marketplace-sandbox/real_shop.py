"""Read a REAL shop's orders once, read-only, and print only masked results.

    python3 real_shop.py [--days 30]

Run by the maintainer, in a terminal (MARKETPLACE_DELTA MQ7). How it differs from sandbox.py:

- It can send two requests only: the shop list and the order search (``ReadOnlyClient``).
- It stops if the shop granted the app a permission we don't know about (``KNOWN_EXTRA_SCOPES``).
- It writes nothing to disk. Responses and tokens live in memory until it exits. From ``.env``
  it takes the app's own key, secret and service id, never the sandbox's tokens.
- It prints counts, field names, fixed-choice values and formats: no names, addresses, ids or
  tracking numbers.
"""

from __future__ import annotations

import argparse
import getpass
import re
import secrets
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from collections.abc import Iterator
from typing import Any

import compat
from sandbox import ENV_FILE, PATH_SEARCH, PATH_SHOPS
from tts_client import ApiError, Client, Config, Result, authorize_link, load_env, redact

ALLOWED_CALLS = {("GET", PATH_SHOPS), ("POST", PATH_SEARCH)}
NEEDED_SCOPES = {"seller.order.info", "seller.authorization.info"}
# The app is published, so these can't be removed (MARKETPLACE_DELTA Round 4). Never used here:
# ALLOWED_CALLS is what keeps the run read-only.
KNOWN_EXTRA_SCOPES = {"seller.fulfillment.basic", "seller.logistics"}
PAGE_SIZE = 50
MAX_PAGES = 100

# Printed as they are: fixed choices or marketplace names, never something a buyer typed.
VALUE_PATHS = (
    "status",
    "order_type",
    "fulfillment_type",
    "delivery_type",
    "shipping_type",
    "delivery_option_name",
    "shipping_provider",
    "payment_method_name",
    "is_cod",
    "is_on_hold_order",
    "split_or_combine_tag",
    "line_items[].package_status",
    "line_items[].display_status",
    "line_items[].sku_type",
    "line_items[].product_listing_type",
    "line_items[].shipping_provider_name",
    "line_items[].is_gift",
    "recipient_address.district_info[].address_level_name",
)
# Printed as a shape only (digits as 9, letters as A).
FORMAT_PATHS = ("id", "packages[].id", "tracking_number", "line_items[].tracking_number")

_SAFE_VALUE = re.compile(r"[A-Za-z0-9 _&().,/+:#-]{1,40}")
_SAFE_KEY = re.compile(r"[a-z][a-z0-9_]{0,50}")


class Refused(RuntimeError):
    """The tool won't do this against a real shop."""


class ReadOnlyClient(Client):
    """A client that can only read the shop list and search orders."""

    def call(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        shop_scoped: bool = True,
    ) -> Result:
        if (method, path) not in ALLOWED_CALLS:
            raise Refused(f"not a read this tool allows: {method} {path}")
        return super().call(method, path, params, body, shop_scoped)


# --- masking -----------------------------------------------------------------------------


def shape(value: Any) -> str:
    """``JX123`` → ``Ax2 9x3``: which kinds of character, how many, never which ones."""
    runs = re.findall(r"[0-9]+|[^\W\d_]+|[^0-9]", str(value))
    parts = []
    for run in runs:
        kind = "9" if run[0].isdecimal() else "A" if run[0].isalpha() else "?"
        parts.append(f"{kind}x{len(run)}")
    return " ".join(parts)


def safe_value(value: Any) -> str:
    """A fixed-choice value as it is; anything that doesn't look like one is masked."""
    text = str(value)
    if not _SAFE_VALUE.fullmatch(text) or len(re.findall(r"\d", text)) >= 6:
        return "<masked>"
    return text


def safe_message(text: Any) -> str:
    """An API error message without tokens, ids or long strings."""
    return re.sub(r"\d{4,}", "<n>", re.sub(r"\S{24,}", "<masked>", redact(str(text))))[:200]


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


# --- the report --------------------------------------------------------------------------


def report(orders: list[dict[str, Any]]) -> str:
    """Everything the run learns, masked, compared by platform."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for order in orders:
        groups[safe_value(order.get("commerce_platform") or "(none)")].append(order)
    out = [f"{len(orders)} orders"]
    if "TOKOPEDIA" not in groups:
        out.append("!!! NO TOKOPEDIA ORDERS FOUND: the main question is still open")
    present: dict[str, Counter[str]] = {}
    for platform, members in sorted(groups.items()):
        out += ["", f"== {platform}: {len(members)} orders =="]
        present[platform] = Counter()
        values: dict[str, Counter[str]] = defaultdict(Counter)
        findings: Counter[str] = Counter()
        per_order: Counter[str] = Counter()
        lines = missing_sku = bundles = 0
        for order in members:
            found = list(leaves(order))
            present[platform].update({p for p, _ in found})
            for p, value in found:
                if p in VALUE_PATHS:
                    values[p][safe_value(value)] += 1
                elif p in FORMAT_PATHS:
                    values[f"{p} (format)"][shape(value)] += 1
            per_order[str(len(order.get("packages") or []))] += 1
            for line in order.get("line_items") or []:
                lines += 1
                missing_sku += not str(line.get("seller_sku") or "").strip()
                bundles += bool(line.get("combined_listing_skus") or line.get("sub_item_info"))
            # A field of an unexpected type is a result too, not a crash.
            try:
                codes = {f"{f.level}: {f.code}" for f in compat.map_order(order).findings}
                codes |= {f"{f.level}: {f.code}" for f in compat.unknowns(order)}
            except Exception as e:  # noqa: BLE001
                codes = {f"mapping failed: {type(e).__name__}"}
            findings.update(codes)
        out.append(f"order lines: {lines}; without a SKU: {missing_sku}; bundles: {bundles}")
        out.append(listing_summary(members))
        out.append(f"packages per order: {_tally(per_order)}")
        out += [f"{p}: {_tally(c)}" for p, c in sorted(values.items())]
        out.append("orders that don't fit today's tables:")
        out += [f"  {code}: {n}" for code, n in sorted(findings.items())] or ["  none"]

    names = sorted(groups)
    out += ["", f"== fields, in how many orders ({' | '.join(names)}) =="]
    for path in sorted({p for c in present.values() for p in c}):
        counts = [present[n][path] for n in names]
        mark = "  <-- differs" if 0 in counts else ""
        share = " | ".join(f"{n}/{len(groups[g])}" for n, g in zip(counts, names, strict=True))
        out.append(f"{path}: {share}{mark}")
    return "\n".join(out)


def listing_summary(orders: list[dict[str, Any]]) -> str:
    """How many listings (variants) the missing SKUs come down to: the size of the clean-up.
    Order lines are one per unit, so counting lines alone overstates a bulk order."""
    sold: set[str] = set()
    missing: Counter[str] = Counter()
    blocked = live = 0
    for order in orders:
        cancelled = order.get("status") == "CANCELLED"
        lacking = False
        for line in order.get("line_items") or []:
            variant = str(line.get("sku_id"))
            sold.add(variant)
            if not str(line.get("seller_sku") or "").strip():
                missing[variant] += 1
                lacking = True
        live += not cancelled
        blocked += lacking and not cancelled
    total, seen, enough = sum(missing.values()), 0, 0
    for _, n in missing.most_common():
        if seen >= 0.8 * total:
            break
        seen, enough = seen + n, enough + 1
    return (
        f"listings sold: {len(sold)}; without a SKU: {len(missing)} "
        f"({enough} of them make 80% of those lines); "
        f"orders not cancelled that have one: {blocked} of {live}"
    )


def _tally(counts: Counter[str]) -> str:
    top = counts.most_common(15)
    more = f", and {len(counts) - 15} more" if len(counts) > 15 else ""
    return ", ".join(f"{v} ({n})" for v, n in top) + more


# --- the run -----------------------------------------------------------------------------


def app_config() -> Config:
    """The app's own credentials. Never the sandbox's tokens, cipher or host overrides."""
    env = load_env(ENV_FILE)
    keys = ("TTS_APP_KEY", "TTS_APP_SECRET", "TTS_SERVICE_ID")
    missing = [k for k in keys if not env.get(k)]
    if missing:
        raise Refused(f"missing in {ENV_FILE.name}: {', '.join(missing)}")
    return Config(*(env[k] for k in keys[:2]), service_id=env[keys[2]])


def auth_code(pasted: str, state: str) -> str:
    """The code from the pasted redirect URL, if it answers the link we just printed."""
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(pasted.strip()).query)
    if query.get("state") != [state]:
        raise Refused("that address isn't from the link above (its `state` differs); start again")
    if not query.get("code"):
        raise Refused("no `code` in that address; start again")
    return query["code"][0]


def check_grant(data: dict[str, Any]) -> None:
    """Stop unless the shop granted what this run needs, and nothing unexpected."""
    scopes = set(data.get("granted_scopes") or [])
    if extra := scopes - NEEDED_SCOPES - KNOWN_EXTRA_SCOPES:
        raise Refused(
            f"the app has permissions this tool doesn't expect: {', '.join(sorted(extra))}"
        )
    if missing := NEEDED_SCOPES - scopes:
        raise Refused(f"the app lacks: {', '.join(sorted(missing))}")
    if data.get("user_type") != 0:
        raise Refused("this isn't a seller account")


def fetch_orders(client: ReadOnlyClient, days: int) -> list[dict[str, Any]]:
    now = int(time.time())
    body = {"create_time_ge": now - days * 86400, "create_time_lt": now}
    orders: dict[str, dict[str, Any]] = {}
    token = ""
    for page in range(1, MAX_PAGES + 1):
        params: dict[str, Any] = {"page_size": PAGE_SIZE, "sort_field": "create_time"}
        if token:
            params["page_token"] = token
        try:
            data = client.call("POST", PATH_SEARCH, params=params, body=body).data or {}
        except (ApiError, OSError) as e:  # OSError: a timeout or a dropped connection
            if not orders:
                raise
            why = error_text(e) if isinstance(e, ApiError) else type(e).__name__
            print(f"!!! stopped at page {page} ({why}): the result is incomplete")
            break
        for order in data.get("orders") or []:
            orders[str(order.get("id") or f"no-id-{len(orders)}")] = order
        print(f"  fetching: page {page}, {len(orders)} orders so far", file=sys.stderr, flush=True)
        token = data.get("next_page_token") or ""
        if not token:
            break
    else:
        print(f"!!! stopped after {MAX_PAGES} pages: the result is incomplete")
    return list(orders.values())


def probe(client: ReadOnlyClient, days: int) -> None:
    shops = (client.call("GET", PATH_SHOPS, shop_scoped=False).data or {}).get("shops") or []
    print(f"\n----- masked results: last {days} days, {len(shops)} shop(s) -----")
    for n, shop in enumerate(shops, 1):
        kind = f"region {safe_value(shop.get('region'))}, {safe_value(shop.get('seller_type'))}"
        print(f"\n##### shop {n}: {kind}")
        client.config.shop_cipher = shop.get("cipher") or ""
        print(report(fetch_orders(client, days)))
    print("\n----- end -----")


def run(days: int) -> None:
    client = ReadOnlyClient(app_config())
    state = secrets.token_urlsafe(16)
    print("1. Open this link as the shop owner and read the permission list. Orders,")
    print("   shop information, fulfillment and logistics are expected. Anything else: stop.\n")
    print(authorize_link(client.config.service_id, state))
    print("\n2. After approving, copy the whole address of the page you land on.")
    code = auth_code(getpass.getpass("   Paste it here (it won't show): "), state)
    data = client.token_get(code).data or {}
    check_grant(data)
    client.config.access_token = data["access_token"]
    while True:
        try:
            probe(client, days)
        except ApiError as e:
            print(error_text(e), file=sys.stderr)
            if str(e.code) == "105005":
                print("New permissions can take about 20 minutes to work.", file=sys.stderr)
        except OSError as e:  # keep the authorization: Enter tries again
            print(f"Connection problem ({type(e).__name__}).", file=sys.stderr)
        if input("\nEnter = read again, q = quit: ").strip().lower() == "q":
            break


def error_text(e: ApiError) -> str:
    message = safe_message(e.result.envelope.get("message"))
    return f"TikTok refused: HTTP {e.status}, code {e.code}: {message}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Read a real shop's orders, read-only and masked.")
    p.add_argument("--days", type=int, default=30, choices=range(1, 91), metavar="1-90")
    args = p.parse_args(argv)
    try:
        run(args.days)
        return 0
    except Refused as e:
        print(f"Stopped: {e}.", file=sys.stderr)
    except ApiError as e:
        print(error_text(e), file=sys.stderr)
    except KeyboardInterrupt, EOFError:
        print("\nStopped.", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 - a traceback could show buyer data
        print(f"Stopped by an unexpected {type(e).__name__}.", file=sys.stderr)
    finally:
        print(
            "\nWhen you are done: cancel the app in Seller Center (App Store > My apps).",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
