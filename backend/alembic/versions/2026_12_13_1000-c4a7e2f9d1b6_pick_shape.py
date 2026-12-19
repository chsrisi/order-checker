"""orders.pick_item_entries: the v2 shape, after v1 (IMPLEMENTATION_PLAN T21.3, P-301)

Every pick belongs to exactly one order or one task line (v1's pool of picks without either is
gone: V1_CLEANUP_DELTA Q7 counted none), and an order has one line per SKU. v1 could race in a
second line for the same order and SKU; those are merged into the oldest (quantities added,
stock allocations moved to it) when they have the same owner. Anything else stops the upgrade
with the rows named and nothing changed.

Downgrade drops the two constraints; merged lines stay merged.

Revision ID: c4a7e2f9d1b6
Revises: bf4a8c6d0e35
Create Date: 2026-12-13 10:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4a7e2f9d1b6"
down_revision: Union[str, Sequence[str], None] = "bf4a8c6d0e35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "pick_item_entries"
SCHEMA = "orders"
CHECK = "ck_pick_item_entries_target"
UNIQUE = "uq_pick_item_entries_order_sku"


def _stop(problem: str, rows) -> None:
    listed = ", ".join(str(tuple(r)) for r in rows[:20])
    raise RuntimeError(f"pick_shape: {problem} ({len(rows)}): {listed}. Nothing was changed.")


def upgrade() -> None:
    conn = op.get_bind()
    pool = conn.execute(
        sa.text(
            "SELECT id, sku, qty, owner_user FROM orders.pick_item_entries "
            "WHERE order_sn IS NULL AND task_line_id IS NULL ORDER BY id"
        )
    ).all()
    if pool:
        _stop("v1 pool picks left; run scripts.release_unassigned_picks --confirm on 1.x", pool)
    both = conn.execute(
        sa.text(
            "SELECT id, order_sn, task_line_id FROM orders.pick_item_entries "
            "WHERE order_sn IS NOT NULL AND task_line_id IS NOT NULL ORDER BY id"
        )
    ).all()
    if both:
        _stop("picks with both an order and a task line", both)

    duplicates = conn.execute(
        sa.text(
            "SELECT order_sn, sku, array_agg(id ORDER BY id) AS ids, "
            "count(DISTINCT owner_user) AS owners, count(*) FILTER (WHERE owner_user IS NULL) "
            "AS ownerless FROM orders.pick_item_entries WHERE order_sn IS NOT NULL "
            "GROUP BY order_sn, sku HAVING count(*) > 1 ORDER BY order_sn, sku"
        )
    ).all()
    conflicting = [(d.order_sn, d.sku, d.ids) for d in duplicates if d.owners > 1 or d.ownerless]
    if conflicting:
        _stop("order lines picked twice by different owners", conflicting)
    for d in duplicates:
        keep, others = d.ids[0], list(d.ids[1:])
        params = {"keep": keep, "others": others}
        conn.execute(
            sa.text(
                "UPDATE orders.pick_item_entries SET "
                "qty = (SELECT sum(qty) FROM orders.pick_item_entries "
                "WHERE id = :keep OR id = ANY(:others)), "
                "timestamp = (SELECT max(timestamp) FROM orders.pick_item_entries "
                "WHERE id = :keep OR id = ANY(:others)) WHERE id = :keep"
            ),
            params,
        )
        conn.execute(
            sa.text(
                "UPDATE orders.pick_stock_allocations SET pick_entry_id = :keep "
                "WHERE pick_entry_id = ANY(:others)"
            ),
            params,
        )
        conn.execute(
            sa.text("DELETE FROM orders.pick_item_entries WHERE id = ANY(:others)"),
            {"others": others},
        )

    op.create_check_constraint(
        CHECK, TABLE, "(order_sn IS NULL) <> (task_line_id IS NULL)", schema=SCHEMA
    )
    op.create_index(
        UNIQUE,
        TABLE,
        ["order_sn", "sku"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("order_sn IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(UNIQUE, table_name=TABLE, schema=SCHEMA)
    op.drop_constraint(CHECK, TABLE, schema=SCHEMA, type_="check")
