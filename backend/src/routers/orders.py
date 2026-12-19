"""Orders of every marketplace: sync and claim. Served only under ``/v2`` (routers/v2), also
with their old ``/shopee/orders`` names (T18.3) until the old names go (T21.5)."""

import logging
from typing import List
from fastapi import APIRouter, Depends, Query

from ..models import ShopeeAcquireResponse, ShopeeOrderResponse, User
from ..dependencies import get_current_user
from ..services import shopee_service
from ..services.tiktok import sync as tiktok_sync
from .old_names import old_names

logger = logging.getLogger("backend.routers.orders")

v2_source = APIRouter(prefix="/orders", tags=["Orders"])


@v2_source.get(
    "",
    response_model=List[ShopeeOrderResponse],
    summary="Synchronize active orders",
    description=(
        "Synchronizes with Shopee, then returns active orders of every marketplace: all of them "
        "for admins, only the caller's claimed orders for operators. `refresh=true` invalidates "
        "the two-minute in-process cache before synchronization and, when the TikTok Shop sync "
        "is on, runs it first unless it ran in the last 30 seconds."
    ),
    responses={
        401: {"description": "Invalid bearer token"},
        502: {"description": "Shopee request failed"},
    },
)
async def get_orders(
    refresh: bool = False,
    current_user: User = Depends(get_current_user),
):
    logger.info(f"User {current_user.username} requested Shopee synchronization.")
    if refresh:
        await tiktok_sync.sync_from_button()  # never raises; off unless TIKTOK_SYNC is set

    return await shopee_service.sync_shopee_orders(
        refresh=refresh, username=current_user.username, scope=current_user.scope or "client"
    )


@v2_source.post(
    "/acquire",
    response_model=ShopeeAcquireResponse,
    summary="Claim an order",
    description=(
        "Assigns an existing synchronized order to the authenticated operator. `order_sn` is "
        "what was scanned: an order number, or a courier tracking number stored on one of the "
        "order's packages (a TikTok Shop or Tokopedia regular label holds only that). The "
        "answer's `order_sn` is the order claimed; a 409 `order_claimed_by_other` names it in "
        "`params.order_sn` too."
    ),
    responses={
        404: {"description": "Order not found"},
        409: {"description": "Order assigned to another operator"},
    },
)
async def acquire_order(
    order_sn: str = Query(...),
    current_user: User = Depends(get_current_user),
):
    logger.info(
        "shopee_order_acquire_requested",
        extra={"event": "shopee.order.acquire_requested", "username": current_user.username},
    )

    claimed = await shopee_service.acquire_order(order_sn=order_sn, username=current_user.username)

    return {"message": "Order assigned successfully", "order_sn": claimed}


old_router = old_names(v2_source, "/orders", "/shopee/orders")
