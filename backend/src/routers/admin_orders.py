"""Admin: release or reassign a claimed order (IMPLEMENTATION_PLAN T12.4, P-68), and the
console's *Sync orders* (T19.1, P-288). Mounted under ``/admin``."""

from __future__ import annotations

from typing import Annotated

import asyncio

from fastapi import APIRouter, Depends, Path

from ..dependencies import require_admin
from ..exceptions import CodedHTTPException
from ..models import (
    ORDER_SN_MAX_LENGTH,
    OrderHolderResponse,
    OrderReassignRequest,
    OrderSyncResponse,
    PickItemEntryResponse,
    User,
)
from ..services import queries, shopee_service
from ..services.tiktok import sync as tiktok_sync
from .old_names import old_names

orders_router = APIRouter(tags=["admin · orders"])
# Its own router: a new route, so it gets no old ``/shopee/`` name (``old_names`` below).
sync_router = APIRouter(tags=["admin · orders"])

OrderSn = Annotated[str, Path(min_length=1, max_length=ORDER_SN_MAX_LENGTH)]
ADMIN = {403: {"description": "Console access required"}}
NOT_FOUND = {404: {"description": "Order not found (`order_not_found`)"}}


@orders_router.post(
    "/orders/{order_sn}/release",
    response_model=OrderHolderResponse,
    summary="Release a claimed order",
    description=(
        "The order goes back to nobody, so any worker can claim it. Refused while it has picks "
        "(`order_has_picks`): reassign it instead, so the picks keep an owner. Logged to the "
        "audit log as `order.release`."
    ),
    responses={
        **ADMIN,
        **NOT_FOUND,
        409: {
            "description": "Order completed (`order_completed`) or has picks (`order_has_picks`)"
        },
    },
)
async def release(order_sn: OrderSn, current_user: User = Depends(require_admin)):
    return await shopee_service.release_order(order_sn, current_user.username)


@orders_router.post(
    "/orders/{order_sn}/reassign",
    response_model=OrderHolderResponse,
    summary="Give a claimed order to another worker",
    description=(
        "The order and every pick made for it go to `username` (a worker account). Stock does "
        "not change. Logged to the audit log as `order.reassign`."
    ),
    responses={
        **ADMIN,
        404: {"description": "Order (`order_not_found`) or worker (`worker_not_found`) not found"},
        409: {"description": "Order already completed (`order_completed`)"},
    },
)
async def reassign(
    order_sn: OrderSn, body: OrderReassignRequest, current_user: User = Depends(require_admin)
):
    return await shopee_service.reassign_order(order_sn, body.username, current_user.username)


@sync_router.post(
    "/orders/sync",
    response_model=OrderSyncResponse,
    summary="Sync every marketplace now",
    description=(
        "The console's *Sync orders*: runs the TikTok Shop / Tokopedia sync (unless it is off, "
        "already running, or a run finished in the last 30 seconds), then the Shopee sync with "
        "`refresh` (as `GET /orders?refresh=true`), and says what each did. A Shopee failure is "
        "reported in the answer (`shopee: failed` and its code), not as an error status, so the "
        "TikTok outcome still reaches the console; `orders` is then empty."
    ),
    responses={**ADMIN},
)
async def sync_orders(current_user: User = Depends(require_admin)):
    tiktok = await tiktok_sync.sync_for_console()
    try:
        orders = await shopee_service.sync_shopee_orders(
            refresh=True, username=current_user.username, scope=current_user.scope or "admin"
        )
    except CodedHTTPException as exc:
        if exc.code not in ("shopee_fetch_failed", "shopee_reauth_required"):
            raise
        return OrderSyncResponse(shopee="failed", shopee_error=exc.code, tiktok=tiktok)
    return OrderSyncResponse(shopee="ok", tiktok=tiktok, orders=orders)


@sync_router.get(
    "/orders/{order_sn}/picks",
    response_model=list[PickItemEntryResponse],
    summary="What was picked for an order",
    description=(
        "Every pick of one order, ongoing or done, by SKU, as the `pick_item_entries_update` "
        "frame sends them. The console's History order drawer sets them against the order's "
        "`item_list` (picked / required per item)."
    ),
    responses={**ADMIN, **NOT_FOUND},
)
async def order_picks(order_sn: OrderSn, current_user: User = Depends(require_admin)):
    entries = await asyncio.to_thread(queries.order_pick_entries, order_sn)
    if entries is None:
        raise CodedHTTPException(404, "Order not found", code="order_not_found")
    return await asyncio.to_thread(queries.pick_entry_responses, entries)


old_orders_router = old_names(orders_router, "/orders", "/shopee/orders")
