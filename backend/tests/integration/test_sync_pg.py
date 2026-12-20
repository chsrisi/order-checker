"""T4.8: the order upsert refreshes existing orders and respects retention (PostgreSQL)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from src.models import (
    ILImageInfo,
    ODItemList,
    ODPackageList,
    ODRecipientAddress,
    MarketplaceOrder,
    MarketplacePackage,
    MarketplaceOrderLine,
    MarketplaceRecipient,
    ShpOrderDetails,
)
from src.services import queries

from .factories import add_order, add_user


def _detail(sn, status="PROCESSED", ship_by=None, item="Synthetic A", note="note"):
    return ShpOrderDetails(
        order_sn=sn,
        order_status=status,
        ship_by_date=ship_by or datetime.now(UTC) + timedelta(days=2),
        note=note,
        item_list=[
            ODItemList(
                item_id=900000001,
                item_name=item,
                item_sku="Z90_001",
                model_quantity_purchased=2,
                image_info=ILImageInfo(image_url="http://example.invalid/i.jpg"),
            )
        ],
        package_list=[
            ODPackageList(
                package_number=f"PKG-{sn}", logistics_status="LOGISTICS_READY", shipping_carrier="X"
            )
        ],
        split_up=False,
        recipient_address=ODRecipientAddress(name="New Name", city="New City"),
    )


def test_old_open_order_cancelled_upstream_leaves_active_list(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, "OLD-OPEN", status="PROCESSED")
        add_order(db, "DONE-ONE", status="PROCESSED", done=True)
        db.commit()
    assert queries.local_active_order_sns(exclude=["SOMETHING"]) == ["OLD-OPEN"]
    assert queries.local_active_order_sns(exclude=["OLD-OPEN"]) == []

    queries.sync_shopee_orders_to_db([([_detail("OLD-OPEN", status="CANCELLED")], {}, set())])
    assert "OLD-OPEN" not in {o.order_sn for o in queries.get_all_shopee_order_data()}


def test_existing_order_gets_ship_by_items_and_recipient_refreshed(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, "EXISTING", status="READY_TO_SHIP", recipient=True, note="old")
        db.commit()
    new_ship_by = datetime.now(UTC) + timedelta(days=5)
    queries.sync_shopee_orders_to_db(
        [([_detail("EXISTING", ship_by=new_ship_by, item="Renamed")], {}, set())]
    )
    with pg_session_factory() as db:
        (order,) = queries.get_all_shopee_order_data()
        assert abs(order.ship_by.replace(tzinfo=UTC) - new_ship_by) < timedelta(seconds=1)
        assert order.status == "PROCESSED" and order.shipping_carrier == "X"
        items = db.execute(select(MarketplaceOrderLine)).scalars().all()
        assert [(i.item_name, i.model_quantity_purchased) for i in items] == [("Renamed", 2)]
        recipient = db.execute(select(MarketplaceRecipient)).scalar_one()
        assert (recipient.name, recipient.city) == ("New Name", "New City")


def test_resync_never_restores_purged_buyer_data(pg_session_factory):
    long_ago = datetime.now(UTC) - timedelta(days=45)
    with pg_session_factory() as db:
        add_order(db, "OLD-DONE", status="COMPLETED", done=True, done_at=long_ago, note="n")
        db.commit()
    queries.purge_recipient_data(datetime.now(UTC) - timedelta(days=30))

    queries.sync_shopee_orders_to_db([([_detail("OLD-DONE", status="COMPLETED")], {}, set())])
    with pg_session_factory() as db:
        assert db.execute(select(MarketplaceRecipient)).all() == []
        assert {i.note for i in db.execute(select(MarketplacePackage)).scalars()} == {None}


def test_failed_packages_keep_their_tracking_number(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, "TRACKED", status="PROCESSED", tracking="TRK-KEEP")
        db.commit()
    detail = _detail("TRACKED")
    detail.package_list[0].package_number = "PKG-TRACKED"
    queries.sync_shopee_orders_to_db([([detail], {}, {"PKG-TRACKED"})])
    with pg_session_factory() as db:
        assert db.execute(select(MarketplacePackage.tracking_number)).scalar_one() == "TRK-KEEP"


def test_sync_names_the_owners_of_orders_that_left_the_active_list(pg_session_factory):
    """V2_PICKING_DELTA Q83."""
    plan = {  # sn: (owner, done, status before, status now)
        "CANCELLED": ("alice", False, "PROCESSED", "CANCELLED"),
        "CANCELLED2": ("alice", False, "READY_TO_SHIP", "IN_CANCEL"),
        "SHIPPED": ("bob", False, "PROCESSED", "SHIPPED"),
        "STAYS": ("carol", False, "READY_TO_SHIP", "PROCESSED"),
        "DONE": ("dave", True, "PROCESSED", "COMPLETED"),
        "GONE": ("erin", False, "SHIPPED", "COMPLETED"),
        "FREE": (None, False, "PROCESSED", "CANCELLED"),
    }
    with pg_session_factory() as db:
        for name in ("alice", "bob", "carol", "dave", "erin"):
            add_user(db, name)
        db.flush()
        for sn, (_, done, before, _) in plan.items():
            add_order(db, sn, status=before, done=done)
        db.flush()
        for sn, (owner, *_) in plan.items():
            db.get(MarketplaceOrder, sn).owner_user = owner
        db.commit()
    details = [_detail(sn, status=now) for sn, (_, _, _, now) in plan.items()]
    details.append(_detail("NEW", status="CANCELLED"))
    assert queries.sync_shopee_orders_to_db([(details, {}, set())]) == ["alice", "bob"]
    # A second sync finds nothing new to tell.
    assert queries.sync_shopee_orders_to_db([(details, {}, set())]) == []


def _packages(*pairs):
    return [
        ODPackageList(package_number=n, logistics_status=s, shipping_carrier="X") for n, s in pairs
    ]


def _infos(pg_session_factory, sn):
    with pg_session_factory() as db:
        rows = db.execute(
            select(MarketplacePackage)
            .where(MarketplacePackage.order_sn == sn)
            .order_by(MarketplacePackage.id)
        ).scalars()
        return {r.package_number: r for r in rows}


def test_rearranged_shipment_supersedes_the_old_package(pg_session_factory):
    """T16.3: Shopee issues a new package number and stops returning the old one."""
    first = _detail("REARR")
    first.package_list = _packages(("OLD", "LOGISTICS_READY"))
    queries.sync_shopee_orders_to_db([([first], {}, set())])
    again = _detail("REARR")
    again.package_list = _packages(("OLD", "LOGISTICS_INVALID"), ("NEW", "LOGISTICS_PICKUP_DONE"))
    queries.sync_shopee_orders_to_db([([again], {}, set())])
    # Shopee now stops returning OLD altogether
    last = _detail("REARR")
    last.package_list = _packages(("NEW", "LOGISTICS_DELIVERY_DONE"))
    queries.sync_shopee_orders_to_db([([last], {}, set())])

    infos = _infos(pg_session_factory, "REARR")
    assert set(infos) == {"OLD", "NEW"}  # nothing deleted
    assert infos["OLD"].superseded_at is not None
    assert infos["OLD"].logistics_status == "LOGISTICS_INVALID"  # kept as it was last seen
    assert infos["NEW"].superseded_at is None
    assert infos["NEW"].logistics_status == "LOGISTICS_DELIVERY_DONE"


def test_dead_package_that_shopee_still_returns_is_not_superseded(pg_session_factory):
    detail = _detail("DEAD")
    detail.package_list = _packages(("A", "LOGISTICS_INVALID"), ("B", "LOGISTICS_PICKUP_DONE"))
    queries.sync_shopee_orders_to_db([([detail], {}, set())])
    queries.sync_shopee_orders_to_db([([detail], {}, set())])
    infos = _infos(pg_session_factory, "DEAD")
    assert infos["A"].superseded_at is None and infos["A"].logistics_status == "LOGISTICS_INVALID"


def test_package_that_comes_back_is_no_longer_superseded(pg_session_factory):
    one = _detail("BACK")
    one.package_list = _packages(("A", "LOGISTICS_READY"))
    two = _detail("BACK")
    two.package_list = _packages(("B", "LOGISTICS_READY"))
    queries.sync_shopee_orders_to_db([([one], {}, set())])
    queries.sync_shopee_orders_to_db([([two], {}, set())])
    assert _infos(pg_session_factory, "BACK")["A"].superseded_at is not None
    queries.sync_shopee_orders_to_db([([one], {}, set())])
    infos = _infos(pg_session_factory, "BACK")
    assert infos["A"].superseded_at is None and infos["B"].superseded_at is not None


def test_empty_package_list_supersedes_nothing(pg_session_factory):
    detail = _detail("EMPTY")
    queries.sync_shopee_orders_to_db([([detail], {}, set())])
    emptied = _detail("EMPTY")
    emptied.package_list = []
    queries.sync_shopee_orders_to_db([([emptied], {}, set())])
    assert _infos(pg_session_factory, "EMPTY")["PKG-EMPTY"].superseded_at is None


def test_order_missing_from_the_sync_is_left_alone(pg_session_factory):
    """A failed chunk never reaches the upsert: its orders' packages must not change."""
    queries.sync_shopee_orders_to_db([([_detail("KEPT")], {}, set())])
    queries.sync_shopee_orders_to_db([([_detail("OTHER")], {}, set())])
    assert _infos(pg_session_factory, "KEPT")["PKG-KEPT"].superseded_at is None


