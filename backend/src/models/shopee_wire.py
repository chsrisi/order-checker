"""Shopee's own response shapes, as its Open Platform sends them (not our API)."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Union, Annotated, Any

from pydantic import BaseModel, Discriminator, Tag, Field


# Shopee Response Models ----
class ILImageInfo(BaseModel):
    image_url: str


class ODItemList(BaseModel):
    item_id: int
    item_name: str
    item_sku: str
    model_id: Optional[int] = None
    model_name: Optional[str] = None
    model_sku: Optional[str] = None
    model_quantity_purchased: int
    image_info: ILImageInfo


class ODRecipientAddress(BaseModel):
    name: str
    city: str


class ODPackageList(BaseModel):
    package_number: str
    logistics_status: str
    shipping_carrier: str


class ShpOrderDetails(BaseModel):
    order_sn: str
    order_status: str
    ship_by_date: datetime
    note: Optional[str] = None
    item_list: List[ODItemList]
    package_list: List[ODPackageList]
    split_up: bool
    recipient_address: ODRecipientAddress
    # Unix seconds (T19.3): create_time comes by default, pay_time when asked for; 0 or absent
    # when there is none (COD has no pay_time).
    create_time: Optional[int] = None
    pay_time: Optional[int] = None


class ShpOrderListItem(BaseModel):
    order_sn: str
    order_status: Optional[str] = None


class ShpOrderList(BaseModel):
    more: bool
    next_cursor: Optional[str] = None
    order_list: List[ShpOrderListItem]


class MTNFailList(BaseModel):
    package_number: str
    fail_reason: str


class MTNSuccessList(BaseModel):
    package_number: str
    tracking_number: str
    pickup_code: Optional[str] = None


class ShpMassTrackingNumber(BaseModel):
    success_list: List[MTNSuccessList]
    fail_list: List[MTNFailList]


class OrderListT(BaseModel):
    order_list: List[ShpOrderDetails]


class ShopeeTokenResponse(BaseModel):
    """Response model for /api/v2/auth/access_token/get"""

    error: Optional[str] = None
    message: Optional[str] = None
    request_id: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expire_in: Optional[int] = None


def get_payload(v: Any) -> str:
    if isinstance(v, ShpOrderList):
        return "ol"
    if isinstance(v, ShpMassTrackingNumber):
        return "mtn"
    if isinstance(v, OrderListT):
        return "olT"

    if isinstance(v, BaseModel):
        return v.__class__.__name__

    if isinstance(v, dict):
        if "order_list" in v and "more" in v:
            return "ol"
        if "success_list" in v and "fail_list" in v:
            return "mtn"
        if "order_list" in v:
            return "olT"

    raise TypeError(f"Unexpected payload type: {type(v)}")


PayloadType = Annotated[
    Union[
        Annotated[ShpOrderList, Tag("ol")],
        Annotated[ShpMassTrackingNumber, Tag("mtn")],
        Annotated[OrderListT, Tag("olT")],
    ],
    Discriminator(get_payload),
]


class ShopeeResponse(BaseModel):
    error: Optional[str] = None
    message: Optional[str] = None
    request_id: str
    response: Optional[PayloadType] = None
    warning: Optional[str] = None


class ShopeeShopInfo(ShopeeResponse):
    """GetShopInfo (`/api/v2/shop/get_shop_info`): its fields are top-level, not in `response`.
    Only what Dev → Marketplaces shows is kept."""

    shop_name: Optional[str] = None
    region: Optional[str] = None
    auth_time: Optional[int] = None
    expire_time: Optional[int] = Field(None, description="When the authorization ends (epoch s).")
