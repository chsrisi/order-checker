"""Shopee's first token pair (T11.4, DEV_SCOPE_DELTA DQ5-DQ6; the legacy
``docs/archive/legacy/shopee_get_token.py``).

After the shop owner authorizes the app, Shopee redirects with a one-time ``code``. The dev
pastes it in the console (or runs ``scripts.shopee_get_token``); this exchanges it at
``/api/v2/auth/token/get`` and stores the pair in Redis exactly like a manual save. The tokens
are never returned, printed or logged.
"""

import hashlib
import hmac
import logging
import time
from typing import cast
from urllib.parse import urlencode

import aiohttp

from ..config import get_config_value
from ..exceptions import DomainException
from ..models import ShopeeTokenResponse
from . import shopee_ip
from .managers import cache_mgr, token_mgr

logger = logging.getLogger("backend.services.shopee_auth")

TOKEN_PATH = "/api/v2/auth/token/get"
AUTH_PATH = "/api/v2/shop/auth_partner"


def _config() -> tuple[str, int, str, int]:
    host = get_config_value("SHOPEE_URL")
    partner_id = get_config_value("PARTNER_ID")
    partner_key = get_config_value("PARTNER_KEY")
    shop_id = get_config_value("SHOP_ID")
    if not (host and partner_id and partner_key and shop_id):
        raise DomainException(
            status_code=503,
            detail="SHOPEE_URL, PARTNER_ID, PARTNER_KEY and SHOP_ID must be configured",
            code="shopee_not_configured",
        )
    return host.rstrip("/"), int(partner_id), cast(str, partner_key), int(shop_id)


def sign(partner_key: str, partner_id: int, path: str, timest: int) -> str:
    """Shopee's public-API signature: HMAC-SHA256 of ``partner_id + path + timestamp``."""
    base = f"{partner_id}{path}{timest}".encode()
    return hmac.new(partner_key.encode(), base, hashlib.sha256).hexdigest()


def auth_link(redirect: str, now: int | None = None) -> str:
    """The shop-authorization URL; Shopee sends the owner back to ``redirect`` with ``code``
    and ``shop_id`` in the query. Signed links expire after a few minutes on Shopee's side."""
    host, partner_id, partner_key, _ = _config()
    timest = now if now is not None else int(time.time())
    query = urlencode(
        {
            "partner_id": partner_id,
            "timestamp": timest,
            "sign": sign(partner_key, partner_id, AUTH_PATH, timest),
            "redirect": redirect,
        }
    )
    return f"{host}{AUTH_PATH}?{query}"


async def _post(session: aiohttp.ClientSession, url: str, body: dict) -> dict:
    async with session.post(url, json=body, headers={"Content-Type": "application/json"}) as resp:
        return await resp.json()


async def exchange_code(code: str, shop_id: int | None = None, session=None) -> None:
    """Exchange ``code`` for the shop's first token pair and store it (like a save: the stopped
    sync is cleared and the next sync uses it). ``session``: the app's aiohttp session; the
    script passes none and a short-lived one is used."""
    host, partner_id, partner_key, configured_shop = _config()
    timest = int(time.time())
    url = (
        f"{host}{TOKEN_PATH}?partner_id={partner_id}&timestamp={timest}"
        f"&sign={sign(partner_key, partner_id, TOKEN_PATH, timest)}"
    )
    body = {"code": code, "shop_id": shop_id or configured_shop, "partner_id": partner_id}
    try:
        if session is None:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as own:
                raw = await _post(own, url, body)
        else:
            raw = await _post(session, url, body)
    except Exception as exc:
        logger.error(f"Shopee code exchange failed: {type(exc).__name__}")
        raise DomainException(
            status_code=502, detail="Shopee could not be reached", code="shopee_unreachable"
        ) from exc

    ret = ShopeeTokenResponse.model_validate(raw)
    await shopee_ip.note_response(ret.error, ret.message)
    if ret.error or not (ret.access_token and ret.refresh_token):
        logger.warning(
            "shopee_code_rejected",
            extra={
                "event": "shopee.code.rejected",
                "error": ret.error,
                "request_id": ret.request_id,
            },
        )
        raise DomainException(
            status_code=400,
            detail=f"Shopee refused the code: {ret.error or 'no tokens'} {ret.message or ''}".strip(),
            code="shopee_code_rejected",
            params={"error": ret.error or "no_tokens"},
        )
    await token_mgr.set_token("ACCESS_TOKEN", ret.access_token)
    await token_mgr.set_token("REFRESH_TOKEN", ret.refresh_token)
    await token_mgr.note_issued(ret.expire_in, time.time())
    await token_mgr.drop_shop_info()
    cache_mgr.set_token_fatal(False)
    cache_mgr.invalidate()
    logger.warning("shopee_tokens_from_code", extra={"event": "shopee.code.exchanged"})
