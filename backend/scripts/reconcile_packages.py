"""Refetch the orders with several package rows and supersede the stale ones (T16.5, step 16).

A re-arranged Shopee shipment gets a new package number, and the old row stayed in
`marketplace.packages` before T16.3. This asks Shopee for every order that holds more than one
package row (the only ones that can carry a stale row) through the sync's own fetch and upsert,
so the packages are reconciled the same way as in a normal sync, and the order's status and
items are refreshed as a side effect. Nothing is deleted. Prints counts only, no buyer data.

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.reconcile_packages            # count only, no Shopee call
    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.reconcile_packages --confirm

Run it after the migration that adds `superseded_at`. Safe to repeat. A chunk that Shopee
fails to answer is reported and skipped, so run it again for those.
"""

import argparse
import asyncio
import sys
from typing import Any

import aiohttp

from src.services import queries, shopee_service
from src.services.redis_service import redis_mgr


async def reconcile(order_sns: list[str]) -> dict[str, Any]:
    """Fetch and store `order_sns` in chunks; returns the counts."""
    size = shopee_service.SHOPEE_ORDER_CHUNK_SIZE
    chunks = [order_sns[i : i + size] for i in range(0, len(order_sns), size)]
    before = await asyncio.to_thread(queries.count_superseded_packages)
    session = aiohttp.ClientSession()
    shopee_service.shopee_client_session.session = session
    try:
        outcomes = await asyncio.gather(
            *(shopee_service.fetch_chunk_details(chunk) for chunk in chunks),
            return_exceptions=True,
        )
    finally:
        await session.close()
        await redis_mgr.close()
    answered = [o for o in outcomes if not isinstance(o, BaseException)]
    failed = len(outcomes) - len(answered)
    if answered:
        await asyncio.to_thread(queries.sync_shopee_orders_to_db, answered)
    after = await asyncio.to_thread(queries.count_superseded_packages)
    return {
        "orders": len(order_sns),
        "chunks": len(chunks),
        "chunks_failed": failed,
        "superseded_before": before,
        "superseded_after": after,
        "newly_superseded": after - before,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--confirm", action="store_true", help="really refetch and store")
    args = parser.parse_args(argv)
    order_sns = queries.multi_package_order_sns()
    if not args.confirm:
        print(
            f"{len(order_sns)} order(s) with several packages would be refetched; re-run with --confirm"
        )
        return 2
    result = asyncio.run(reconcile(order_sns))
    for key, value in result.items():
        print(f"{key}: {value}")
    return 1 if result["chunks_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
