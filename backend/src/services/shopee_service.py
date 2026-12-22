import asyncio
import hashlib
import hmac
import logging
import re
import time
from typing import Any, Optional, cast
import aiohttp
from fastapi import HTTPException

from ..exceptions import CodedHTTPException, DomainException

from .managers import token_mgr, cache_mgr, conn_mgr
from ..config import get_config_value, get_config_int, get_config_float, get_config_bool
from ..models import (
    ShopeeResponse,
    ShopeeTokenResponse,
    ShpOrderList,
    OrderListT,
    ShpMassTrackingNumber,
    ShpOrderDetails,
    MarketplaceOrder,
    ShopeeOrderResponse,
    WSMessageType,
)
from ..timezone import SHOPEE_AUTO_SYNC_PAUSE, in_daily_window
from ..permissions import Perm, has
from . import queries, shopee_ip
from .order_payload import build_order_responses
from .tiktok import sync as tiktok_sync

logger = logging.getLogger("backend.services.shopee")

# What a Shopee order number looks like: YYMMDD + 8 letters and digits, 14 characters (F35,
# P-281). A scan that doesn't match is never sent to Shopee by the claim lookup (P-57).
ORDER_SN_SHAPE = re.compile(r"\d{6}[0-9A-Z]{8}")
# Another marketplace's order number: TikTok Shop's are 18 digits, Shopee's 14 characters (F35).
FOREIGN_ORDER_SN = re.compile(r"\d{15,}")
# Shopee's answer for an order number it doesn't know (SHOPEE_CLAIM_DELTA CQ8).
SHOPEE_NOT_FOUND_ERRORS = frozenset({"error_not_found"})


class ShopeeFetchFailed(CodedHTTPException):
    """502 ``shopee_fetch_failed`` that keeps Shopee's own error code, if it gave one."""

    def __init__(self, detail: str, shopee_error: Optional[str] = None):
        super().__init__(status_code=502, detail=detail, code="shopee_fetch_failed")
        self.shopee_error = shopee_error


SHOPEE_MAX_CONCURRENCY = get_config_int("SHOPEE_MAX_CONCURRENCY", 5)
SHOPEE_MAX_RETRIES = get_config_int("SHOPEE_MAX_RETRIES", 3)
SHOPEE_BACKOFF_DELAY = get_config_float("SHOPEE_BACKOFF_DELAY", 1.5)
SHOPEE_PAGE_SIZE = get_config_int("SHOPEE_PAGE_SIZE", 100)
SHOPEE_ORDER_CHUNK_SIZE = get_config_int("SHOPEE_ORDER_CHUNK_SIZE", 50)
SHOPEE_PACKAGE_CHUNK_SIZE = get_config_int("SHOPEE_PACKAGE_CHUNK_SIZE", 50)
SHOPEE_SYNC_WINDOW_DAYS = get_config_int("SHOPEE_SYNC_WINDOW_DAYS", 2)
# V2_ORDERS_DELTA Q48: background sync interval in seconds; 0 turns it off.
SHOPEE_AUTO_SYNC_SECONDS = get_config_int("SHOPEE_AUTO_SYNC_SECONDS", 300)
MOCK_ORDER_BYPASS = get_config_bool("MOCK_ORDER_BYPASS", False)


# Global session container to avoid circular imports with 'app'
class ShopeeClientSession:
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None


shopee_client_session = ShopeeClientSession()

TOKEN_REFRESH_LOCK = asyncio.Lock()
SHOPEE_SEMAPHORE = asyncio.Semaphore(SHOPEE_MAX_CONCURRENCY)