def test_failed_tracking_package_is_still_a_returned_package(pg_session_factory):
    detail = _detail("FAILTRK")
    queries.sync_shopee_orders_to_db([([detail], {}, set())])
    queries.sync_shopee_orders_to_db([([detail], {}, {"PKG-FAILTRK"})])
    assert _infos(pg_session_factory, "FAILTRK")["PKG-FAILTRK"].superseded_at is None


def test_same_package_number_on_two_orders_stays_separate(pg_session_factory):
    a, b = _detail("TWIN-A"), _detail("TWIN-B")
    a.package_list = _packages(("SHARED", "LOGISTICS_READY"))
    b.package_list = _packages(("SHARED", "LOGISTICS_PICKUP_DONE"))
    queries.sync_shopee_orders_to_db([([a, b], {}, set())])
    queries.sync_shopee_orders_to_db([([a, b], {}, set())])
    assert _infos(pg_session_factory, "TWIN-A")["SHARED"].logistics_status == "LOGISTICS_READY"
    assert (
        _infos(pg_session_factory, "TWIN-B")["SHARED"].logistics_status == "LOGISTICS_PICKUP_DONE"
    )


def test_upsert_waits_for_another_writer_holding_the_sync_lock(pg_session_factory):
    """Writers in other processes (scripts.reconcile_packages, a second worker) take turns: the
    upsert waits on the advisory lock, then sees the other writer's rows (no duplicate insert)."""
    import threading

    from sqlalchemy import func

    from src.services.queries.orders import SYNC_UPSERT_LOCK_KEY

    other = pg_session_factory()
    other.execute(select(func.pg_advisory_xact_lock(SYNC_UPSERT_LOCK_KEY)))
    detail = _detail("LOCKED")
    done = threading.Event()
    errors: list[BaseException] = []

    def run():
        try:
            queries.sync_shopee_orders_to_db([([detail], {}, set())])
        except BaseException as exc:  # surfaced below
            errors.append(exc)
        finally:
            done.set()

    worker = threading.Thread(target=run)
    worker.start()
    try:
        assert not done.wait(0.5)  # blocked while the other writer holds the lock
        # The other writer stores the same order and package, then commits (releases the lock).
        add_order(other, "LOCKED")
        other.flush()
        other.add(
            MarketplacePackage(order_sn="LOCKED", package_number="PKG-LOCKED", logistics_status="X")
        )
        other.commit()
        assert done.wait(10)
    finally:
        other.close()
        worker.join(10)
    assert not errors, errors
    infos = _infos(pg_session_factory, "LOCKED")
    assert list(infos) == ["PKG-LOCKED"]
    assert infos["PKG-LOCKED"].logistics_status == "LOGISTICS_READY"


