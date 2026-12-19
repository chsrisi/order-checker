import asyncio
import logging
import secrets
import time
from fastapi import APIRouter, Depends, Header, HTTPException

from ..models import (
    MessageResponse,
    ShopeeConfigResponse,
    ShopeeConfigUnlockRequest,
    ShopeeConfigUpdateRequest,
    ShopeeCodeExchange,
    ShopeeConnectionStatus,
    ShopeeIpStatus,
    TemporaryTokenResponse,
    User,
)
from ..permissions import Perm
from ..services.auth_service import require
from ..services.managers import redis_mgr, token_mgr, cache_mgr
from ..exceptions import DomainException
from ..services import queries, shopee_auth, shopee_ip, shopee_shop
from ..services.shopee_service import shopee_client_session
from ..services.auth_service import verify_password
from ..config import get_config_int, get_config_value

logger = logging.getLogger("backend.routers.admin_shopee")

SHOPEE_CONFIG_UNLOCK_TTL_SECONDS = get_config_int("SHOPEE_CONFIG_UNLOCK_TTL_SECONDS", 120)

# The tokens: devs only since T11.4 (DEV_SCOPE_DELTA DQ5); the IP stays with admins.
_credentials = require(Perm.SHOPEE_CREDENTIALS)

shopee_config_router = APIRouter(prefix="/shopee-config", tags=["shopee configuration"])


@shopee_config_router.post(
    "/unlock",
    response_model=TemporaryTokenResponse,
    summary="Unlock Shopee credentials",
    description="Re-authenticates the administrator and returns a separate temporary configuration token.",
    responses={
        401: {"description": "Incorrect admin password"},
        503: {"description": "Redis unavailable"},
    },
)
async def unlock_shopee_config(
    body: ShopeeConfigUnlockRequest,
    current_user: User = Depends(_credentials),
):
    if not verify_password(body.password, current_user.password_hash or ""):
        logger.warning(
            f"Shopee config unlock failed: Incorrect password for admin {current_user.username}"
        )
        raise HTTPException(status_code=401, detail="Incorrect password")

    config_token = secrets.token_hex(32)
    redis_key = f"cfg_token:{config_token}"
    try:
        await redis_mgr.set(redis_key, current_user.username, ex=SHOPEE_CONFIG_UNLOCK_TTL_SECONDS)
        logger.info(
            f"Admin {current_user.username} unlocked Shopee config view. Temporary token generated."
        )
    except Exception as exc:
        logger.exception("shopee_config_unlock_store_failed")
        raise HTTPException(status_code=503, detail="Redis connection failed") from exc

    return {"token": config_token, "expires_in": SHOPEE_CONFIG_UNLOCK_TTL_SECONDS}


# T5.1 / F-M18: the config-session token travels in a header, never in the URL (URLs end up
# in proxy logs and browser history).
CONFIG_TOKEN = Header(
    ...,
    alias="X-Config-Token",
    min_length=1,
    max_length=128,
    description="Token returned by POST /admin/shopee-config/unlock.",
)


@shopee_config_router.post(
    "/lock",
    response_model=MessageResponse,
    summary="Lock Shopee credentials",
    description="Immediately invalidates a temporary configuration session.",
)
async def lock_shopee_config(
    token: str = CONFIG_TOKEN,
    current_user: User = Depends(_credentials),
):
    redis_key = f"cfg_token:{token}"
    try:
        await redis_mgr.delete(redis_key)
        logger.info(f"Admin {current_user.username} manually locked Shopee config session.")
    except Exception:
        logger.exception("shopee_config_lock_delete_failed")

    return {"message": "Config locked successfully"}


@shopee_config_router.get(
    "/ip",
    response_model=ShopeeIpStatus,
    summary="The server's IP as Shopee sees it",
    description=(
        "Shopee Open API only accepts declared IPs. When Shopee refuses the server's IP "
        "(`source_ip_undeclared`), `undeclared_since` is set until a later call goes through; "
        "declare `ip` in the Shopee Open Platform. No unlock needed: it is not a credential. "
        "Live updates: the admin WebSocket frame `shopee_ip_update` carries `[this object]` on "
        "every change."
    ),
)
async def get_shopee_ip(current_user: User = Depends(require(Perm.SHOPEE_IP))):
    return await shopee_ip.status()


@shopee_config_router.get(
    "",
    response_model=ShopeeConfigResponse,
    summary="Read Shopee credentials",
    description="Returns credentials only when the temporary configuration token belongs to the current administrator.",
    responses={401: {"description": "Configuration session invalid or expired"}},
)
async def get_shopee_config(
    token: str = CONFIG_TOKEN,
    current_user: User = Depends(_credentials),
):
    redis_key = f"cfg_token:{token}"
    token_user = await redis_mgr.get(redis_key)
    if token_user != current_user.username:
        raise HTTPException(status_code=401, detail="Secure session expired or invalid")

    access_token = await token_mgr.get_token("ACCESS_TOKEN")
    refresh_token = await token_mgr.get_token("REFRESH_TOKEN")
    current_ip = await redis_mgr.get("shopee:current_ip")

    return {
        "access_token": access_token or "",
        "refresh_token": refresh_token or "",
        "current_ip": current_ip or "unknown",
    }


