"""Order times (T19.3, P-290, P-292; CONSOLE_COMPACT_DELTA round 5): the rules, no database."""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Optional

from src.services import order_times as ot

# The server samples of 12 Dec 2026 (delta round 5), as UTC.
SHOPEE_CREATE = datetime(2026, 12, 12, 10, 29, 48, tzinfo=UTC)  # 17:29:48 WIB
SHOPEE_PAY = datetime(2026, 12, 12, 10, 29, 59, tzinfo=UTC)
TT_CREATE = datetime(2026, 12, 12, 8, 19, 24, tzinfo=UTC)  # 15:19:24 WIB
TT_PAID = datetime(2026, 12, 12, 8, 19, 57, tzinfo=UTC)
TT_UPDATE = datetime(2026, 12, 12, 8, 28, 19, tzinfo=UTC)  # 502 s after paid: the hold's end


@dataclass
class Row:
    marketplace_created_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None
    first_seen_at: Optional[datetime] = None
    ready_at: Optional[datetime] = None


def test_seconds_zero_and_junk_are_none():
    assert ot.from_seconds(1797071399) == datetime(2026, 12, 12, 10, 29, 59, tzinfo=UTC)
    assert ot.from_seconds(0) is None  # Shopee's "not yet"
    assert ot.from_seconds(None) is None
    assert ot.from_seconds(True) is None


def test_shopee_ready_is_the_payment_else_the_order_time():
    assert ot.shopee_ready("READY_TO_SHIP", SHOPEE_CREATE, SHOPEE_PAY) == SHOPEE_PAY
    assert ot.shopee_ready("READY_TO_SHIP", SHOPEE_CREATE, None) == SHOPEE_CREATE  # COD
    assert ot.shopee_ready("PROCESSED", SHOPEE_CREATE, SHOPEE_PAY) == SHOPEE_PAY
    assert ot.shopee_ready("UNPAID", SHOPEE_CREATE, None) is None


def test_tiktok_ready_is_the_update_that_ends_the_hold():
    assert ot.tiktok_ready("AWAITING_SHIPMENT", TT_CREATE, TT_PAID, TT_UPDATE) == TT_UPDATE
    # COD: no paid_time, measured from the order time
    cod_update = TT_CREATE + timedelta(seconds=507)
    assert ot.tiktok_ready("AWAITING_SHIPMENT", TT_CREATE, None, cod_update) == cod_update


def test_tiktok_ready_falls_back_to_the_payment():
    late = TT_PAID + timedelta(hours=3)  # a later update, e.g. after the sync was down
    assert ot.tiktok_ready("AWAITING_SHIPMENT", TT_CREATE, TT_PAID, late) == TT_PAID
    early = TT_PAID - timedelta(seconds=1)
    assert ot.tiktok_ready("AWAITING_SHIPMENT", TT_CREATE, TT_PAID, early) == TT_PAID
    # first seen past awaiting shipment: the update is something later
    assert ot.tiktok_ready("AWAITING_COLLECTION", TT_CREATE, TT_PAID, TT_UPDATE) == TT_PAID
    assert ot.tiktok_ready("AWAITING_SHIPMENT", None, None, TT_UPDATE) == TT_UPDATE
    assert ot.tiktok_ready("AWAITING_SHIPMENT", None, None, None) is None


def test_ready_at_is_set_once_and_first_seen_only_on_insert():
    now = datetime(2026, 12, 12, 11, 0, tzinfo=UTC)
    row = Row()
    ot.apply_times(
        row, created=SHOPEE_CREATE, paid=None, ready=SHOPEE_CREATE, now=now, inserted=True
    )
    assert (row.first_seen_at, row.ready_at, row.paid_at) == (now, SHOPEE_CREATE, None)
    later = now + timedelta(hours=1)
    ot.apply_times(
        row, created=SHOPEE_CREATE, paid=SHOPEE_PAY, ready=SHOPEE_PAY, now=later, inserted=False
    )
    assert row.ready_at == SHOPEE_CREATE  # never moved
    assert row.paid_at == SHOPEE_PAY
    assert row.first_seen_at == now

    old = Row()  # stored before T19.3
    ot.apply_times(old, created=None, paid=None, ready=None, now=later, inserted=False)
    assert old.first_seen_at is None and old.ready_at is None


def test_after_cutoff_on_the_business_clock():
    assert ot.after_cutoff(SHOPEE_PAY, time(17, 0)) is True  # 17:29 WIB
    assert ot.after_cutoff(TT_UPDATE, time(17, 0)) is False  # 15:28 WIB
    assert ot.after_cutoff(datetime(2026, 12, 12, 10, 0, tzinfo=UTC), time(17, 0)) is True  # 17:00
    assert ot.after_cutoff(datetime(2026, 12, 12, 9, 59, 59, tzinfo=UTC), time(17, 0)) is False
    assert ot.after_cutoff(None) is False
    assert ot.ORDER_DAY_CUTOFF == time(17, 0)  # the default


def test_shown_time_prefers_ready():
    assert ot.shown_time(Row(ready_at=TT_UPDATE, first_seen_at=TT_PAID)) == TT_UPDATE
    assert ot.shown_time(Row(first_seen_at=TT_PAID)) == TT_PAID
    assert ot.shown_time(Row()) is None
