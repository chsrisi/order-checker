"""The TikTok Shop order sync: Tokopedia and TikTok Shop orders (IMPLEMENTATION_PLAN T18.5;
P-274, P-276).

``TIKTOK_SYNC``: ``off`` (default) calls nothing; ``shadow`` reads and maps, logs counts and
issues, and writes nothing to the database; ``on`` stores.

Each run reads the orders TikTok changed since the last good run, minus 10 minutes (the first
run of a mode reads 2 days), page by page. The cursor is kept in Redis per mode, so a day of
``shadow`` doesn't make ``on`` skip that day; it moves only after every page was read and, in
``on``, stored. Once an hour the open orders we have are read again by id, whatever their age.
Runs every ``TIKTOK_AUTO_SYNC_SECONDS`` (5 minutes) and in the Shopee sync's nightly pause it
rests too. The Sync button runs it as well (``sync_now``).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal, Optional

import aiohttp

from ...config import get_config_int, get_config_value
from ...timezone import SHOPEE_AUTO_SYNC_PAUSE, in_daily_window
from .. import queries
from ..managers import conn_mgr
from ..redis_service import redis_mgr
from ...models import WSMessageType
from .client import DETAIL_MAX_IDS, TikTokClient, TikTokConfig, TikTokError
from ...domain.tiktok_mapping import TOKOPEDIA, MappedOrder, map_order
from .tokens import KeyValueStore, TikTokTokens

logger = logging.getLogger("backend.services.tiktok.sync")

OFF, SHADOW, ON = "off", "shadow", "on"
MODES = (OFF, SHADOW, ON)
OVERLAP_SECONDS = 600
FIRST_WINDOW_SECONDS = 2 * 86400
REREAD_SECONDS = 3600
MAX_PAGES = 200  # 20,000 orders in one window: something is wrong, try again next time
BUTTON_MIN_GAP_SECONDS = 30

KEY_CURSOR = "tiktok:sync:cursor:{mode}"
KEY_REREAD = "tiktok:sync:reread:{mode}"
KEY_LAST_GOOD = "tiktok:sync:last_good"
KEY_TOKOPEDIA_SEEN = "tiktok:sync:tokopedia_seen"
# The newest Tokopedia order seen (its create time) and the first good run: the
# "no Tokopedia order" alarm (T18.8) counts from the later of the two.
KEY_LAST_TOKOPEDIA = "tiktok:sync:last_tokopedia"
KEY_SINCE = "tiktok:sync:since"

# What a TikTok Shop order id looks like (findings F20, F29); Shopee's are 14 characters (P-281).
ORDER_ID_SHAPE = re.compile(r"\d{18}")


def sync_mode() -> str:
    value = (get_config_value("TIKTOK_SYNC") or OFF).strip().lower()
    if value not in MODES:
        logger.error(
            "tiktok_sync_mode_invalid",
            extra={"event": "tiktok.sync.mode_invalid", "value": value[:20]},
        )
        return OFF
    return value


class SessionHolder:
    """The app's aiohttp session, set at startup (``main.lifespan``)."""

    session: Optional[aiohttp.ClientSession] = None


http = SessionHolder()


@dataclass
class RunResult:
    mode: str
    read: int = 0
    reread: int = 0
    not_found: int = 0
    statuses: Counter[str] = field(default_factory=Counter)
    platforms: Counter[str] = field(default_factory=Counter)
    issues: Counter[str] = field(default_factory=Counter)
    stored: Optional[queries.StoreResult] = None


Store = Callable[[list[MappedOrder]], Awaitable[queries.StoreResult]]


async def _store_in_db(orders: list[MappedOrder]) -> queries.StoreResult:
    return await asyncio.to_thread(queries.store_tiktok_orders, orders)


async def _after_store(result: queries.StoreResult) -> None:
    """The Shopee sync's follow-up: close scans of shipped orders, refresh the lists."""
    closed = await asyncio.to_thread(queries.close_shipped_outbound)
    if closed["outbound"]:
        await conn_mgr.broadcast(WSMessageType.OUTBOUNDS, scope="admin")
    for owner in sorted({*result.stale_owners, *closed["owners"]}):
        await conn_mgr.send_to_user(WSMessageType.ORDERS, username=owner)
    if result.inserted or result.updated:
        await conn_mgr.broadcast(WSMessageType.ORDERS, scope="admin")


