import asyncio
import time

from ...config import get_config_int

SHOPEE_CACHE_TTL_SECONDS = get_config_int("SHOPEE_CACHE_TTL_SECONDS", 120)


class ShopeeOrderCacheManager:
    def __init__(self, cache_ttl: int = SHOPEE_CACHE_TTL_SECONDS):
        self._cache_ttl = cache_ttl
        self._last_sync = 0.0
        # When the last successful sync started (monotonic clock): a refresh that waited on the
        # lock counts it only if it started after the refresh was asked (P-56).
        self._last_sync_started = float("-inf")
        self._lock = asyncio.Lock()
        # Track if the refresh token is fundamentally broken
        self._token_fatal_error = False

    def is_valid(self, force: bool = False) -> bool:
        if force:
            return False
        return (time.time() - self._last_sync) < self._cache_ttl

    def mark_synced(self, started: float | None = None):
        """Record a successful sync; ``started`` is its ``time.monotonic()`` start."""
        self._last_sync = time.time()
        self._last_sync_started = time.monotonic() if started is None else started
        # Reset the error if a sync ever miraculously succeeds
        self._token_fatal_error = False

    def synced_since(self, asked: float) -> bool:
        """Whether a successful sync started at or after ``asked`` (``time.monotonic()``)."""
        return self._last_sync_started >= asked

    def invalidate(self):
        self._last_sync = 0.0

    def set_token_fatal(self, value: bool = True):
        self._token_fatal_error = value

    def is_token_fatal(self) -> bool:
        return self._token_fatal_error

    @property
    def lock(self) -> asyncio.Lock:
        return self._lock