async def refresh_shopee_token() -> tuple[str, str] | tuple[None, None]:
    logger.info("[TOKEN SYSTEM] Attempting to refresh Shopee access token...")
    shop_id_env = get_config_value("SHOP_ID")
    partner_id_env = get_config_value("PARTNER_ID")
    partner_key_env = get_config_value("PARTNER_KEY")
    refresh_token = await token_mgr.get_token("REFRESH_TOKEN")

    if not all([shop_id_env, partner_id_env, partner_key_env, refresh_token]):
        logger.error(
            "[TOKEN SYSTEM] Missing Shopee environment variables/secrets/tokens for token refresh"
        )
        return None, None

    shop_id = int(cast(str, shop_id_env))
    partner_id = int(cast(str, partner_id_env))
    partner_key = cast(str, partner_key_env).encode()

    timest = int(time.time())
    host = get_config_value("SHOPEE_URL")
    path = "/api/v2/auth/access_token/get"
    body = {
        "shop_id": shop_id,
        "refresh_token": refresh_token,
        "partner_id": partner_id,
    }

    tmp_base_string = f"{partner_id}{path}{timest}"
    base_string = tmp_base_string.encode()
    sign = hmac.new(partner_key, base_string, hashlib.sha256).hexdigest()
    url = f"{host}{path}?partner_id={partner_id}&timestamp={timest}&sign={sign}"

    headers = {"Content-Type": "application/json"}
    try:
        if shopee_client_session.session is None:
            raise RuntimeError("Shopee aiohttp session not initialized")
        async with shopee_client_session.session.post(url, json=body, headers=headers) as resp:
            ret = ShopeeTokenResponse.model_validate(await resp.json())
            await shopee_ip.note_response(ret.error, ret.message)

            if ret.error:
                logger.error(
                    f"[TOKEN SYSTEM FAILED] Shopee Auth Server rejected refresh token: {ret.error} - {ret.message} (ReqID: {ret.request_id})"
                )
                return None, None

            if ret.access_token and ret.refresh_token:
                await token_mgr.set_token("ACCESS_TOKEN", ret.access_token)
                await token_mgr.set_token("REFRESH_TOKEN", ret.refresh_token)
                await token_mgr.note_issued(ret.expire_in, time.time())
                logger.info(
                    "[TOKEN SYSTEM SUCCESS] Shopee tokens successfully updated in Redis keystore."
                )
                return ret.access_token, ret.refresh_token

    except Exception as e:
        logger.error(
            "[TOKEN SYSTEM EXCEPTION] Exception during Shopee token refresh network call: "
            f"{type(e).__name__}: {redact(e)}"
        )
        return None, None

    return None, None


