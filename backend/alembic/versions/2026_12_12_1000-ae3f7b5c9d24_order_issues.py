"""marketplace.order_issues: what a sync could not handle (IMPLEMENTATION_PLAN T18.5, P-279)

One row per order and reason, reopened when seen again. ``order_id`` is no foreign key: an order
without a deadline is reported but never stored. Never buyer data.

Revision ID: ae3f7b5c9d24
Revises: 9d2e6f4a8b13
Create Date: 2026-12-12 10:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ae3f7b5c9d24"
down_revision: Union[str, Sequence[str], None] = "9d2e6f4a8b13"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "order_issues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("order_id", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("detail", sa.String(), nullable=True),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("source", "order_id", "reason", name="uq_order_issues_order_reason"),
        schema="marketplace",
    )
    op.create_index(
        "ix_marketplace_order_issues_resolved_at",
        "order_issues",
        ["resolved_at"],
        schema="marketplace",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_marketplace_order_issues_resolved_at", table_name="order_issues", schema="marketplace"
    )
    op.drop_table("order_issues", schema="marketplace")
