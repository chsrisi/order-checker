import pytest
from sqlalchemy import create_engine, inspect

from .conftest import ALL_SCHEMAS, APP_SCHEMAS, alembic_config, reset_schemas

EXPECTED_TABLES = {
    "auth": {"users", "refresh_tokens"},
    "orders": {"outbound_items", "tags", "pick_item_entries"},
    "marketplace": {"orders", "packages", "recipients", "order_lines"},
    "warehouse": {"items", "stocks", "stocks_log", "bom_headers", "listing_boms"},
}


def test_upgrade_from_empty_creates_every_schema_table(pg_engine):
    inspector = inspect(pg_engine)
    for schema, tables in EXPECTED_TABLES.items():
        assert tables <= set(inspector.get_table_names(schema=schema)), schema


def test_upgrade_creates_its_schemas_on_a_database_without_any(pg_url):
    """init.sql makes only the role: env.py and the migrations create every schema."""
    from alembic import command

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        assert not set(ALL_SCHEMAS) & set(inspect(engine).get_schema_names())
        command.upgrade(alembic_config(pg_url), "head")
        schemas = set(inspect(engine).get_schema_names())
        assert {"alembic", *APP_SCHEMAS} <= schemas
        assert "shopee" not in schemas  # made by e09271f5005e, emptied and dropped by 8c1f5d3e7a92
        assert "alembic_version" in inspect(engine).get_table_names(schema="alembic")
    finally:
        engine.dispose()


def test_full_downgrade_and_reupgrade_round_trip(pg_url):
    """Every migration's downgrade() must work; ends at head so later tests see a fresh schema."""
    from alembic import command

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        assert "stocks" in inspect(engine).get_table_names(schema="warehouse")
    finally:
        engine.dispose()


def test_session_factory_routes_queries_to_postgres(pg_session_factory):
    from src.services import queries

    queries.create_user("pg_user", "hash", scope="client")
    assert queries.get_user_data("pg_user").scope == "client"


