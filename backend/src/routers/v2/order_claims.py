"""v2-only: take over an order another worker holds (IMPLEMENTATION_PLAN T12.4, P-64).
Contract v1 has no such operation."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from ...dependencies import require_operator
from ...models import ORDER_SN_MAX_LENGTH, OrderHolderResponse, User
from ...services import shopee_service
from ..old_names import old_names
from . import GATE_RESPONSES, require_client_version

router = APIRouter(
    prefix="/v2/orders/{order_sn}",
    tags=["v2 · order claims"],
    dependencies=[Depends(require_client_version)],
)

OrderSn = Annotated[str, Path(min_length=1, max_length=ORDER_SN_MAX_LENGTH)]


@router.post(
    "/takeover",
    response_model=OrderHolderResponse,
    summary="Take over an order",
    description=(
        "Gives the order, and every pick already made for it, to the caller, whoever held it "
        "(the app confirms first, naming the holder). An unclaimed order is claimed; one the "
        "caller already holds changes nothing. Stock does not change. Logged to the audit log "
        "as `order.take_over`; the previous holder gets `orders_update`."
    ),
    responses={
        **GATE_RESPONSES,
        403: {"description": "Admin accounts cannot work on orders"},
        404: {"description": "Order not found (`order_not_found`)"},
        409: {"description": "Order already completed (`order_completed`)"},
    },
)
async def take_over(order_sn: OrderSn, current_user: User = Depends(require_operator)):
    return await shopee_service.take_over_order(order_sn, current_user.username)


old_router = old_names(router, "/v2/orders", "/v2/shopee/orders")
