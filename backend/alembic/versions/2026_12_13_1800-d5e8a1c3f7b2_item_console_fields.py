"""warehouse.items.console_fields: label fields edited in the console (T22.4, P-312)

IMPLEMENTATION_PLAN T22.4; LABEL_PRINTING_DELTA D16, D20, D21.

The names of the item's fields the console owns. The workbook import keeps their values and
reports what it would have changed; handing a field back removes its name. Additive: an empty
array for every existing item. Downgrade drops the column (the edited values stay in their
columns, only the ownership is forgotten).

Revision ID: d5e8a1c3f7b2
Revises: c4a7e2f9d1b6
Create Date: 2026-12-13 18:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d5e8a1c3f7b2"
down_revision: Union[str, Sequence[str], None] = "c4a7e2f9d1b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column(
            "console_fields",
            postgresql.ARRAY(sa.String()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        schema="warehouse",
    )


def downgrade() -> None:
    op.drop_column("items", "console_fields", schema="warehouse")
