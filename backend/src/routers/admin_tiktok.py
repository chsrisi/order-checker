"""Dev → Marketplaces, TikTok Shop / Tokopedia (the console's form of ``scripts.tiktok_connect``).

The same flow as the script: our authorization link with a one-time ``state``, the seller
approves, TikTok sends the browser to the app's Redirect URL with ``code`` and ``state``; the
console sends that back (read from its own address when the Redirect URL points at the page, or
pasted), the server checks ``state``, exchanges the code, reads the shop and stores it. Devs
only, inside the same unlock window as the Shopee tokens (``X-Config-Token``). Never a token in
an answer; audited like the script (``tiktok.connect``).
"""

import asyncio
import logging
import secrets
import time
from typing import Optional
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, Depends, HTTPException

from ..exceptions import CodedHTTPException
from ..models import TikTokAuthLink, TikTokConnectionStatus, TikTokConnectRequest, User
from ..permissions import Perm
from ..services import queries
from ..services.auth_service import require
from ..services.managers import redis_mgr
from ..services.tiktok import sync as tiktok_sync
from ..services.tiktok.client import TikTokConfig, TikTokError, TikTokNotConfigured, authorize_link
from ..services.tiktok.tokens import DAY
from .admin_shopee import CONFIG_TOKEN

logger = logging.getLogger("backend.routers.admin_tiktok")

# TikTok's code works for 30 minutes; the state lives as long.
STATE_TTL_SECONDS = 30 * 60
STATE_KEY = "tiktok_auth_state:{}"

_credentials = require(Perm.SHOPEE_CREDENTIALS)
tiktok_connection_router = APIRouter(prefix="/tiktok-connection", tags=["tiktok connection"])


async def _unlocked(token: str, user: User) -> None:
    if await redis_mgr.get(f"cfg_token:{token}") != user.username:
        raise HTTPException(status_code=401, detail="Secure session expired or invalid")


def _config() -> Optional[TikTokConfig]:
    try:
        return TikTokConfig.load()
    except TikTokNotConfigured:
        return None


@tiktok_connection_router.get(
    "",
    response_model=TikTokConnectionStatus,
    summary="TikTok Shop connection",
    description="The connected shop and how long its authorization lasts. No unlock: no secret.",
)
async def tiktok_connection(_: User = Depends(_credentials)) -> TikTokConnectionStatus:
    config = _config()
    auth = await tiktok_sync.app_tokens().load()
    now = time.time()
    return TikTokConnectionStatus(
        configured=config is not None,
        service_id_set=bool(config and config.service_id),
        connected=auth is not None,
        shop_id=auth.shop_id if auth else None,
        shop_name=(auth.shop_name or None) if auth else None,
        shop_region=(auth.shop_region or None) if auth else None,
        access_days_left=round((auth.access_expires_at - now) / DAY, 1) if auth else None,
        authorization_days_left=round(auth.authorization_days_left(now), 1) if auth else None,
    )


@tiktok_connection_router.post(
    "/auth-link",
    response_model=TikTokAuthLink,
    summary="TikTok Shop seller authorization link",
    description=(
        "Our link with a one-time `state`, kept 30 minutes for this account. 409 "
        "`tiktok_service_id_missing` without `TIKTOK_SERVICE_ID`; 503 `tiktok_not_configured`."
    ),
    responses={401: {"description": "Configuration session invalid or expired"}},
)
async def tiktok_auth_link(
    token: str = CONFIG_TOKEN, current_user: User = Depends(_credentials)
) -> TikTokAuthLink:
    await _unlocked(token, current_user)
    config = _config()
    if config is None:
        raise CodedHTTPException(503, "TikTok Shop is not configured", "tiktok_not_configured")
    if not config.service_id:
        raise CodedHTTPException(409, "TIKTOK_SERVICE_ID is empty", "tiktok_service_id_missing")
    state = secrets.token_urlsafe(16)
    await redis_mgr.set(STATE_KEY.format(state), current_user.username, ex=STATE_TTL_SECONDS)
    return TikTokAuthLink(
        url=authorize_link(config.service_id, state), expires_in=STATE_TTL_SECONDS
    )


def code_and_state(body: TikTokConnectRequest) -> tuple[str, Optional[str]]:
    """``code`` and ``state`` from the pasted address, else from the fields."""
    code, state = (body.code or "").strip(), (body.state or "").strip() or None
    if body.address and body.address.strip():
        query = parse_qs(urlparse(body.address.strip()).query)
        code = (query.get("code") or [""])[0].strip()
        state = (query.get("state") or [""])[0].strip() or None
    if not code:
        raise CodedHTTPException(400, "The address has no code", "tiktok_code_missing")
    return code, state


async def _take_state(state: Optional[str], username: str) -> bool:
    """The state was made for this account and is used once."""
    if not state:
        return False
    key = STATE_KEY.format(state)
    owner = await redis_mgr.get(key)
    if owner is None or not secrets.compare_digest(owner, username):
        return False
    await redis_mgr.delete(key)
    return True


@tiktok_connection_router.post(
    "/connect",
    response_model=TikTokConnectionStatus,
    summary="Connect TikTok Shop with the seller's authorization",
    description=(
        "Exchanges the `code` from TikTok's redirect and stores the shop, as "
        "`scripts.tiktok_connect` does. 400 `tiktok_code_missing`, `tiktok_state_mismatch` "
        "(not this account's link, used, or older than 30 minutes; start again), "
        "`tiktok_connect_failed` (TikTok refused: the code is used or expired, several shops "
        "without `shop_id`, …). Audited."
    ),
    responses={401: {"description": "Configuration session invalid or expired"}},
)
async def tiktok_connect(
    body: TikTokConnectRequest,
    token: str = CONFIG_TOKEN,
    current_user: User = Depends(_credentials),
) -> TikTokConnectionStatus:
    await _unlocked(token, current_user)
    code, state = code_and_state(body)
    if not body.dev_shop and not await _take_state(state, current_user.username):
        raise CodedHTTPException(
            400, "The address is not from this account's current link", "tiktok_state_mismatch"
        )
    inputs = {"shop_id": body.shop_id} if body.shop_id else None
    try:
        auth = await tiktok_sync.app_tokens().connect(
            tiktok_sync.app_client(), code, body.shop_id or None
        )
    except TikTokError as exc:
        await asyncio.to_thread(
            queries.record_audit,
            current_user.username,
            "tiktok.connect",
            inputs=inputs,
            ok=False,
            result=str(exc.code or "failed"),
        )
        if isinstance(exc, TikTokNotConfigured):
            raise CodedHTTPException(503, str(exc), "tiktok_not_configured") from None
        raise CodedHTTPException(
            400, str(exc), "tiktok_connect_failed", params={"reason": str(exc)}
        ) from None
    await asyncio.to_thread(
        queries.record_audit,
        current_user.username,
        "tiktok.connect",
        inputs={"shop_id": auth.shop_id},
    )
    logger.info("tiktok_connected_from_console", extra={"event": "tiktok.connect.console"})
    return await tiktok_connection(current_user)