async def shopee_request(
    path: str,
    params: Optional[dict[str, Any]] = None,
    body: Optional[dict[str, Any]] = None,
    method: str = "GET",
    retry_on_expiry: bool = True,
    max_429_retries: Optional[int] = None,
    model: type[ShopeeResponse] = ShopeeResponse,
) -> Optional[ShopeeResponse]:
    """``model``: a ShopeeResponse subclass for answers with top-level fields (GetShopInfo)."""

    # 1. Top-Level Circuit Breaker Check
    if cache_mgr.is_token_fatal():
        logger.critical(
            f"[CIRCUIT BREAKER] Aborting request to {path}. Token infrastructure is flagged as completely dead."
        )
        raise CodedHTTPException(  # circuit open (F-M4): unavailable until re-authorized
            status_code=503,
            detail="Shopee API authentication infrastructure is broken. Re-authorization required.",
            code="shopee_reauth_required",
        )

    retries_limit = max_429_retries if max_429_retries is not None else SHOPEE_MAX_RETRIES
    backoff_delay = SHOPEE_BACKOFF_DELAY  # Starting delay for 429 backoff

    for attempt in range(retries_limit + 1):
        host = get_config_value("SHOPEE_URL")
        partner_id = get_config_value("PARTNER_ID")
        partner_key = get_config_value("PARTNER_KEY")
        shop_id = get_config_value("SHOP_ID")
        access_token = await token_mgr.get_token("ACCESS_TOKEN")

        if host is None:
            logger.error("Shopee host URL is missing.")
            return None
        if partner_id is None:
            logger.error("Shopee PARTNER_ID is missing.")
            return None
        if partner_key is None:
            logger.error("Shopee PARTNER_KEY is missing.")
            return None
        if shop_id is None:
            logger.error("Shopee SHOP_ID is missing.")
            return None
        if access_token is None:
            logger.error("Shopee ACCESS_TOKEN is not initialized.")
            return None

        timest = int(time.time())
        tmp_base_string = f"{partner_id}{path}{timest}{access_token}{shop_id}"
        base_string = tmp_base_string.encode()
        sign = hmac.new(partner_key.encode(), base_string, hashlib.sha256).hexdigest()

        query_params = {
            "partner_id": partner_id,
            "timestamp": timest,
            "access_token": access_token,
            "shop_id": shop_id,
            "sign": sign,
        }
        if params:
            query_params.update(params)

        url = f"{host}{path}"
        headers = {"Content-Type": "application/json"}

        logger.debug(
            "shopee_request_enqueued",
            extra={"event": "shopee.request.enqueued", "method": method, "path": path},
        )

        try:
            if shopee_client_session.session is None:
                raise RuntimeError("Shopee aiohttp session not initialized")

            if method.upper() == "GET":
                req_coro = shopee_client_session.session.get(
                    url, params=query_params, headers=headers
                )
            else:
                req_coro = shopee_client_session.session.post(
                    url, params=query_params, json=body, headers=headers
                )

            async with req_coro as resp:
                # Handle Gateway 429 errors
                if resp.status == 429:
                    if attempt < retries_limit:
                        logger.warning(
                            f"[429 TOO MANY REQUESTS] Gateway rate limit hit on {path}. Retrying in {backoff_delay}s... (Attempt {attempt + 1}/{retries_limit})"
                        )
                        await asyncio.sleep(backoff_delay)
                        backoff_delay *= 2
                        continue
                    else:
                        logger.error(
                            f"[429 EXHAUSTED] Max retries reached for rate limit on path: {path}"
                        )
                        return None

                ret = model.model_validate(await resp.json())
                await shopee_ip.note_response(ret.error, ret.message)

                if ret.error:
                    logger.error(
                        f"[SHOPEE API ERROR] {ret.error} - {ret.message} (ReqID: {ret.request_id})"
                    )

                    # Handle Payload-level Rate Limits
                    if ret.error in ["request_limit_exceeded", "frequency_limited"]:
                        if attempt < retries_limit:
                            logger.warning(
                                f"[429 API LIMIT] Application rate limit '{ret.error}' on {path}. Retrying in {backoff_delay}s..."
                            )
                            await asyncio.sleep(backoff_delay)
                            backoff_delay *= 2
                            continue
                        return ret

                    # Token Expiry handling with Double-Checked Locks and Circuit Breaking
                    if retry_on_expiry and ret.error in [
                        "invalid_access_token",
                        "invalid_acceess_token",
                        "error_access_token",
                    ]:
                        logger.warning(
                            f"[TOKEN EXPIRED] Detected expired token on task executing {path}."
                        )

                        async with TOKEN_REFRESH_LOCK:
                            # Worker check 1: Did a previous worker fail catastrophically while we were waiting?
                            if cache_mgr.is_token_fatal():
                                logger.critical(
                                    f"[FAIL FAST] Worker on {path} woke up and detected fatal token state. Aborting."
                                )
                                raise CodedHTTPException(
                                    status_code=503,
                                    detail="Shopee authentication token refresh failed globally.",
                                    code="shopee_reauth_required",
                                )

                            # Worker check 2: Are we the chosen one to execute the refresh?
                            current_at = await token_mgr.get_token("ACCESS_TOKEN")
                            if current_at == access_token:
                                logger.info(
                                    "[TOKEN REFRESH] Lock acquired. Executing token renewal..."
                                )
                                new_at, _ = await refresh_shopee_token()

                                if not new_at:
                                    logger.critical(
                                        "[FATAL AUTH FAILURE] Refresh token is invalid/expired! Tripping circuit breaker."
                                    )
                                    cache_mgr.set_token_fatal()
                                    raise CodedHTTPException(
                                        status_code=503,
                                        detail="Shopee Refresh Token has expired or is invalid. Manual merchant re-auth required.",
                                        code="shopee_reauth_required",
                                    )
                            else:
                                logger.info(
                                    "[TOKEN REFRESH SKIPPED] Token was already successfully updated by a concurrent worker."
                                )

                        logger.info(
                            f"[RETRYING REQUEST] Re-executing {path} with the active token configuration."
                        )
                        return await shopee_request(
                            path, params, body, method, retry_on_expiry=False, model=model
                        )

                logger.debug(f"[REQ SUCCESS] {path} | ReqID: {ret.request_id}")
                return ret

        except HTTPException:
            raise
        except Exception as e:
            # No exc_info: the traceback repr would carry the signed URL.
            logger.error(
                f"[EXCEPTION] Critical error during Shopee call to {path}: "
                f"{type(e).__name__}: {redact(e)}"
            )
            return None

    return None


