"""The authorized Shopee shop, for Dev → Marketplaces: GetShopInfo's name, region and when the
authorization ends (``expire_time``). Read-only: a status read never refreshes a token or trips
the sync's circuit breaker; when Shopee cannot answer, the fields are just unknown. Cached in
Redis for a few hours and dropped when the authorization or the tokens change.
"""

import json
import logging
from typing import Optional, cast

from ..exceptions import CodedHTTPException
from ..models import ShopeeShopInfo
from . import shopee_service
from .managers import token_mgr

logger = logging.getLogger("backend.services.shopee_shop")

SHOP_INFO_PATH = "/api/v2/shop/get_shop_info"
CACHE_SECONDS = 6 * 3600


async def shop_info() -> Optional[ShopeeShopInfo]:
    cached = await token_mgr.redis.get(token_mgr.SHOP_INFO_KEY)
    if cached:
        try:
            return ShopeeShopInfo.model_validate(json.loads(cached))
        except ValueError:
            pass
    try:
        ret = await shopee_service.shopee_request(
            SHOP_INFO_PATH, model=ShopeeShopInfo, retry_on_expiry=False, max_429_retries=0
        )
    except CodedHTTPException:
        # the sync's circuit is open (re-authorization needed): the status says so on its own
        return None
    if ret is None or ret.error:
        return None
    info = cast(ShopeeShopInfo, ret)
    await token_mgr.redis.set(
        token_mgr.SHOP_INFO_KEY,
        info.model_dump_json(
            include={"request_id", "shop_name", "region", "auth_time", "expire_time"}
        ),
        ex=CACHE_SECONDS,
    )
    return info