def test_models_match_migrated_schema(pg_engine):
    """Autogenerate against head must find nothing: models and migrations agree."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from src.models import Base

    with pg_engine.connect() as conn:
        ctx = MigrationContext.configure(
            conn,
            opts={"include_schemas": True, "version_table_schema": "alembic"},
        )
        diff = [
            d
            for d in compare_metadata(ctx, Base.metadata)
            if not (d[0] == "remove_table" and d[1].schema == "alembic")
        ]
    assert diff == []


def test_timestamptz_migration_keeps_every_instant(pg_url):
    """V2_ORDERS_DELTA R4.3: stored values are UTC, whatever zone the migrating session uses."""
    from datetime import UTC, datetime

    from alembic import command
    from sqlalchemy import text

    zoned = create_engine(pg_url, connect_args={"options": "-c timezone=Asia/Jakarta"})
    database = zoned.url.database
    try:
        reset_schemas(zoned)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "e5b8f3a1c2d4")
        with zoned.begin() as conn:
            conn.execute(text(f"ALTER DATABASE \"{database}\" SET timezone TO 'Asia/Jakarta'"))
            conn.execute(
                text(
                    "INSERT INTO shopee.orders (order_sn, split_up, ship_by, status, done)"
                    " VALUES ('S', false, '2026-11-24 16:30:00', 'PROCESSED', false)"
                )
            )
        command.upgrade(cfg, "a8c2e4f6b1d3")  # the last one with these table names
        with zoned.connect() as conn:
            ship_by = conn.execute(text("SELECT ship_by FROM shopee.orders")).scalar_one()
        assert ship_by == datetime(2026, 11, 24, 16, 30, tzinfo=UTC)
        command.downgrade(cfg, "e5b8f3a1c2d4")
        with zoned.connect() as conn:
            ship_by = conn.execute(text("SELECT ship_by FROM shopee.orders")).scalar_one()
        assert ship_by == datetime(2026, 11, 24, 16, 30)
    finally:
        with zoned.begin() as conn:
            conn.execute(text(f'ALTER DATABASE "{database}" RESET timezone'))
        reset_schemas(zoned)
        command.upgrade(alembic_config(pg_url), "head")
        zoned.dispose()


def test_tasks_downgrade_drops_task_picks_and_keeps_order_picks(pg_url):
    """T9.1: below the tasks revision no task pick may survive as a v1 unassigned pick. The
    rows are written below T21.3's shape (``c4a7e2f9d1b6``), which forbids the pool row."""
    from alembic import command
    from sqlalchemy import text

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "bf4a8c6d0e35")
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO auth.users VALUES ('eko', 'x', 'client')"))
            task_id = conn.execute(
                text(
                    "INSERT INTO orders.tasks (type, status, created_by, created_at)"
                    " VALUES ('pick', 'open', 'boss', now()) RETURNING id"
                )
            ).scalar_one()
            line_id = conn.execute(
                text(
                    "INSERT INTO orders.task_lines (task_id, kind, sku, qty)"
                    " VALUES (:t, 'leaf', 'A01_001', 2) RETURNING id"
                ),
                {"t": task_id},
            ).scalar_one()
            for owner, line in (("eko", None), (None, line_id)):
                entry = conn.execute(
                    text(
                        "INSERT INTO orders.pick_item_entries"
                        " (sku, qty, timestamp, owner_user, task_line_id)"
                        " VALUES ('A01_001', 2, now(), :o, :l) RETURNING id"
                    ),
                    {"o": owner, "l": line},
                ).scalar_one()
                conn.execute(
                    text(
                        "INSERT INTO orders.pick_stock_allocations"
                        " (pick_entry_id, sku, location, qty, created_at)"
                        " VALUES (:e, 'A01_001', 'A1', 2, now())"
                    ),
                    {"e": entry},
                )
        command.downgrade(cfg, "f6c9a4b2d3e5")
        with engine.connect() as conn:
            owners = conn.execute(text("SELECT owner_user FROM orders.pick_item_entries")).all()
            allocations = conn.execute(
                text("SELECT count(*) FROM orders.pick_stock_allocations")
            ).scalar_one()
        assert owners == [("eko",)] and allocations == 1
    finally:
        reset_schemas(engine)
        command.upgrade(alembic_config(pg_url), "head")
        engine.dispose()


def test_order_info_superseded_migration(pg_url):
    """T16.2: the duplicate guard stops the upgrade; once clean it adds the column and the
    constraint, and the downgrade removes both."""
    from alembic import command
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "d7e9a1c3b5f2")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO shopee.orders (order_sn, split_up, ship_by, status, done)"
                    " VALUES ('S1', false, now(), 'PROCESSED', false)"
                )
            )
            for _ in range(2):
                conn.execute(
                    text(
                        "INSERT INTO shopee.order_info (order_sn, package_number)"
                        " VALUES ('S1', 'P1')"
                    )
                )
        with pytest.raises(RuntimeError, match="S1 P1 x2"):
            command.upgrade(cfg, "a8c2e4f6b1d3")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM shopee.order_info WHERE id = (SELECT max(id) FROM shopee.order_info)"
                )
            )
            conn.execute(text("INSERT INTO shopee.order_info (order_sn) VALUES ('S1'), ('S1')"))
        command.upgrade(cfg, "a8c2e4f6b1d3")
        with engine.connect() as conn:
            superseded = conn.execute(
                text("SELECT superseded_at FROM shopee.order_info WHERE package_number = 'P1'")
            ).scalar_one()
        assert superseded is None
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                text("INSERT INTO shopee.order_info (order_sn, package_number) VALUES ('S1', 'P1')")
            )
        command.downgrade(cfg, "d7e9a1c3b5f2")
        with engine.connect() as conn:
            columns = {
                c
                for (c,) in conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns"
                        " WHERE table_schema = 'shopee' AND table_name = 'order_info'"
                    )
                )
            }
        assert "superseded_at" not in columns
    finally:
        reset_schemas(engine)
        command.upgrade(alembic_config(pg_url), "head")
        engine.dispose()