class TikTokSync:
    def __init__(
        self,
        kv: KeyValueStore,
        tokens: TikTokTokens,
        client: TikTokClient,
        *,
        store: Store = _store_in_db,
        after_store: Callable[[queries.StoreResult], Awaitable[None]] = _after_store,
        open_ids: Callable[[], list[str]] = queries.open_tiktok_order_ids,
        record_not_found: Callable[[list[str]], int] = queries.record_tiktok_not_found,
        clock: Callable[[], float] = time.time,
    ):
        self.kv, self.tokens, self.client = kv, tokens, client
        self._store, self._after_store = store, after_store
        self._open_ids, self._record_not_found = open_ids, record_not_found
        self._clock = clock

    async def run(self, mode: str) -> RunResult:
        if mode not in (SHADOW, ON):
            raise ValueError(f"nothing to run in mode {mode!r}")
        auth = await self.tokens.current(self.client)
        result = RunResult(mode=mode)
        start = int(self._clock())

        cursor = await self.kv.get(KEY_CURSOR.format(mode=mode))
        since = int(cursor) - OVERLAP_SECONDS if cursor else start - FIRST_WINDOW_SECONDS
        raw = await self._search(auth.access_token, auth.shop_cipher, since, start)
        mapped = self._map(raw, result)
        result.read = len(mapped)
        await self._handle(mode, mapped, result)
        await self.kv.set(KEY_CURSOR.format(mode=mode), str(start))

        last_reread = await self.kv.get(KEY_REREAD.format(mode=mode))
        if mode == ON and (not last_reread or start - int(last_reread) >= REREAD_SECONDS):
            seen = {m.order_id for m in mapped}
            ids = [i for i in await asyncio.to_thread(self._open_ids) if i not in seen]
            found = await self._detail(auth.access_token, auth.shop_cipher, ids)
            again = self._map(found, result)
            result.reread = len(again)
            missing = sorted(set(ids) - {m.order_id for m in again})
            await self._handle(mode, again, result)
            result.not_found = len(missing)
            if missing:
                await asyncio.to_thread(self._record_not_found, missing)
            await self.kv.set(KEY_REREAD.format(mode=mode), str(start))

        await self.kv.set(KEY_LAST_GOOD, json.dumps({"mode": mode, "at": start}))
        if not await self.kv.get(KEY_SINCE):
            await self.kv.set(KEY_SINCE, str(start))
        self._log(result)
        return result

    async def _search(
        self, token: str, cipher: str, since: int, until: int
    ) -> list[dict[str, Any]]:
        orders: list[dict[str, Any]] = []
        page_token = ""
        filters = {"update_time_ge": since, "update_time_lt": until}
        for _ in range(MAX_PAGES):
            page = await self.client.search_orders(token, cipher, filters, page_token=page_token)
            batch = page.get("orders") or []
            orders += batch
            page_token = str(page.get("next_page_token") or "")
            if not page_token or not batch:
                return orders
        raise TikTokError(f"more than {MAX_PAGES} pages of orders in one window")

    async def _detail(self, token: str, cipher: str, ids: list[str]) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for n in range(0, len(ids), DETAIL_MAX_IDS):
            found += await self.client.get_orders(token, cipher, ids[n : n + DETAIL_MAX_IDS])
        return found

    def _map(self, raw: list[dict[str, Any]], result: RunResult) -> list[MappedOrder]:
        mapped: dict[str, MappedOrder] = {}
        for order in raw:
            m = map_order(order)
            if m is None:
                logger.warning("tiktok_order_without_id", extra={"event": "tiktok.order.no_id"})
                continue
            mapped[m.order_id] = m
        for m in mapped.values():
            result.statuses[m.marketplace_status or "?"] += 1
            if m.platform:
                result.platforms[m.platform] += 1
            for issue in m.issues:
                result.issues[issue.reason] += 1
            if m.split_or_combine:
                tag = m.split_or_combine.lower()
                # F25: a split has never happened here; a combined parcel has (F34).
                (logger.warning if tag == "split" else logger.info)(
                    "tiktok_order_split_or_combined",
                    extra={
                        "event": "tiktok.order.split_or_combine",
                        "order_sn": m.order_id,
                        "tag": tag,
                    },
                )
        return list(mapped.values())

    async def _handle(self, mode: str, mapped: list[MappedOrder], result: RunResult) -> None:
        newest = max(
            (
                int(m.created_at.timestamp())
                for m in mapped
                if m.platform == TOKOPEDIA and m.created_at
            ),
            default=None,
        )
        if newest is not None:
            stored = await self.kv.get(KEY_LAST_TOKOPEDIA)
            if not stored or newest > int(stored):
                await self.kv.set(KEY_LAST_TOKOPEDIA, str(newest))
        if any(m.platform == TOKOPEDIA for m in mapped) and not await self.kv.get(
            KEY_TOKOPEDIA_SEEN
        ):
            await self.kv.set(KEY_TOKOPEDIA_SEEN, str(int(self._clock())))
            logger.warning(
                "tiktok_first_tokopedia_order", extra={"event": "tiktok.tokopedia.first"}
            )
        if mode != ON or not mapped:
            return
        stored = await self._store(mapped)
        result.stored = _add(result.stored, stored)
        await self._after_store(stored)

    def _log(self, result: RunResult) -> None:
        stored = result.stored
        logger.info(
            "tiktok_sync_done",
            extra={
                "event": "tiktok.sync.done",
                "mode": result.mode,
                "read": result.read,
                "reread": result.reread,
                "not_found": result.not_found,
                "statuses": dict(result.statuses),
                "platforms": dict(result.platforms),
                "issues": dict(result.issues),
                "inserted": stored.inserted if stored else 0,
                "updated": stored.updated if stored else 0,
                "conflicts": stored.conflicts if stored else 0,
            },
        )


