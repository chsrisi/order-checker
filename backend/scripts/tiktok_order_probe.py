"""Ask TikTok Shop for orders and print their status and timestamps (IMPLEMENTATION_PLAN T19.2).

Read-only, stores nothing, prints no buyer data: for each order its id, marketplace (Tokopedia or
TikTok Shop), status, whether it is cash on delivery, and its times (raw Unix seconds and on the
business clock). What "our order created" (the time an order became ready to ship, *awaiting
shipment*) can be built from (CONSOLE_COMPACT_SPEC §3.6, P-290).

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.tiktok_order_probe 579000000000000001 579000000000000002
    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.tiktok_order_probe --awaiting 5     # the 5 most recently updated
                                                              # orders awaiting shipment

Uses the stored authorization like the sync does (a token due for renewal is renewed and stored).
Works whatever ``TIKTOK_SYNC`` is set to.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from typing import Any

import aiohttp

from src.services.redis_service import redis_mgr
from src.services.tiktok.client import TikTokClient, TikTokConfig, TikTokError
from src.services.tiktok.tokens import TikTokTokens
from src.timezone import business_time

AWAITING = "AWAITING_SHIPMENT"
TIME_FIELDS = (
    "create_time",
    "paid_time",
    "update_time",
    "rts_time",
    "rts_sla_time",
    "collection_time",
    "cancel_time",
)
PLAIN_FIELDS = ("status", "commerce_platform", "is_cod", "delivery_option_name")


def clock(value: Any) -> Any:
    """Unix seconds as business time (ISO), so they read like Seller Centre; else as given."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return business_time(datetime.fromtimestamp(value, UTC)).isoformat(timespec="seconds")
    return value


def order_line(order: dict[str, Any]) -> dict[str, Any]:
    """What is safe to print from one order: no recipient, address, buyer message or name."""
    line: dict[str, Any] = {"id": order.get("id")}
    for key in PLAIN_FIELDS:
        if key in order:
            line[key] = order[key]
    for key in TIME_FIELDS:
        if key in order:
            line[key] = order[key]
            line[f"{key}_at"] = clock(order[key])
    return line


async def probe(ids: list[str], awaiting: int) -> dict[str, Any]:
    redis_mgr.initialize()
    try:
        async with aiohttp.ClientSession() as session:
            client = TikTokClient(session, TikTokConfig.load())
            auth = await TikTokTokens(redis_mgr).current(client)
            asked = list(ids)
            if awaiting:
                page = await client.search_orders(
                    auth.access_token,
                    auth.shop_cipher,
                    {"order_status": AWAITING},
                    page_size=awaiting,
                )
                asked += [str(o.get("id")) for o in page.get("orders") or [] if o.get("id")]
            found = await client.get_orders(auth.access_token, auth.shop_cipher, asked[:50])
    finally:
        await redis_mgr.close()
    seen = {str(o.get("id")) for o in found}
    return {
        "asked": asked,
        "not_found": [i for i in asked if i not in seen],
        "orders": [order_line(o) for o in found],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("order_id", nargs="*", help="TikTok Shop / Tokopedia order ids (18 digits)")
    parser.add_argument(
        "--awaiting",
        type=int,
        default=0,
        metavar="N",
        help="also the N most recently updated orders awaiting shipment (at most 50)",
    )
    args = parser.parse_args(argv)
    if not args.order_id and not args.awaiting:
        parser.error("give order ids, or --awaiting N")
    try:
        result = asyncio.run(probe(args.order_id, min(max(args.awaiting, 0), 50)))
    except (TikTokError, ValueError) as exc:
        print(f"failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