_URL_QUERY = re.compile(r"(https?://[^\s'\"?]+)\?[^\s'\"]*")
_SECRET_PARAM = re.compile(
    r"\b(access_token|refresh_token|sign|partner_key|code)=[^&\s'\"]+", re.IGNORECASE
)


def redact(value: object) -> str:
    """Strip query strings and credential parameters before text reaches the logs (F-H9).

    aiohttp errors embed the full request URL, which for Shopee carries ``access_token``
    and ``sign``. Log the exception type, path and Shopee request id instead.
    """
    text = str(value)
    text = _URL_QUERY.sub(r"\1?<redacted>", text)
    return _SECRET_PARAM.sub(r"\1=<redacted>", text)


async def fetch_sns_for_status(status: str, time_from: int, now: int) -> list[str]:
    """Worker to fetch order SNs for a specific status with pagination."""
    cursor = ""
    status_sns = []

    while True:
        params: dict[str, Any] = {
            "page_size": SHOPEE_PAGE_SIZE,
            "time_range_field": "create_time",
            "time_from": time_from,
            "time_to": now,
            "order_status": status,
        }
        if cursor:
            params["cursor"] = cursor

        async with SHOPEE_SEMAPHORE:
            shopee_resp = await shopee_request(
                path="/api/v2/order/get_order_list",
                params=params,
            )

        if (
            not shopee_resp
            or shopee_resp.error
            or not isinstance(shopee_resp.response, ShpOrderList)
        ):
            raise CodedHTTPException(  # upstream failure (F-M4)
                status_code=502,
                detail=f"Failed to fetch {status} orders from Shopee",
                code="shopee_fetch_failed",
            )

        resp_data = shopee_resp.response
        status_sns.extend(item.order_sn for item in resp_data.order_list)

        if not resp_data.more:
            break
        cursor = resp_data.next_cursor or ""

    return status_sns


async def fetch_chunk_details(
    chunk: list[str],
) -> tuple[list[ShpOrderDetails], dict[str, tuple[str, str | None]], set[str]]:
    """Worker to fetch details and tracking numbers for a chunk of 50 orders.

    A number that can't be Shopee's is left out (P-272): one unknown number may fail the request
    for the whole chunk. The callers already ask for Shopee's orders only; this is the last guard.
    """
    foreign = [sn for sn in chunk if FOREIGN_ORDER_SN.fullmatch(sn)]
    if foreign:
        logger.error(
            "shopee_foreign_order_sn",
            extra={"event": "shopee.foreign_order_sn", "order_sns": foreign},
        )
        chunk = [sn for sn in chunk if sn not in foreign]
    if not chunk:
        return [], {}, set()
    sn_str = ",".join(chunk)

    async with SHOPEE_SEMAPHORE:
        detail_resp = await shopee_request(
            path="/api/v2/order/get_order_detail",
            params={
                "order_sn_list": sn_str,
                "response_optional_fields": "recipient_address,note,item_list,split_up,shipping_carrier,package_list,pay_time",
            },
        )

    if (
        not detail_resp
        or detail_resp.error
        or not isinstance(detail_resp.response, OrderListT)
        or not isinstance(detail_resp.response.order_list, list)
    ):
        shopee_error = detail_resp.error if detail_resp else None
        logger.error(
            "shopee_order_chunk_failed",
            extra={
                "event": "shopee.order_chunk.failed",
                "order_count": len(chunk),
                "shopee_error": shopee_error,
                "shopee_message": redact(detail_resp.message) if detail_resp else None,
            },
        )
        # F-M3: a failed chunk must not count as synced; sync_shopee_orders stores the other
        # chunks, skips mark_synced and reports 502.
        raise ShopeeFetchFailed("Failed to fetch order details from Shopee", shopee_error)

    order_details_list = detail_resp.response.order_list

    # Prepare batch tracking payload
    processed_packages = [
        {"package_number": pkg.package_number}
        for detail in order_details_list
        if detail.order_status != "READY_TO_SHIP" and detail.package_list
        for pkg in detail.package_list
    ]

    tracking_map = {}
    fail_pkgs = set()

    if processed_packages:
        max_packages_per_req = SHOPEE_PACKAGE_CHUNK_SIZE
        for i in range(0, len(processed_packages), max_packages_per_req):
            package_chunk = processed_packages[i : i + max_packages_per_req]
            async with SHOPEE_SEMAPHORE:
                tracking_resp = await shopee_request(
                    path="/api/v2/logistics/get_mass_tracking_number",
                    method="POST",
                    body={"package_list": package_chunk},
                )

            if not (
                tracking_resp
                and not tracking_resp.error
                and isinstance(tracking_resp.response, ShpMassTrackingNumber)
            ):
                # Keep the stored tracking numbers of these packages rather than nulling them.
                fail_pkgs.update(p["package_number"] for p in package_chunk)
                continue
            for success_item in tracking_resp.response.success_list:
                tracking_map[success_item.package_number] = (
                    success_item.tracking_number,
                    success_item.pickup_code,
                )
            for fail_item in tracking_resp.response.fail_list:
                fail_pkgs.add(fail_item.package_number)

    return order_details_list, tracking_map, fail_pkgs


