"""marketplace.orders: source, platform, marketplace_status, delivery_option (T18.2, P-286)

Every stored order is Shopee's. ``source`` is the connection an order came through: each sync
touches only its own. ``platform`` is where the buyer ordered, for people to read.

The downgrade stops while another source's order is stored: the code before this revision would
send that order's number to Shopee and treat it as Shopee's.

Revision ID: 9d2e6f4a8b13
Revises: 8c1f5d3e7a92
Create Date: 2026-12-11 21:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9d2e6f4a8b13"
down_revision: Union[str, Sequence[str], None] = "8c1f5d3e7a92"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for name in ("source", "platform"):
        # The default fills the stored orders, then goes: a new order has to say where it is from.
        op.add_column(
            "orders",
            sa.Column(name, sa.String(), nullable=False, server_default="shopee"),
            schema="marketplace",
        )
        op.alter_column("orders", name, server_default=None, schema="marketplace")
    for name in ("marketplace_status", "delivery_option"):
        op.add_column("orders", sa.Column(name, sa.String(), nullable=True), schema="marketplace")


def downgrade() -> None:
    others = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM marketplace.orders WHERE source <> 'shopee'"))
        .scalar_one()
    )
    if others:
        raise RuntimeError(
            f"{others} order(s) from another marketplace are stored, and the older version would "
            "treat them as Shopee's. Turn that marketplace's sync off instead of downgrading."
        )
    for name in ("delivery_option", "marketplace_status", "platform", "source"):
        op.drop_column("orders", name, schema="marketplace")
