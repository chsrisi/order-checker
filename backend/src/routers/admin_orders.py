"""Admin: release or reassign a claimed order (IMPLEMENTATION_PLAN T12.4, P-68). Mounted under
``/admin``."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from ..dependencies import require_admin
from ..models import ORDER_SN_MAX_LENGTH, OrderHolderResponse, OrderReassignRequest, User
from ..services import shopee_service
from .old_names import old_names

orders_router = APIRouter(tags=["admin · orders"])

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


old_orders_router = old_names(orders_router, "/orders", "/shopee/orders")