def build_shopee_order_responses(orders: list[MarketplaceOrder]) -> list[ShopeeOrderResponse]:
    """Batched payloads for many orders (T4.5): bounded queries, independent of len(orders)."""
    with queries.get_db() as db:
        return build_order_responses(db, orders)


def build_shopee_order_response(order: MarketplaceOrder) -> ShopeeOrderResponse:
    return build_shopee_order_responses([order])[0]


def _orders_visible_to(username: str, scope: str) -> list[ShopeeOrderResponse]:
    """Operators see only their own claimed orders, as on the WebSocket (A-9, F-M7)."""
    orders = (
        queries.get_all_shopee_order_data()
        if has(scope, Perm.CONSOLE)
        else queries.get_shopee_order_data(username)
    )
    return build_shopee_order_responses(orders)


async def sync_shopee_orders(
    refresh: bool, username: Optional[str], scope: str = "client"
) -> list[ShopeeOrderResponse]:
    """Sync from Shopee unless the cache is fresh, then return the caller's orders.

    ``username`` is None for the background auto-sync: admins get the frame, nobody else.
    """
    start_time = time.perf_counter()
    # P-56: a refresh needs a sync that started after it was asked. One that was already running
    # when it arrived may have read the order list before the worker's order appeared.
    asked = time.monotonic()

    if refresh:
        cache_mgr.invalidate()
    elif cache_mgr.is_valid():
        return await asyncio.to_thread(_orders_visible_to, username, scope)  # ty: ignore[invalid-argument-type]  # username is None only for the console scope

    async with cache_mgr.lock:
        if cache_mgr.synced_since(asked) if refresh else cache_mgr.is_valid():
            return await asyncio.to_thread(_orders_visible_to, username, scope)  # ty: ignore[invalid-argument-type]  # username is None only for the console scope
        started = time.monotonic()

        now = int(time.time())
        time_from = now - (SHOPEE_SYNC_WINDOW_DAYS * 24 * 60 * 60)
        STATUSES = ["READY_TO_SHIP", "PROCESSED", "SHIPPED", "COMPLETED", "CANCELLED"]

        # ==============================================================================
        # MOCK-DATA BYPASS
        # ==============================================================================
        # The Shopee fetch is wrapped in a try/except block. When MOCK_ORDER_BYPASS is
        # enabled (MOCK_ORDER_BYPASS=1/true), an offline or failed Shopee API does not
        # raise an exception or block serving orders from the database. This keeps the
        # synthetic orders (seeded via `python -m scripts.seed_dev`)
        # visible on both the client (WebSocket) and admin (HTTP) paths even when the
        # Shopee API is unreachable. sync_shopee_orders_to_db only ever inserts/updates
        # API orders and never deletes, so the unique mock order_sn survives syncs.
        #
        # When MOCK_ORDER_BYPASS is disabled (MOCK_ORDER_BYPASS=0, default), any exception
        # during the Shopee API sync is re-raised so upstream callers receive the error.
        #
        # HOW TO REMOVE THIS BYPASS COMPLETELY (Code Cleanup):
        # To remove this bypass mechanism entirely without relying on environment variables:
        # 1. In this function (`sync_shopee_orders`), remove the `try:` and `except Exception:`
        #    block wrapper, executing the fetch, chunk queries, `queries.sync_shopee_orders_to_db`,
        #    and `cache_mgr.mark_synced()` directly at the outer function scope.
        # 2. Remove `MOCK_ORDER_BYPASS = get_config_bool("MOCK_ORDER_BYPASS", False)` and its
        #    import if no longer used.
        # 3. Remove `MOCK_ORDER_BYPASS` from `.env` and `.env.example`.
        # 4. (Optional) Purge synthetic rows: `python -m scripts.seed_dev --reset` (dev only).
        # ==============================================================================
        try:
            tasks = [fetch_sns_for_status(status, time_from, now) for status in STATUSES]
            results = await asyncio.gather(*tasks)

            all_order_sns = []
            for status, res_list in zip(STATUSES, results):
                all_order_sns.extend(res_list)

            order_sns = list(dict.fromkeys(all_order_sns))
            # F-M2: also refresh orders still open locally but older than the list window,
            # so a cancellation or shipment upstream reaches the database.
            order_sns += await asyncio.to_thread(queries.local_active_order_sns, order_sns)

            if order_sns:
                chunk_size = SHOPEE_ORDER_CHUNK_SIZE
                chunks = [
                    order_sns[i : i + chunk_size] for i in range(0, len(order_sns), chunk_size)
                ]

                chunk_tasks = [fetch_chunk_details(chunk) for chunk in chunks]
                outcomes = await asyncio.gather(*chunk_tasks, return_exceptions=True)
                chunk_results = [o for o in outcomes if not isinstance(o, BaseException)]
                failures = [o for o in outcomes if isinstance(o, BaseException)]

                if chunk_results:
                    stale = await asyncio.to_thread(queries.sync_shopee_orders_to_db, chunk_results)
                    # C1: also after a partial sync, for what it did store.
                    closed = await asyncio.to_thread(queries.close_shipped_outbound)
                    if closed["outbound"]:
                        await conn_mgr.broadcast(WSMessageType.OUTBOUNDS, scope="admin")
                    for owner in sorted({*stale, *closed["owners"]}):  # V2_PICKING_DELTA Q81, Q83
                        await conn_mgr.send_to_user(WSMessageType.ORDERS, username=owner)
                if failures:  # partial sync: keep what arrived, never mark it complete
                    logger.warning(
                        "shopee_sync_partial",
                        extra={
                            "event": "shopee.sync.partial",
                            "failed_chunks": len(failures),
                            "total_chunks": len(chunks),
                        },
                    )
                    raise failures[0]

            cache_mgr.mark_synced(started)
        except Exception as exc:
            # If bypass is disabled (default), re-raise the exception
            if not get_config_bool("MOCK_ORDER_BYPASS", MOCK_ORDER_BYPASS):
                raise

            # The bypass lives here: swallow the API failure, skip mark_synced()
            # (so the next request retries the API), and fall through to serve
            # database orders.
            logger.warning(
                "shopee_sync_fallback",
                extra={
                    "event": "shopee.sync.fallback",
                    "reason": "Shopee API unreachable; serving database orders (mock order bypass enabled)",
                    "error": f"{type(exc).__name__}: {redact(exc)}",
                },
            )

        # Messaging systems
        await conn_mgr.broadcast(WSMessageType.ORDERS, scope="admin")
        if username is not None:
            await conn_mgr.send_to_user(WSMessageType.ORDERS, username=username)

        return await asyncio.to_thread(_orders_visible_to, username or "", scope)


