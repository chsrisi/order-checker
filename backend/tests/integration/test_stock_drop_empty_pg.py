"""T13.1 (P-79, V2_STOCK_DELTA MQ17): the empty-row script removes only rows at exactly 0 with
no location, logs each one, and never touches anything else (PostgreSQL)."""

import pytest
from sqlalchemy import select

from scripts import stock_drop_empty
from src.models import Stock, StocksLog
from src.services import queries

from .factories import add_item, add_stock


@pytest.fixture(params=["multi", "single"])
def mode(request, monkeypatch):
    monkeypatch.setenv("STOCK_LOCATION_MODE", request.param)
    monkeypatch.setenv("STOCK_STRICT", "0")
    return request.param


def _seed(factory):
    with factory() as db:
        for sku in ("NULL0", "BLANK0", "SPACE0", "NEG", "LOC0", "HAS", "HASLOC"):
            add_item(db, sku)
        add_stock(db, "NULL0", 0, None)
        add_stock(db, "BLANK0", 0, "")
        add_stock(db, "SPACE0", 0, "  ")
        add_stock(db, "NEG", -2, None)
        add_stock(db, "LOC0", 0, "203")
        add_stock(db, "HAS", 4, None)
        add_stock(db, "HASLOC", 5, "210")
        db.commit()


def _rows(factory):
    with factory() as db:
        return sorted((s.sku, s.stock, s.location) for s in db.execute(select(Stock)).scalars())


def _logs(factory):
    with factory() as db:
        rows = db.execute(select(StocksLog).order_by(StocksLog.sku)).scalars()
        return [(r.sku, r.reason, r.delta, r.before, r.after, r.actor) for r in rows]


KEPT = [("HAS", 4, None), ("HASLOC", 5, "210"), ("LOC0", 0, "203"), ("NEG", -2, None)]


def test_the_dry_run_counts_and_changes_nothing(pg_session_factory, mode, capsys):
    _seed(pg_session_factory)
    before = _rows(pg_session_factory)
    assert stock_drop_empty.main([]) == 0
    out = capsys.readouterr().out
    assert "3 empty row(s)" in out
    assert "1 negative without a location" in out and "1 at 0 with a location" in out
    assert _rows(pg_session_factory) == before
    assert _logs(pg_session_factory) == []


def test_confirm_removes_only_the_empty_rows_and_logs_each(pg_session_factory, mode):
    _seed(pg_session_factory)
    assert stock_drop_empty.main(["--confirm"]) == 0
    assert _rows(pg_session_factory) == KEPT
    actor = stock_drop_empty.ACTOR
    assert _logs(pg_session_factory) == [
        (sku, "drop_empty", 0, 0, 0, actor) for sku in ("BLANK0", "NULL0", "SPACE0")
    ]

    # A second run finds nothing.
    assert stock_drop_empty.main(["--confirm"]) == 0
    assert _rows(pg_session_factory) == KEPT
    assert len(_logs(pg_session_factory)) == 3


def test_a_removed_item_still_shows_no_location(pg_session_factory, mode):
    _seed(pg_session_factory)
    stock_drop_empty.main(["--confirm"])
    (item,) = queries.find_warehouse_items("NULL0")
    assert item.location in (None, "")
    # Counting it at a location afterwards creates its first row there.
    queries.update_or_move_stock("NULL0", 3, "eko", mode="set", location="203")
    assert ("NULL0", 3, "203") in _rows(pg_session_factory)
