"""The TikTok connection's technical warnings, for devs only (IMPLEMENTATION_PLAN T18.8;
MARKETPLACE_DELTA D2, LQ1; P-279).

``evaluate`` is pure; ``current_warnings`` reads Redis and the settings. Nothing here warns while
``TIKTOK_SYNC`` is off. "No Tokopedia order" counts **calendar days in business time** without
one, and stays quiet while the sync is failing: that has its own warning, and an empty list from
a sync that doesn't run proves nothing.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Optional

from ...timezone import business_time
from .tokens import REDIS_KEY, WARN_DAYS, KeyValueStore, TikTokAuth
from . import sync as tiktok_sync

NOT_CONNECTED = "tiktok_not_connected"
AUTHORIZATION_ENDING = "tiktok_authorization_ending"
SYNC_FAILING = "tiktok_sync_failing"
NO_TOKOPEDIA = "no_tokopedia_orders"

QUIET_DAYS = 2  # full calendar days without a Tokopedia order before the warning
# The sync counts as failing once its last good run is older than this many intervals (or
# 30 minutes, whichever is longer).
FAILING_INTERVALS = 3
FAILING_MIN_SECONDS = 1800


@dataclass(frozen=True)
class Alert:
    code: str
    days: Optional[float] = None
    since: Optional[datetime] = None


def _at(seconds: Optional[int]) -> Optional[datetime]:
    return datetime.fromtimestamp(seconds, UTC) if seconds else None


def evaluate(
    *,
    mode: str,
    auth: Optional[TikTokAuth],
    last_good: Optional[int],
    last_tokopedia: Optional[int],
    since: Optional[int],
    interval: int,
    now: float,
) -> list[Alert]:
    if mode == tiktok_sync.OFF:
        return []
    found: list[Alert] = []
    if auth is None:
        found.append(Alert(NOT_CONNECTED))
    elif (days := auth.authorization_days_left(now)) <= WARN_DAYS:
        found.append(
            Alert(AUTHORIZATION_ENDING, days=round(days, 1), since=_at(auth.refresh_expires_at))
        )

    limit = max(FAILING_INTERVALS * interval, FAILING_MIN_SECONDS)
    if last_good is None or now - last_good > limit:
        if auth is not None:  # not connected says it already
            found.append(Alert(SYNC_FAILING, since=_at(last_good)))
        return found

    baseline = max(x for x in (last_tokopedia, since) if x) if (last_tokopedia or since) else None
    if baseline is not None:
        today = business_time(datetime.fromtimestamp(now, UTC)).date()
        last_day = business_time(datetime.fromtimestamp(baseline, UTC)).date()
        empty_days = (today - last_day).days - 1  # whole days between, today not counted
        if empty_days >= QUIET_DAYS:
            found.append(Alert(NO_TOKOPEDIA, days=float(empty_days), since=_at(last_tokopedia)))
    return found


def _int(raw: Optional[str]) -> Optional[int]:
    try:
        return int(raw) if raw else None
    except ValueError:
        return None


async def current_warnings(kv: KeyValueStore, now: Optional[float] = None) -> list[Alert]:
    mode = tiktok_sync.sync_mode()
    if mode == tiktok_sync.OFF:
        return []
    raw_auth = await kv.get(REDIS_KEY)
    raw_good = await kv.get(tiktok_sync.KEY_LAST_GOOD)
    return evaluate(
        mode=mode,
        auth=TikTokAuth.from_json(raw_auth) if raw_auth else None,
        last_good=int(json.loads(raw_good)["at"]) if raw_good else None,
        last_tokopedia=_int(await kv.get(tiktok_sync.KEY_LAST_TOKOPEDIA)),
        since=_int(await kv.get(tiktok_sync.KEY_SINCE)),
        interval=tiktok_sync.interval_seconds(),
        now=time.time() if now is None else now,
    )