async def auto_sync_task(interval: Optional[float] = None) -> None:
    """Background Shopee sync every ``SHOPEE_AUTO_SYNC_SECONDS`` (V2_ORDERS_DELTA Q48).

    Same path as *Sync Shopee*, so it shares the sync lock and the cache: a sync that just ran
    is not repeated. It skips while the token circuit is open, until *Reset sync state* or a
    token save clears it, and in the nightly ``SHOPEE_AUTO_SYNC_PAUSE`` (C3); requested syncs
    still run then. A failed run is logged and the loop goes on.
    """
    seconds = SHOPEE_AUTO_SYNC_SECONDS if interval is None else interval
    if seconds <= 0:
        logger.info("shopee_auto_sync_disabled", extra={"event": "shopee.auto_sync.disabled"})
        return
    try:
        while True:
            await asyncio.sleep(seconds)
            if cache_mgr.is_token_fatal() or in_daily_window(SHOPEE_AUTO_SYNC_PAUSE):
                continue
            try:
                await sync_shopee_orders(refresh=False, username=None, scope="admin")
            except Exception as exc:
                logger.warning(
                    "shopee_auto_sync_failed",
                    extra={
                        "event": "shopee.auto_sync.failed",
                        "error": f"{type(exc).__name__}: {redact(exc)}",
                    },
                )
    except asyncio.CancelledError:
        logger.info("Shopee auto-sync task cancelled")
        raise


