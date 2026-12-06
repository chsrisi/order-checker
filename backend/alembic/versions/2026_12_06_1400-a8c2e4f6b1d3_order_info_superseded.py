"""shopee.order_info.superseded_at and one row per package (IMPLEMENTATION_PLAN T16.2, P-257)

A re-arranged Shopee shipment gets a new package number and Shopee stops returning the old
one; the sync marks such a row superseded instead of deleting it (T16.3). Nullable and
additive: existing rows get NULL (not superseded).

`(order_sn, package_number)` becomes unique. If the table already holds a duplicate the
upgrade stops with a message instead of picking a winner; clean the rows by hand and rerun.
Rows without a package number are not affected (NULLs are distinct). Downgrade drops both.

Revision ID: a8c2e4f6b1d3
Revises: d7e9a1c3b5f2
Create Date: 2026-12-06 14:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a8c2e4f6b1d3"
down_revision: Union[str, Sequence[str], None] = "d7e9a1c3b5f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CONSTRAINT = "uq_order_info_order_sn_package_number"


def upgrade() -> None:
    duplicates = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT order_sn, package_number, count(*) FROM shopee.order_info"
                " WHERE package_number IS NOT NULL"
                " GROUP BY order_sn, package_number HAVING count(*) > 1"
                " ORDER BY order_sn LIMIT 10"
            )
        )
        .all()
    )
    if duplicates:
        shown = "; ".join(f"{sn} {pkg} x{n}" for sn, pkg, n in duplicates)
        raise RuntimeError(
            "shopee.order_info has duplicate (order_sn, package_number) rows, first ones: "
            f"{shown}. Remove the extra rows by hand, then run the migration again."
        )
    op.add_column(
        "order_info",
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        schema="shopee",
    )
    op.create_unique_constraint(
        CONSTRAINT, "order_info", ["order_sn", "package_number"], schema="shopee"
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, "order_info", schema="shopee", type_="unique")
    op.drop_column("order_info", "superseded_at", schema="shopee")
