"""Ask Shopee for one or more orders by number and print what comes back (CLAIM DELTA CQ8).

Read-only: it calls `get_order_detail` exactly as the sync does (same signing, token and retry
path) and stores nothing. With no order number it uses a made-up one, to see what Shopee answers
for an unknown or mistyped SN. Buyer data is never printed: for each order only its number and
status are shown.

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.shopee_order_probe                     # made-up SN
    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.shopee_order_probe 2512030ABCDEFG 0000
    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.shopee_order_probe --times 2512030ABCDEFG   # its timestamps too

``--times`` (IMPLEMENTATION_PLAN T19.2) also asks for ``pay_time``, ``payment_method`` and
``pickup_done_time`` and prints, per order, its times (raw Unix seconds and on the business
clock), ``cod``, ``payment_method``, ``ship_by_date`` and ``days_to_ship``: what "our order
created" (the time an order became ready to ship) can be built from. Still no buyer data.

If the access token has expired, the call renews it like the server would (the new token is
stored in Redis, which the server shares).
"""

import argparse
import asyncio
import json
import sys
from typing import Any

from datetime import UTC, datetime

import aiohttp

from src.services import shopee_service
from src.services.redis_service import redis_mgr
from src.timezone import business_time

MADE_UP_SN = "991231ZZZZZZZZ"  # a date that never comes, so it can't be a real order
DETAIL_PATH = "/api/v2/order/get_order_detail"
# --times: the order fields printed (none is buyer data), and the optional ones to ask for.
TIME_FIELDS = ("create_time", "update_time", "pay_time", "pickup_done_time", "ship_by_date")
PLAIN_FIELDS = ("cod", "payment_method", "days_to_ship")
# The sync's own fields too, or the answer fails ShopeeResponse's validation (item_list,
# recipient_address and split_up are required there): seen on the first server run.
TIMES_OPTIONAL_FIELDS = (
    "recipient_address,note,item_list,split_up,shipping_carrier,package_list,"
    "pay_time,payment_method,pickup_done_time"
)


def clock(value: Any) -> Any:
    """Unix seconds as business time (ISO), so they read like Seller Centre; else as given."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return business_time(datetime.fromtimestamp(value, UTC)).isoformat(timespec="seconds")
    return value


def order_line(order: dict[str, Any], times: bool) -> dict[str, Any]:
    line: dict[str, Any] = {
        "order_sn": order.get("order_sn"),
        "order_status": order.get("order_status"),
    }
    if times:
        for key in TIME_FIELDS:
            if key in order:
                line[key] = order[key]
                line[f"{key}_at"] = clock(order[key])
        for key in PLAIN_FIELDS:
            if key in order:
                line[key] = order[key]
    return line


def summarize(raw: Any, times: bool = False) -> dict[str, Any]:
    """What is safe to print from a raw `get_order_detail` body: the envelope, and for each
    order only its number and status. Anything unexpected is shown by its keys only."""
    if not isinstance(raw, dict):
        return {"unexpected_body_type": type(raw).__name__}
    out: dict[str, Any] = {
        key: raw.get(key) for key in ("error", "message", "warning", "request_id") if key in raw
    }
    response = raw.get("response")
    if response is None:
        out["response"] = None
    elif isinstance(response, dict):
        orders = response.get("order_list")
        out["response_keys"] = sorted(response)
        if isinstance(orders, list):
            out["order_list"] = [
                order_line(o, times) if isinstance(o, dict) else type(o).__name__ for o in orders
            ]
    else:
        out["response_type"] = type(response).__name__
    return out


async def probe(order_sns: list[str], times: bool = False) -> dict[str, Any]:
    captured: list[Any] = []
    original = shopee_service.ShopeeResponse

    class Recording(original):  # type: ignore[valid-type, misc]
        @classmethod
        def model_validate(cls, obj, *args, **kwargs):
            captured.append(obj)
            return original.model_validate(obj, *args, **kwargs)

    shopee_service.ShopeeResponse = Recording  # read by shopee_request at call time
    session = aiohttp.ClientSession()
    shopee_service.shopee_client_session.session = session
    try:
        parsed = await shopee_service.shopee_request(
            path=DETAIL_PATH,
            params={
                "order_sn_list": ",".join(order_sns),
                "response_optional_fields": TIMES_OPTIONAL_FIELDS if times else "package_list",
            },
        )
    finally:
        shopee_service.ShopeeResponse = original
        await session.close()
        await redis_mgr.close()

    return {
        "asked": order_sns,
        # The last body is the answer after any token renewal; earlier ones are shown too.
        "bodies": [summarize(body, times) for body in captured],
        "parsed": parsed is not None,
        "would_be": verdict(parsed),
    }


def verdict(parsed: Any) -> str:
    """How fetch_chunk_details would treat this answer today."""
    if parsed is None:
        return "no usable answer (network, 429 or parse error; see the server log)"
    orders = getattr(parsed.response, "order_list", None)
    if parsed.error or not isinstance(orders, list):
        return f"502 shopee_fetch_failed (error={parsed.error!r})"
    return f"ok, {len(orders)} order(s)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("order_sn", nargs="*", help=f"order numbers (default: {MADE_UP_SN})")
    parser.add_argument("--times", action="store_true", help="also print each order's timestamps")
    args = parser.parse_args(argv)
    result = asyncio.run(probe(args.order_sn or [MADE_UP_SN], times=args.times))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["parsed"] else 1


if __name__ == "__main__":
    sys.exit(main())