def _exec(engine, *statements):
    from sqlalchemy import text

    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _rows(engine, query):
    from sqlalchemy import text

    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text(query))]


OLD_LAYOUT = (
    "INSERT INTO auth.users (username, password_hash, scope) VALUES ('w', 'x', 'client')",
    "INSERT INTO shopee.orders (order_sn, split_up, ship_by, status, done, owner_user)"
    " VALUES ('S1', false, now(), 'PROCESSED', false, 'w')",
    "INSERT INTO shopee.order_info (order_sn, package_number, tracking_number)"
    " VALUES ('S1', 'P1', 'T1')",
    "INSERT INTO shopee.order_item_list (order_sn, item_id, model_id)"
    " VALUES ('S1', 123456789012, 0), ('S1', 5, 987654321098)",
    "INSERT INTO shopee.order_recipient_address (order_sn, name) VALUES ('S1', 'N')",
    "INSERT INTO orders.pick_item_entries (sku, qty, order_sn, owner_user, timestamp)"
    " VALUES ('A', 1, 'S1', 'w', now())",
    "INSERT INTO warehouse.items (sku) VALUES ('A')",
    "INSERT INTO warehouse.bom_headers_marketplace (shopee_id, marketplace)"
    " VALUES (987654321098, 'SHOPEE'), (7, NULL)",
    "INSERT INTO warehouse.bom_details_marketplace (id, shopee_id, component_sku)"
    " VALUES (1, 987654321098, 'A')",
    "INSERT INTO warehouse.shopee_items (item_id) VALUES ('1')",
)
OLD_LINES = [(1, 123456789012, 0), (2, 5, 987654321098)]


def test_marketplace_schema_migration(pg_url):
    """T18.1: the order tables move and their ids become text; every row and link survives, both
    ways."""
    from alembic import command
    from sqlalchemy.exc import IntegrityError

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "a8c2e4f6b1d3")
        _exec(engine, *OLD_LAYOUT)
        assert _rows(
            engine, "SELECT id, item_id, model_id FROM shopee.order_item_list ORDER BY id"
        ) == (OLD_LINES)

        command.upgrade(cfg, "8c1f5d3e7a92")
        assert _rows(
            engine, "SELECT id, item_id, model_id FROM marketplace.order_lines ORDER BY id"
        ) == [(1, "123456789012", None), (2, "5", "987654321098")]
        assert _rows(engine, "SELECT order_sn, owner_user FROM marketplace.orders") == [("S1", "w")]
        assert _rows(
            engine, "SELECT package_number, tracking_number FROM marketplace.packages"
        ) == [("P1", "T1")]
        assert _rows(engine, "SELECT name FROM marketplace.recipients") == [("N",)]
        assert _rows(
            engine, "SELECT source, listing_id FROM warehouse.listing_boms ORDER BY listing_id"
        ) == [("shopee", "7"), ("shopee", "987654321098")]
        assert _rows(engine, "SELECT source, listing_id FROM warehouse.listing_bom_parts") == [
            ("shopee", "987654321098")
        ]
        schemas = inspect(engine).get_schema_names()
        assert "shopee" not in schemas
        for broken in (  # the links still hold
            "DELETE FROM marketplace.orders",
            "DELETE FROM warehouse.listing_boms",
            "INSERT INTO marketplace.packages (order_sn, package_number) VALUES ('S1', 'P1')",
            "INSERT INTO orders.pick_item_entries (sku, qty, order_sn, owner_user, timestamp)"
            " VALUES ('A', 1, 'NOPE', 'w', now())",
        ):
            with pytest.raises(IntegrityError):
                _exec(engine, broken)
        # ids keep counting from where they were
        _exec(engine, "INSERT INTO marketplace.order_lines (order_sn) VALUES ('S1')")
        assert _rows(engine, "SELECT max(id) FROM marketplace.order_lines") == [(3,)]
        _exec(engine, "DELETE FROM marketplace.order_lines WHERE id = 3")

        command.downgrade(cfg, "a8c2e4f6b1d3")
        assert _rows(
            engine, "SELECT id, item_id, model_id FROM shopee.order_item_list ORDER BY id"
        ) == [(1, 123456789012, None), (2, 5, 987654321098)]
        assert _rows(engine, "SELECT order_sn FROM orders.pick_item_entries") == [("S1",)]
        assert _rows(
            engine,
            "SELECT shopee_id, marketplace FROM warehouse.bom_headers_marketplace ORDER BY 1",
        ) == [(7, "SHOPEE"), (987654321098, "SHOPEE")]
        assert _rows(engine, "SELECT count(*) FROM warehouse.shopee_items") == [(0,)]
        assert "marketplace" not in inspect(engine).get_schema_names()
        command.upgrade(cfg, "8c1f5d3e7a92")  # and forward again
    finally:
        reset_schemas(engine)
        command.upgrade(alembic_config(pg_url), "head")
        engine.dispose()


