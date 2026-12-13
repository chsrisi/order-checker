"""The picks table's v2 shape (IMPLEMENTATION_PLAN T21.3, P-301): migration ``c4a7e2f9d1b6``
and the constraints it adds."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from src.models import PickItemEntry

from .conftest import alembic_config, reset_schemas
from .factories import add_order, add_user

BEFORE = "bf4a8c6d0e35"
SHAPE = "c4a7e2f9d1b6"


@pytest.fixture
def migrate(pg_url):
    """An empty database at the revision before the shape; back at head afterwards."""
    from alembic import command

    engine = create_engine(pg_url)
    cfg = alembic_config(pg_url)

    def run(sql, **params):
        with engine.begin() as conn:
            result = conn.execute(text(sql), params)
            return [tuple(r) for r in result] if result.returns_rows else None

    reset_schemas(engine)
    command.upgrade(cfg, BEFORE)
    run("INSERT INTO auth.users (username, password_hash, scope) VALUES ('op', 'x', 'client')")
    run("INSERT INTO auth.users (username, password_hash, scope) VALUES ('ana', 'x', 'client')")
    run(
        "INSERT INTO marketplace.orders"
        " (order_sn, split_up, ship_by, status, done, owner_user, source, platform)"
        " VALUES ('S1', false, now(), 'PROCESSED', false, 'op', 'shopee', 'shopee')"
    )
    try:
        yield cfg, run
    finally:
        reset_schemas(engine)
        command.upgrade(cfg, "head")
        engine.dispose()


def _pick(run, sku, qty, owner="op", order_sn="S1", allocated=()):
    (entry_id,) = run(
        "INSERT INTO orders.pick_item_entries (sku, qty, order_sn, timestamp, owner_user)"
        " VALUES (:sku, :qty, :order_sn, now(), :owner) RETURNING id",
        sku=sku,
        qty=qty,
        order_sn=order_sn,
        owner=owner,
    )[0]
    for location, n in allocated:
        run(
            "INSERT INTO orders.pick_stock_allocations (pick_entry_id, sku, location, qty,"
            " created_at) VALUES (:id, :sku, :location, :n, now())",
            id=entry_id,
            sku=sku,
            location=location,
            n=n,
        )
    return entry_id


def _constraints(run):
    return run(
        "SELECT conname FROM pg_constraint WHERE conname = 'ck_pick_item_entries_target'"
        " UNION ALL SELECT indexname FROM pg_indexes"
        " WHERE indexname = 'uq_pick_item_entries_order_sku'"
    )


def test_a_pool_pick_stops_the_upgrade_and_changes_nothing(migrate):
    from alembic import command

    cfg, run = migrate
    _pick(run, "A", 2, order_sn=None)
    with pytest.raises(RuntimeError, match="v1 pool picks left"):
        command.upgrade(cfg, SHAPE)
    assert run("SELECT sku, qty, order_sn FROM orders.pick_item_entries") == [("A", 2, None)]
    assert _constraints(run) == []


def test_duplicates_of_different_owners_stop_the_upgrade(migrate):
    from alembic import command

    cfg, run = migrate
    _pick(run, "A", 2, owner="op")
    _pick(run, "A", 1, owner="ana")
    with pytest.raises(RuntimeError, match="different owners"):
        command.upgrade(cfg, SHAPE)
    assert len(run("SELECT id FROM orders.pick_item_entries")) == 2


def test_duplicates_merge_into_the_oldest_with_their_allocations(migrate):
    from alembic import command

    cfg, run = migrate
    keep = _pick(run, "A", 2, allocated=(("L1", 2),))
    _pick(run, "A", 3, allocated=(("L1", 1), ("L2", 1)))  # one short
    other = _pick(run, "B", 1, allocated=(("L3", 1),))

    command.upgrade(cfg, SHAPE)

    assert run("SELECT id, sku, qty FROM orders.pick_item_entries ORDER BY id") == [
        (keep, "A", 5),
        (other, "B", 1),
    ]
    assert run(
        "SELECT pick_entry_id, location, qty FROM orders.pick_stock_allocations ORDER BY location"
    ) == [(keep, "L1", 2), (keep, "L1", 1), (keep, "L2", 1), (other, "L3", 1)]
    assert len(_constraints(run)) == 2

    command.downgrade(cfg, BEFORE)
    assert _constraints(run) == []
    assert run("SELECT qty FROM orders.pick_item_entries ORDER BY id") == [(5,), (1,)]


def test_a_pick_without_an_order_or_task_is_refused(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "op")
        db.add(PickItemEntry(sku="A", qty=1, owner_user="op"))
        with pytest.raises(IntegrityError, match="ck_pick_item_entries_target"):
            db.commit()


def test_an_order_has_one_line_per_sku(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "op")
        add_order(db, "S1", owner="op")
        db.add(PickItemEntry(sku="A", qty=1, order_sn="S1", owner_user="op"))
        db.commit()
        db.add(PickItemEntry(sku="A", qty=1, order_sn="S1", owner_user="op"))
        with pytest.raises(IntegrityError, match="uq_pick_item_entries_order_sku"):
            db.commit()