# --- order times (T19.3, P-290) ---------------------------------------------------------------


def test_shopee_sync_stores_the_order_times_and_never_moves_ready_at(pg_session_factory):
    now = datetime(2026, 12, 12, 11, 0, tzinfo=UTC)
    first = _detail("TIMES-1", status="READY_TO_SHIP").model_copy(
        update={"create_time": 1797071388, "pay_time": 1797071399}
    )
    queries.sync_shopee_orders_to_db([([first], {}, set())], now=now)
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, "TIMES-1")
        assert order is not None
        assert order.marketplace_created_at == datetime(2026, 12, 12, 10, 29, 48, tzinfo=UTC)
        assert order.paid_at == datetime(2026, 12, 12, 10, 29, 59, tzinfo=UTC)
        assert order.ready_at == order.paid_at
        assert order.first_seen_at == now

    # a later sync with other times moves nothing but what the marketplace changed
    again = first.model_copy(update={"order_status": "PROCESSED", "pay_time": 1797071500})
    queries.sync_shopee_orders_to_db([([again], {}, set())], now=now + timedelta(hours=2))
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, "TIMES-1")
        assert order is not None
        assert order.ready_at == datetime(2026, 12, 12, 10, 29, 59, tzinfo=UTC)
        assert order.first_seen_at == now


def test_shopee_cod_is_ready_when_placed_and_unpaid_is_not_ready(pg_session_factory):
    cod = _detail("TIMES-COD", status="READY_TO_SHIP").model_copy(
        update={"create_time": 1797071388, "pay_time": 0}
    )
    unpaid = _detail("TIMES-UNPAID", status="UNPAID").model_copy(update={"create_time": 1797071388})
    queries.sync_shopee_orders_to_db([([cod, unpaid], {}, set())])
    with pg_session_factory() as db:
        cod_row = db.get(MarketplaceOrder, "TIMES-COD")
        unpaid_row = db.get(MarketplaceOrder, "TIMES-UNPAID")
        assert cod_row is not None and unpaid_row is not None
        assert cod_row.paid_at is None
        assert cod_row.ready_at == cod_row.marketplace_created_at
        assert unpaid_row.ready_at is None


def test_an_order_stored_before_the_times_gets_ready_at_but_no_first_seen(pg_session_factory):
    with pg_session_factory() as db:
        add_order(db, "TIMES-OLD", status="READY_TO_SHIP")
        db.commit()
    detail = _detail("TIMES-OLD", status="READY_TO_SHIP").model_copy(
        update={"create_time": 1797071388, "pay_time": 1797071399}
    )
    queries.sync_shopee_orders_to_db([([detail], {}, set())])
    with pg_session_factory() as db:
        order = db.get(MarketplaceOrder, "TIMES-OLD")
        assert order is not None
        assert order.first_seen_at is None
        assert order.ready_at == datetime(2026, 12, 12, 10, 29, 59, tzinfo=UTC)
