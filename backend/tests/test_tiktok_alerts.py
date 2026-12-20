"""T18.8: the TikTok connection's technical warnings (LQ1). Pure rules; business time +07:00."""

from datetime import UTC, datetime, timedelta

import pytest

from src.services.tiktok import alerts as al
from src.services.tiktok.tokens import TikTokAuth

# 2026-12-12 10:00 in business time (+07:00).
NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC).timestamp()
DAY = 86400


def auth(days_left=60.0):
    return TikTokAuth("AT", "RT", int(NOW + 5 * DAY), int(NOW + days_left * DAY), "7", "c")


def run(**kw):
    args = dict(
        mode="on",
        auth=auth(),
        last_good=int(NOW - 120),
        last_tokopedia=int(NOW - 3600),
        since=int(NOW - 30 * DAY),
        interval=300,
        now=NOW,
    )
    args.update(kw)
    return [(w.code, w.days) for w in al.evaluate(**args)]


def test_all_well_is_quiet():
    assert run() == []


@pytest.mark.parametrize("mode", ["off"])
def test_nothing_while_the_sync_is_off(mode):
    assert run(mode=mode, auth=None, last_good=None, last_tokopedia=1) == []


def test_not_connected():
    assert run(auth=None, last_good=None) == [(al.NOT_CONNECTED, None)]


@pytest.mark.parametrize(("days", "warned"), [(14.5, False), (14.0, True), (3.2, True)])
def test_the_authorization_end_from_fourteen_days(days, warned):
    assert run(auth=auth(days)) == ([(al.AUTHORIZATION_ENDING, days)] if warned else [])


def test_a_failing_sync_warns_and_keeps_the_tokopedia_alarm_quiet():
    old = int(NOW - al.FAILING_MIN_SECONDS - 60)
    assert run(last_good=old, last_tokopedia=int(NOW - 10 * DAY)) == [(al.SYNC_FAILING, None)]
    assert run(last_good=None) == [(al.SYNC_FAILING, None)]


def test_a_long_interval_widens_the_failing_limit():
    assert run(last_good=int(NOW - 3000), interval=1200) == []


def _local(day: int, hour: int) -> int:
    """December ``day`` at ``hour`` business time, as Unix seconds."""
    return int((datetime(2026, 12, day, hour, tzinfo=UTC) - timedelta(hours=7)).timestamp())


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        (_local(11, 9), []),  # yesterday
        (_local(10, 23), []),  # one full day (the 11th) without
        (_local(9, 23), [(al.NO_TOKOPEDIA, 2.0)]),  # the 10th and the 11th without
        (_local(5, 12), [(al.NO_TOKOPEDIA, 6.0)]),
    ],
)
def test_no_tokopedia_counts_whole_business_days(last, expected):
    assert run(last_tokopedia=last, since=_local(1, 0)) == expected


def test_business_days_not_utc_days():
    # 23:30 on the 9th in business time is 16:30 UTC on the 9th; 00:30 on the 10th business
    # time is still the 9th in UTC. The second is one day fewer without.
    assert run(last_tokopedia=_local(9, 23), since=None) == [(al.NO_TOKOPEDIA, 2.0)]
    late = int((datetime(2026, 12, 9, 17, 30, tzinfo=UTC)).timestamp())  # 00:30 on the 10th
    assert run(last_tokopedia=late, since=None) == []


def test_never_any_tokopedia_counts_from_the_first_good_run():
    assert run(last_tokopedia=None, since=_local(11, 8)) == []
    assert run(last_tokopedia=None, since=_local(8, 8)) == [(al.NO_TOKOPEDIA, 3.0)]
    assert run(last_tokopedia=None, since=None) == []