def _add(a: Optional[queries.StoreResult], b: queries.StoreResult) -> queries.StoreResult:
    if a is None:
        return b
    return queries.StoreResult(
        inserted=a.inserted + b.inserted,
        updated=a.updated + b.updated,
        skipped=a.skipped + b.skipped,
        unstorable=a.unstorable + b.unstorable,
        conflicts=a.conflicts + b.conflicts,
        issues_opened=a.issues_opened + b.issues_opened,
        stale_owners=sorted({*a.stale_owners, *b.stale_owners}),
    )


# --- the app's runner -------------------------------------------------------------------------

_lock = asyncio.Lock()
_tokens: Optional[TikTokTokens] = None
_last_finished = 0.0
_last_ok = True


def app_tokens() -> TikTokTokens:
    """The server's one token store: the sync and the console's connect share it, so a new
    authorization also resets the refresh back-off."""
    global _tokens
    if _tokens is None:
        _tokens = TikTokTokens(redis_mgr)
    return _tokens


def app_client() -> TikTokClient:
    if http.session is None:
        raise TikTokError("the HTTP session is not ready")
    return TikTokClient(http.session, TikTokConfig.load())


def _app_sync() -> TikTokSync:
    return TikTokSync(redis_mgr, app_tokens(), app_client())


async def sync_now(min_gap: float = 0.0) -> Optional[RunResult]:
    """One run in the configured mode, unless off, already running, or one finished less than
    ``min_gap`` seconds ago. Never raises: a failed run is logged and moves nothing."""
    mode = sync_mode()
    if mode == OFF or _lock.locked():
        return None
    async with _lock:
        if time.monotonic() - _last_finished < min_gap:
            return None
        return await _run_locked(mode)


