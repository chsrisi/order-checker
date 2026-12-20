"""The TikTok Shop authorization: tokens and the shop, kept in Redis (IMPLEMENTATION_PLAN T18.4,
P-275; findings F2, F16, F17).

- The access token lasts 7 days and is refreshed once less than 2 days are left.
- A refresh rotates both tokens, but the old ones keep working (F17), so a refresh that failed
  or whose write was lost stops nothing while the current access token works. A failed refresh
  is tried again after ``REFRESH_RETRY_SECONDS``.
- The authorization itself (the refresh token) ends on a fixed date, about 90 days after the
  seller approved the app; refreshing doesn't move it. Only the seller authorizing again renews
  it, so a warning is logged from ``WARN_DAYS`` before (T18.8 shows it to devs).

Everything is one JSON value under ``REDIS_KEY``, beside Shopee's tokens, so the pair and the
shop are always written together. Tokens are never returned by the API, printed or logged.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Callable, Optional, Protocol

from .client import TikTokClient, TikTokError

logger = logging.getLogger("backend.services.tiktok.tokens")

REDIS_KEY = "tiktok:auth"
DAY = 86400
REFRESH_BEFORE_SECONDS = 2 * DAY
REFRESH_RETRY_SECONDS = 600
WARN_DAYS = 14
SELLER = 0  # ``user_type`` of a seller authorization


class TikTokNotConnected(TikTokError):
    """No authorization stored, or its access token has run out: run ``scripts.tiktok_connect``."""


class KeyValueStore(Protocol):
    async def get(self, key: str) -> Optional[str]: ...

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> Any: ...


@dataclass(frozen=True)
class TikTokAuth:
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    access_expires_at: int
    refresh_expires_at: int
    shop_id: str
    shop_cipher: str = field(repr=False)
    shop_name: str = ""
    shop_region: str = ""
    granted_scopes: tuple[str, ...] = ()

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> TikTokAuth:
        values = json.loads(raw)
        values["granted_scopes"] = tuple(values.get("granted_scopes") or ())
        return cls(**values)

    def with_tokens(self, data: dict[str, Any]) -> TikTokAuth:
        """The same shop with the pair from a token response."""
        return replace(self, **_token_fields(data))

    def authorization_days_left(self, now: float) -> float:
        return (self.refresh_expires_at - now) / DAY


def _token_fields(data: dict[str, Any]) -> dict[str, Any]:
    """``*_expire_in`` are Unix timestamps, not durations (V5)."""
    access, refresh = data.get("access_token"), data.get("refresh_token")
    access_at, refresh_at = data.get("access_token_expire_in"), data.get("refresh_token_expire_in")
    if not (access and refresh and isinstance(access_at, int) and isinstance(refresh_at, int)):
        raise TikTokError("TikTok's token response has no token pair")
    return {
        "access_token": str(access),
        "refresh_token": str(refresh),
        "access_expires_at": access_at,
        "refresh_expires_at": refresh_at,
        "granted_scopes": tuple(str(s) for s in data.get("granted_scopes") or ()),
    }


def pick_shop(shops: list[dict[str, Any]], shop_id: Optional[str] = None) -> dict[str, Any]:
    """The shop to read: the one asked for, or the only one."""
    if shop_id:
        for shop in shops:
            if str(shop.get("id")) == shop_id:
                return shop
        raise TikTokError(f"shop {shop_id} is not among the authorized shops")
    if len(shops) != 1:
        raise TikTokError(f"{len(shops)} shops are authorized: choose one with --shop-id")
    return shops[0]


class TikTokTokens:
    def __init__(self, store: KeyValueStore, *, clock: Callable[[], float] = time.time):
        self.store, self._clock = store, clock
        self._lock = asyncio.Lock()
        self._next_refresh_try = 0.0
        self._warned_day: Optional[int] = None

    async def load(self) -> Optional[TikTokAuth]:
        raw = await self.store.get(REDIS_KEY)
        return TikTokAuth.from_json(raw) if raw else None

    async def save(self, auth: TikTokAuth) -> None:
        await self.store.set(REDIS_KEY, auth.to_json())

    async def connect(
        self, client: TikTokClient, auth_code: str, shop_id: Optional[str] = None
    ) -> TikTokAuth:
        """Exchange the code from the seller's authorization and store the pair with the shop."""
        data = await client.token_get(auth_code)
        if data.get("user_type", SELLER) != SELLER:
            raise TikTokError("the authorization is not a seller's: check the link's app")
        fields = _token_fields(data)
        shop = pick_shop(await client.get_shops(fields["access_token"]), shop_id)
        if not shop.get("cipher"):
            raise TikTokError("TikTok returned the shop without a cipher")
        auth = TikTokAuth(
            **fields,
            shop_id=str(shop.get("id") or ""),
            shop_cipher=str(shop["cipher"]),
            shop_name=str(shop.get("name") or ""),
            shop_region=str(shop.get("region") or ""),
        )
        await self.save(auth)
        self._next_refresh_try = 0.0
        logger.warning(
            "tiktok_connected",
            extra={
                "event": "tiktok.connected",
                "shop_id": auth.shop_id,
                "region": auth.shop_region,
                "authorization_days_left": round(auth.authorization_days_left(self._clock()), 1),
            },
        )
        return auth

    async def current(self, client: TikTokClient) -> TikTokAuth:
        """The authorization to call with, refreshed when due. Raises ``TikTokNotConnected`` only
        when nothing is stored or the access token has run out and could not be refreshed."""
        auth = await self.load()
        if auth is None:
            raise TikTokNotConnected("TikTok Shop is not connected")
        now = self._clock()
        if auth.access_expires_at - now < REFRESH_BEFORE_SECONDS and now >= self._next_refresh_try:
            auth = await self._refresh(client, now)
        if auth.access_expires_at <= now:
            raise TikTokNotConnected("the TikTok access token has run out and was not refreshed")
        self._warn_if_ending(auth, now)
        return auth

    async def _refresh(self, client: TikTokClient, now: float) -> TikTokAuth:
        async with self._lock:
            auth = await self.load()  # another caller may have refreshed meanwhile
            if auth is None:
                raise TikTokNotConnected("TikTok Shop is not connected")
            if auth.access_expires_at - now >= REFRESH_BEFORE_SECONDS:
                return auth
            try:
                fresh = auth.with_tokens(await client.token_refresh(auth.refresh_token))
            except TikTokError as exc:
                self._next_refresh_try = now + REFRESH_RETRY_SECONDS
                logger.warning(
                    "tiktok_token_refresh_failed",
                    extra={
                        "event": "tiktok.token.refresh_failed",
                        "code": exc.code,
                        "request_id": exc.request_id,
                        "access_hours_left": round((auth.access_expires_at - now) / 3600, 1),
                    },
                )
                return auth
            await self.save(fresh)
            self._next_refresh_try = 0.0
            logger.info(
                "tiktok_token_refreshed",
                extra={
                    "event": "tiktok.token.refreshed",
                    "access_days_left": round((fresh.access_expires_at - now) / DAY, 1),
                },
            )
            return fresh

    def _warn_if_ending(self, auth: TikTokAuth, now: float) -> None:
        days_left = auth.authorization_days_left(now)
        today = int(now // DAY)
        if days_left > WARN_DAYS or self._warned_day == today:
            return
        self._warned_day = today
        logger.warning(
            "tiktok_authorization_ending",
            extra={
                "event": "tiktok.authorization.ending",
                "days_left": round(days_left, 1),
                "shop_id": auth.shop_id,
            },
        )
