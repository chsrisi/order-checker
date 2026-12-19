"""marketplace.orders: order times (IMPLEMENTATION_PLAN T19.3, P-290)

Four nullable columns: the marketplace's creation and payment times, our first sight of the
order, and when it became processable (``ready_at``, set once). Existing rows stay empty until
the next sync fills what it can (``first_seen_at`` stays empty for them).

Revision ID: bf4a8c6d0e35
Revises: ae3f7b5c9d24
Create Date: 2026-12-12 22:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bf4a8c6d0e35"
down_revision: Union[str, Sequence[str], None] = "ae3f7b5c9d24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = ("marketplace_created_at", "paid_at", "first_seen_at", "ready_at")


def upgrade() -> None:
    for name in COLUMNS:
        op.add_column(
            "orders",
            sa.Column(name, sa.DateTime(timezone=True), nullable=True),
            schema="marketplace",
        )


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column("orders", name, schema="marketplace")