@shopee_config_router.post(
    "",
    response_model=MessageResponse,
    summary="Update Shopee credentials",
    description="Stores new tokens in Redis and resets synchronization circuit/cache state.",
    responses={401: {"description": "Configuration session invalid or expired"}},
)
async def save_shopee_config(
    body: ShopeeConfigUpdateRequest,
    token: str = CONFIG_TOKEN,
    current_user: User = Depends(_credentials),
):
    redis_key = f"cfg_token:{token}"
    token_user = await redis_mgr.get(redis_key)
    if token_user != current_user.username:
        raise HTTPException(status_code=401, detail="Secure session expired or invalid")

    await token_mgr.set_token("ACCESS_TOKEN", body.access_token)
    await token_mgr.set_token("REFRESH_TOKEN", body.refresh_token)
    await token_mgr.forget_issued()
    await token_mgr.drop_shop_info()

    cache_mgr.set_token_fatal(False)
    cache_mgr.invalidate()

    logger.info(f"Admin {current_user.username} updated Shopee credentials.")
    await asyncio.to_thread(queries.record_audit, current_user.username, "shopee.tokens.save")
    return {"message": "Config saved successfully"}


@shopee_config_router.post(
    "/exchange",
    response_model=MessageResponse,
    summary="Exchange a Shopee authorization code",
    description=(
        "After the shop owner authorized the app, Shopee's redirect carries a one-time `code`. "
        "This exchanges it for the first token pair and stores it like a save (T11.4). The "
        "tokens are never returned. 400 `shopee_code_rejected` (`error`), 502 "
        "`shopee_unreachable`, 503 `shopee_not_configured`. Audited."
    ),
    responses={401: {"description": "Configuration session invalid or expired"}},
)
async def exchange_shopee_code(
    body: ShopeeCodeExchange,
    token: str = CONFIG_TOKEN,
    current_user: User = Depends(_credentials),
):
    if await redis_mgr.get(f"cfg_token:{token}") != current_user.username:
        raise HTTPException(status_code=401, detail="Secure session expired or invalid")
    inputs = {"shop_id": body.shop_id} if body.shop_id else None
    try:
        await shopee_auth.exchange_code(body.code, body.shop_id, shopee_client_session.session)
    except DomainException as exc:
        await asyncio.to_thread(
            queries.record_audit,
            current_user.username,
            "shopee.code_exchange",
            inputs=inputs,
            ok=False,
            result=exc.code,
        )
        raise
    await asyncio.to_thread(
        queries.record_audit, current_user.username, "shopee.code_exchange", inputs=inputs
    )
    return {"message": "Shopee tokens saved"}


# Dev → Marketplaces, Shopee: the status beside TikTok's (`/admin/tiktok-connection`), same shape.
shopee_connection_router = APIRouter(prefix="/shopee-connection", tags=["shopee configuration"])

DAY = 86400
REFRESH_TOKEN_DAYS = 30


def _days(seconds: float) -> float:
    return round(max(0.0, seconds) / DAY, 2)


@shopee_connection_router.get(
    "",
    response_model=ShopeeConnectionStatus,
    summary="Shopee connection",
    description=(
        "The authorized shop (GetShopInfo, cached for a few hours) and how long the "
        "authorization and the tokens last. No unlock: no secret. A status read never refreshes "
        "a token; what Shopee cannot answer is null."
    ),
)
async def shopee_connection(_: User = Depends(_credentials)) -> ShopeeConnectionStatus:
    try:
        shopee_auth._config()
        configured = True
    except DomainException:
        configured = False
    access = await token_mgr.get_token("ACCESS_TOKEN")
    refresh = await token_mgr.get_token("REFRESH_TOKEN")
    connected = bool(access and refresh)
    reauth = cache_mgr.is_token_fatal()
    info = await shopee_shop.shop_info() if configured and connected and not reauth else None
    access_expires_at, refresh_issued_at = await token_mgr.issued()
    now = time.time()
    return ShopeeConnectionStatus(
        configured=configured,
        connected=connected,
        reauth_required=reauth,
        shop_id=get_config_value("SHOP_ID") or None,
        shop_name=(info.shop_name or None) if info else None,
        shop_region=(info.region or None) if info else None,
        authorization_days_left=_days(info.expire_time - now)
        if info and info.expire_time
        else None,
        refresh_days_left=(
            _days(refresh_issued_at + REFRESH_TOKEN_DAYS * DAY - now)
            if connected and refresh_issued_at
            else None
        ),
        access_days_left=_days(access_expires_at - now)
        if connected and access_expires_at
        else None,
    )