async def _run_locked(mode: str) -> Optional[RunResult]:
    """One run; the caller holds ``_lock``. Remembers when it finished and whether it went well."""
    global _last_finished, _last_ok
    try:
        result = await _app_sync().run(mode)
        _last_ok = True
        return result
    except Exception as exc:  # the next run tries again from the same cursor
        _last_ok = False
        logger.warning(
            "tiktok_sync_failed",
            extra={
                "event": "tiktok.sync.failed",
                "mode": mode,
                "error": type(exc).__name__,
                "detail": str(exc)[:200] if isinstance(exc, TikTokError) else None,
            },
        )
        return None
    finally:
        _last_finished = time.monotonic()


async def sync_from_button() -> None:
    """The Sync button: a run unless one finished in the last 30 seconds."""
    await sync_now(min_gap=BUTTON_MIN_GAP_SECONDS)


# What the console's *Sync orders* reports for TikTok Shop / Tokopedia (P-288).
ConsoleOutcome = Literal["ok", "shadow", "recent", "running", "off", "failed"]


async def sync_for_console() -> ConsoleOutcome:
    """The console's *Sync orders* (IMPLEMENTATION_PLAN T19.1, P-288): a run under the button's
    30-second guard, and what happened, so the console can say so. ``recent``: a run finished
    less than 30 s ago and went well (one that failed is reported as ``failed``); ``shadow``: it
    ran in shadow mode, so nothing shows in the lists. Never raises."""
    mode = sync_mode()
    if mode == OFF:
        return "off"
    if _lock.locked():
        return "running"
    async with _lock:
        if time.monotonic() - _last_finished < BUTTON_MIN_GAP_SECONDS:
            return "recent" if _last_ok else "failed"
        if await _run_locked(mode) is None:
            return "failed"
        return "shadow" if mode == SHADOW else "ok"


def interval_seconds() -> int:
    return get_config_int("TIKTOK_AUTO_SYNC_SECONDS", 300)


async def auto_sync_task(interval: Optional[float] = None) -> None:
    seconds = interval_seconds() if interval is None else interval
    if seconds <= 0:
        return
    try:
        while True:
            await asyncio.sleep(seconds)
            if in_daily_window(SHOPEE_AUTO_SYNC_PAUSE):
                continue
            await sync_now()
    except asyncio.CancelledError:
        logger.info("TikTok auto-sync task cancelled")


# --- one order, for a claim the database missed (T18.6, P-281) ------------------------------


@dataclass(frozen=True)
class Lookup:
    found: bool
    status: Optional[str] = None


def lookup_lock() -> asyncio.Lock:
    """The sync's lock: a lookup never races a run storing the same order."""
    return _lock


async def lookup_order(order_id: str) -> Optional[Lookup]:
    """Ask TikTok for one order and store it like the sync would. Call it holding
    ``lookup_lock()``. ``None`` when TikTok wasn't asked (the sync isn't ``on``, the code isn't
    an order id) or the call failed (logged); the claim then stays "not found"."""
    if not ORDER_ID_SHAPE.fullmatch(order_id) or sync_mode() != ON:
        return None
    try:
        sync = _app_sync()
        auth = await sync.tokens.current(sync.client)
        found = await sync.client.get_orders(auth.access_token, auth.shop_cipher, [order_id])
    except Exception as exc:
        logger.warning(
            "tiktok_claim_lookup_failed",
            extra={
                "event": "tiktok.claim_lookup.failed",
                "order_sn": order_id,
                "error": type(exc).__name__,
                "detail": str(exc)[:200] if isinstance(exc, TikTokError) else None,
            },
        )
        return None
    mapped = [m for m in (map_order(o) for o in found) if m is not None and m.order_id == order_id]
    if not mapped:
        logger.info(
            "tiktok_claim_lookup",
            extra={"event": "tiktok.claim_lookup", "order_sn": order_id, "found": False},
        )
        return Lookup(found=False)
    stored = await _store_in_db(mapped)
    await _after_store(stored)
    stored_now = stored.inserted + stored.updated > 0
    status = mapped[0].status if stored_now else None
    logger.info(
        "tiktok_claim_lookup",
        extra={
            "event": "tiktok.claim_lookup",
            "order_sn": order_id,
            "found": True,
            "order_status": mapped[0].marketplace_status,
            "stored": stored_now,
        },
    )
    return Lookup(found=True, status=status)