async def _claim(order_sn: str, username: str) -> bool:
    try:
        return await asyncio.to_thread(queries.acquire_order, order_sn, username)
    except ValueError as exc:
        raise DomainException.from_error(409, exc) from exc


def _log_lookup(order_sn: str, found: bool, **extra: Any) -> None:
    logger.info(
        "shopee_claim_lookup",
        extra={"event": "shopee.claim_lookup", "order_sn": order_sn, "found": found, **extra},
    )


async def _claim_after_lookup(order_sn: str, username: str) -> bool:
    """P-57: the database lacks the order; ask its marketplace for it alone, store it, claim it.

    The code's shape picks the marketplace (P-281): 14 characters starting with six digits
    asks Shopee, 18 digits asks TikTok Shop, anything else asks nobody. Runs under that sync's
    lock, so it never races a sync storing the same order. Any failure leaves the answer at
    404 (logged), never a new status on ``acquire``.
    """
    if tiktok_sync.ORDER_ID_SHAPE.fullmatch(order_sn):
        return await _claim_after_tiktok_lookup(order_sn, username)
    if not ORDER_SN_SHAPE.fullmatch(order_sn):
        return False
    if cache_mgr.is_token_fatal():
        logger.warning(
            "shopee_claim_lookup_failed",
            extra={
                "event": "shopee.claim_lookup.failed",
                "order_sn": order_sn,
                "error": "circuit_open",
            },
        )
        return False

    async with cache_mgr.lock:
        if await _claim(order_sn, username):  # a sync stored it while we waited
            _log_lookup(order_sn, True, stored_by="sync")
            return True
        try:
            details, tracking_map, fail_pkgs = await fetch_chunk_details([order_sn])
        except ShopeeFetchFailed as exc:
            if exc.shopee_error in SHOPEE_NOT_FOUND_ERRORS:
                _log_lookup(order_sn, False)
                return False
            error = exc.shopee_error or exc.detail
        except Exception as exc:  # network, 503 circuit tripped by a failed token refresh
            error = f"{type(exc).__name__}: {redact(exc)}"
        else:
            error = None
        if error is not None:
            logger.warning(
                "shopee_claim_lookup_failed",
                extra={"event": "shopee.claim_lookup.failed", "order_sn": order_sn, "error": error},
            )
            return False

        found = [d for d in details if d.order_sn == order_sn]
        if not found:
            _log_lookup(order_sn, False)
            return False
        stale = await asyncio.to_thread(
            queries.sync_shopee_orders_to_db, [(found, tracking_map, fail_pkgs)]
        )
        status = found[0].order_status
        active = status in queries.ACTIVE_ORDER_STATUSES
        _log_lookup(order_sn, True, order_status=status)
        # Stored either way; an order already shipped or cancelled is not claimed (it would not
        # be on anyone's list), so the worker sees "not found" as before.
        claimed = active and await _claim(order_sn, username)

    for owner in stale:
        await conn_mgr.send_to_user(WSMessageType.ORDERS, username=owner)
    return claimed


