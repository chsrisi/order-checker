import logging
from typing import Optional

from ..redis_service import RedisManager
from ...config import get_config_value

logger = logging.getLogger("backend.services.managers.shopee_token_manager")


class ShopeeTokenManager:
    def __init__(self, redis_manager: RedisManager):
        self.redis = redis_manager

    async def get_token(self, key: str) -> Optional[str]:
        redis_key = f"shopee:{key.lower()}"
        val = await self.redis.get(redis_key)
        if val:
            logger.debug(f"Retrieved {redis_key} from Redis")
            return val

        # Fallback to loading the initial/configured value (env or secret)
        fallback = get_config_value(f"SHOPEE_{key.upper()}") or get_config_value(key.upper())
        if fallback:
            logger.info(f"Seeding {redis_key} to Redis from initial configuration fallback")
            await self.set_token(key, fallback)
            return fallback

        return None

    async def set_token(self, key: str, value: str):
        redis_key = f"shopee:{key.lower()}"
        await self.redis.set(redis_key, value)

    # When the pair was issued (Dev → Marketplaces status; times only, never a token). Shopee:
    # the access token lasts `expire_in` seconds (4 hours), the refresh token 30 days from the
    # call that returned it; every refresh returns a new one.
    ACCESS_EXPIRES_KEY = "shopee:access_expires_at"
    REFRESH_ISSUED_KEY = "shopee:refresh_issued_at"
    # GetShopInfo's answer, cached (services.shopee_shop); dropped when the authorization changes.
    SHOP_INFO_KEY = "shopee:shop_info"

    async def drop_shop_info(self) -> None:
        await self.redis.delete(self.SHOP_INFO_KEY)

    async def note_issued(self, expire_in: Optional[int], now: float) -> None:
        """A pair just came from Shopee (code exchange or refresh)."""
        if expire_in:
            await self.redis.set(self.ACCESS_EXPIRES_KEY, str(int(now + expire_in)))
        else:
            await self.redis.delete(self.ACCESS_EXPIRES_KEY)
        await self.redis.set(self.REFRESH_ISSUED_KEY, str(int(now)))

    async def forget_issued(self) -> None:
        """Tokens saved by hand: when they were issued is unknown."""
        await self.redis.delete(self.ACCESS_EXPIRES_KEY)
        await self.redis.delete(self.REFRESH_ISSUED_KEY)

    async def issued(self) -> tuple[Optional[float], Optional[float]]:
        """(access token expires at, refresh token issued at), epoch seconds; None if unknown."""

        async def read(key: str) -> Optional[float]:
            value = await self.redis.get(key)
            try:
                return float(value) if value else None
            except ValueError:
                return None

        return await read(self.ACCESS_EXPIRES_KEY), await read(self.REFRESH_ISSUED_KEY)