def test_marketplace_schema_migration_refuses_another_marketplaces_bom(pg_url):
    from alembic import command

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "a8c2e4f6b1d3")
        _exec(
            engine,
            "INSERT INTO warehouse.bom_headers_marketplace (shopee_id, marketplace)"
            " VALUES (1, 'Lazada')",
        )
        with pytest.raises(RuntimeError, match="Lazada"):
            command.upgrade(cfg, "head")
        assert "order_info" in inspect(engine).get_table_names(schema="shopee")  # nothing moved
    finally:
        reset_schemas(engine)
        command.upgrade(alembic_config(pg_url), "head")
        engine.dispose()


def test_marketplace_schema_round_trip_keeps_tiktok_listing_boms(pg_url):
    """T18.12: a rollback after TikTok listing BOMs were imported must not block the next deploy.
    The downgrade tags them `v3:tiktok`, which the old version never reads, and the upgrade takes
    exactly that tag back; free text other than Shopee still stops it."""
    from alembic import command

    engine = create_engine(pg_url)
    try:
        reset_schemas(engine)
        cfg = alembic_config(pg_url)
        command.upgrade(cfg, "9d2e6f4a8b13")
        _exec(
            engine,
            "INSERT INTO warehouse.items (sku) VALUES ('A'), ('B')",
            "INSERT INTO warehouse.listing_boms (source, listing_id) VALUES"
            " ('shopee', '987654321098'), ('tiktok', '1729000000000000001')",
            "INSERT INTO warehouse.listing_bom_parts (source, listing_id, component_sku) VALUES"
            " ('shopee', '987654321098', 'A'), ('tiktok', '1729000000000000001', 'B')",
        )
        command.downgrade(cfg, "a8c2e4f6b1d3")
        assert _rows(
            engine,
            "SELECT shopee_id, marketplace FROM warehouse.bom_headers_marketplace ORDER BY 1",
        ) == [(987654321098, "SHOPEE"), (1729000000000000001, "v3:tiktok")]

        command.upgrade(cfg, "9d2e6f4a8b13")
        assert _rows(
            engine, "SELECT source, listing_id FROM warehouse.listing_boms ORDER BY listing_id"
        ) == [("tiktok", "1729000000000000001"), ("shopee", "987654321098")]
        assert _rows(
            engine,
            "SELECT source, listing_id, component_sku FROM warehouse.listing_bom_parts"
            " ORDER BY component_sku",
        ) == [("shopee", "987654321098", "A"), ("tiktok", "1729000000000000001", "B")]

        command.downgrade(cfg, "a8c2e4f6b1d3")
        _exec(
            engine,
            "UPDATE warehouse.bom_headers_marketplace SET marketplace = 'v3:Tik Tok'"
            " WHERE marketplace = 'v3:tiktok'",
        )
        with pytest.raises(RuntimeError, match="v3:Tik Tok"):
            command.upgrade(cfg, "head")
    finally:
        reset_schemas(engine)
        command.upgrade(alembic_config(pg_url), "head")
        engine.dispose()