async def _claim_after_tiktok_lookup(order_id: str, username: str) -> bool:
    """T18.6: the same for a TikTok Shop order, while its sync is on."""
    async with tiktok_sync.lookup_lock():
        if await _claim(order_id, username):  # a sync stored it while we waited
            return True
        found = await tiktok_sync.lookup_order(order_id)
        # Only an order stored now and open is claimed; a shipped or cancelled one would be on
        # nobody's list, so the worker sees "not found" as before.
        return bool(
            found
            and found.status in queries.ACTIVE_ORDER_STATUSES
            and await _claim(order_id, username)
        )


async def _claim_by_tracking(code: str, username: str) -> Optional[str]:
    """A label's courier tracking number names a stored order: claim that one (TikTok Shop and
    Tokopedia regular labels carry no order number). Returns the order claimed, or None."""
    order_sn = await asyncio.to_thread(queries.order_for_tracking, code)
    if order_sn is None or order_sn == code:
        return None
    if not await _claim(order_sn, username):
        return None
    logger.info(
        "shopee_order_claimed_by_tracking",
        extra={"event": "order.claimed_by_tracking", "order_sn": order_sn, "username": username},
    )
    return order_sn


async def acquire_order(order_sn: str, username: str) -> str:
    """Claims the order ``order_sn`` names: its order number, else a stored package's tracking
    number, else (an order number the database lacks) the marketplace's answer. Returns the order
    number claimed."""
    if await _claim(order_sn, username):
        claimed = order_sn
    else:
        claimed = await _claim_by_tracking(order_sn, username)
        if claimed is None and await _claim_after_lookup(order_sn, username):
            claimed = order_sn
    if claimed is None:
        raise DomainException(
            status_code=404,
            detail="Order not found in database. Please fetch orders first.",
            code="order_not_found",
        )

    cache_mgr.invalidate()

    await conn_mgr.send_to_user(WSMessageType.ORDERS, username=username)
    await conn_mgr.broadcast(WSMessageType.ORDERS, scope="admin")
    return claimed


# --------------------------------------------------------------------- takeover (T12.4)
async def _transfer(order_sn: str, to: Optional[str], actor: str, action: str) -> dict:
    """Move an order and its picks (``queries.transfer_order``), audit it and tell the old
    holder, the new one and admins (P-66, P-67)."""
    try:
        previous = await asyncio.to_thread(queries.transfer_order, order_sn, to)
    except LookupError as exc:
        raise DomainException.from_error(404, exc) from exc
    except ValueError as exc:
        raise DomainException.from_error(409, exc) from exc
    if previous != to:
        try:
            await asyncio.to_thread(
                queries.record_audit,
                actor,
                action,
                target=order_sn,
                inputs={"order_sn": order_sn, "from": previous, "to": to},
            )
        except Exception:  # never hide the move behind an audit failure
            logger.exception("audit_write_failed")
        logger.info(
            "shopee_order_transferred",
            extra={
                "event": action,
                "order_sn": order_sn,
                "from": previous,
                "to": to,
                "actor": actor,
            },
        )
        cache_mgr.invalidate()
        for user in sorted({u for u in (previous, to) if u}):
            await conn_mgr.send_to_user(WSMessageType.ORDERS, username=user)
            await conn_mgr.send_to_user(WSMessageType.PICK_ITEM_ENTRIES, username=user)
        await conn_mgr.broadcast(WSMessageType.ORDERS, scope="admin")
        await conn_mgr.broadcast(WSMessageType.PICK_ITEM_ENTRIES, scope="admin")
    return {"order_sn": order_sn, "owner_user": to, "previous_owner": previous}


async def take_over_order(order_sn: str, username: str) -> dict:
    """A worker takes an order from whoever holds it, after confirming in the app (P-64, P-65).
    An unclaimed order is simply claimed; one already theirs changes nothing."""
    return await _transfer(order_sn, username, username, "order.take_over")


async def release_order(order_sn: str, actor: str) -> dict:
    """Console: the order goes back to nobody; refused while it has picks (P-68)."""
    return await _transfer(order_sn, None, actor, "order.release")


async def reassign_order(order_sn: str, username: str, actor: str) -> dict:
    """Console: the order and its picks go to another worker (P-68)."""
    return await _transfer(order_sn, username, actor, "order.reassign")
