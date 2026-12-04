"""Exchange a Shopee authorization code for the first token pair (IMPLEMENTATION_PLAN T11.4,
DEV_SCOPE_DELTA DQ5-DQ6; replaces ``docs/archive/legacy/shopee_get_token.py``).

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.shopee_get_token <code> [--shop-id N]

The code comes from Shopee's redirect after the shop owner authorized the app (the console's
Dev → Shopee builds that link). The pair goes straight into Redis, like a save in the console;
nothing is printed but "saved". The running server reads the new tokens on its next Shopee call.
If its sync had stopped after a token error, save from the console instead, or restart the
server: the stopped state lives in the server's memory, not in Redis.
"""

import argparse
import asyncio
import sys

from src.exceptions import DomainException
from src.services import queries, shopee_auth
from src.services.redis_service import redis_mgr

ACTOR = "cli"


def main(argv: list[str] | None = None) -> str:
    parser = argparse.ArgumentParser(description="Exchange a Shopee auth code for tokens.")
    parser.add_argument("code", help="the code from Shopee's authorization redirect")
    parser.add_argument("--shop-id", type=int, default=None, help="defaults to SHOP_ID")
    args = parser.parse_args(argv)

    redis_mgr.initialize()
    inputs = {"shop_id": args.shop_id} if args.shop_id else None
    try:
        asyncio.run(shopee_auth.exchange_code(args.code, args.shop_id))
    except DomainException as exc:
        queries.record_audit(
            ACTOR, "shopee.code_exchange", inputs=inputs, ok=False, result=exc.code
        )
        raise SystemExit(str(exc.detail)) from exc
    queries.record_audit(ACTOR, "shopee.code_exchange", inputs=inputs)
    return "Shopee tokens saved"


if __name__ == "__main__":
    print(main())
    sys.exit(0)
