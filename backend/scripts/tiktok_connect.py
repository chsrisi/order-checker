"""Connect TikTok Shop: store the token pair and the shop (IMPLEMENTATION_PLAN T18.4, P-275).

    docker compose -f compose.yaml -f compose.prod.yaml exec server \\
        python -m scripts.tiktok_connect [--shop-id N]

1. The script prints the seller authorization link (it needs ``TIKTOK_SERVICE_ID``).
2. The shop owner opens it in a browser signed in to Seller Center and approves.
3. TikTok sends the browser to the app's redirect address with ``code`` and ``state``. Paste
   that whole address when asked; it isn't shown while you type. The code is single use and
   expires in 30 minutes.
4. The script checks ``state``, exchanges the code, reads the authorized shop and stores
   everything in Redis. It prints the shop and how many days the authorization lasts, never a
   token.

A Development Shop is authorized from the link its own console generates (finding F16): pass
``--dev-shop`` to skip printing our link; that redirect carries no ``state`` of ours.

Run it again to renew the authorization before it ends (about 90 days; devs are warned from 14
days before). Status: ``python -m scripts.tiktok_connect --status``.
"""

import argparse
import asyncio
import getpass
import secrets
import sys
import time
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

import aiohttp

from src.services import queries
from src.services.redis_service import redis_mgr
from src.services.tiktok.client import (
    TikTokClient,
    TikTokConfig,
    TikTokError,
    authorize_link,
)
from src.services.tiktok.tokens import TikTokAuth, TikTokTokens

ACTOR = "cli"


def code_from_redirect(address: str, expected_state: Optional[str]) -> str:
    """The ``code`` from the redirect address. With ``expected_state``, the address must carry
    the same ``state``: anything else may be someone else's authorization."""
    query = parse_qs(urlparse(address.strip()).query)
    code = (query.get("code") or [""])[0]
    if not code:
        raise SystemExit("The address has no code: paste the whole address TikTok sent you to")
    if expected_state is not None:
        state = (query.get("state") or [""])[0]
        if not secrets.compare_digest(state, expected_state):
            raise SystemExit("The address's state doesn't match this run's link: start again")
    return code


def describe(auth: TikTokAuth, now: float) -> str:
    return (
        f"Shop {auth.shop_name or '?'} (id {auth.shop_id}, region {auth.shop_region or '?'}); "
        f"access token {(auth.access_expires_at - now) / 86400:.1f} days, "
        f"authorization {auth.authorization_days_left(now):.1f} days left"
    )


async def _connect(
    config: TikTokConfig, code: str, shop_id: Optional[str], tokens: TikTokTokens
) -> TikTokAuth:
    async with aiohttp.ClientSession() as session:
        return await tokens.connect(TikTokClient(session, config), code, shop_id)


def main(
    argv: Optional[list[str]] = None,
    ask: Callable[[str], str] = getpass.getpass,
    tokens: Optional[TikTokTokens] = None,
) -> str:
    parser = argparse.ArgumentParser(description="Connect TikTok Shop (Tokopedia, TikTok Shop).")
    parser.add_argument("--shop-id", default=None, help="when more than one shop is authorized")
    parser.add_argument(
        "--dev-shop",
        action="store_true",
        help="the link came from the Development Shop console: don't print ours, no state check",
    )
    parser.add_argument("--status", action="store_true", help="show the stored authorization")
    args = parser.parse_args(argv)

    if tokens is None:
        redis_mgr.initialize()
        tokens = TikTokTokens(redis_mgr)

    if args.status:
        auth = asyncio.run(tokens.load())
        return describe(auth, time.time()) if auth else "TikTok Shop is not connected"

    try:
        config = TikTokConfig.load()
    except TikTokError as exc:
        raise SystemExit(str(exc)) from None

    state: Optional[str] = None
    if not args.dev_shop:
        if not config.service_id:
            raise SystemExit("TIKTOK_SERVICE_ID is empty: copy it from the app page")
        state = secrets.token_urlsafe(16)
        print("Open this link signed in to the shop's Seller Center and approve:\n")
        print(authorize_link(config.service_id, state) + "\n")
    code = code_from_redirect(ask("Address TikTok sent you to (hidden): "), state)

    inputs = {"shop_id": args.shop_id} if args.shop_id else None
    try:
        auth = asyncio.run(_connect(config, code, args.shop_id, tokens))
    except TikTokError as exc:
        queries.record_audit(
            ACTOR, "tiktok.connect", inputs=inputs, ok=False, result=str(exc.code or "failed")
        )
        raise SystemExit(f"Not connected: {exc}") from None
    queries.record_audit(ACTOR, "tiktok.connect", inputs={"shop_id": auth.shop_id})
    return "TikTok Shop connected. " + describe(auth, time.time())


if __name__ == "__main__":
    print(main())
    sys.exit(0)
