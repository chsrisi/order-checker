import logging
from fastapi import APIRouter, Depends
from ..models import StockCreate, StockUpdateResponse, User
from ..dependencies import get_current_user
from ..services import stock_service

logger = logging.getLogger("backend.routers.stocks")

# Served only under /v2 (routers/v2, P-299).
v2_source = APIRouter(prefix="/stocks", tags=["stocks"])


@v2_source.post(
    "/update",
    response_model=StockUpdateResponse,
    summary="Adjust or transfer inventory",
    description="Sets/adds inventory at a location, or transfers a positive quantity to `move_to` without allowing negative source stock.",
    responses={
        400: {"description": "Invalid mode, quantity, or transfer"},
        404: {"description": "SKU/barcode not found"},
    },
)
async def update_stock(
    payload: StockCreate,
    current_user: User = Depends(get_current_user),
):
    res, item_name = await stock_service.update_or_move_stock(
        sku_in=payload.sku,
        stock_qty=payload.stock,
        username=current_user.username,
        mode=payload.mode,
        location=payload.location,
        move_to=payload.move_to,
        is_location_set=payload.location is not None,
    )

    return {
        "success": True,
        "sku": res.sku,
        "stock": res.stock,
        "item_name": item_name,
        "location": res.location,
    }
