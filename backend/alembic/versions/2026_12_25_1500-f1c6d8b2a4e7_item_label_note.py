"""warehouse.items.label_note: the default note on an item's labels (LABEL_PRINTING_DELTA D41)

Edited in the console only; the workbook import has no such column. Additive and nullable.
Downgrade drops the column with the saved notes.

Revision ID: f1c6d8b2a4e7
Revises: e7b3c9d1a5f8
Create Date: 2026-12-25 15:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1c6d8b2a4e7"
down_revision: Union[str, Sequence[str], None] = "e7b3c9d1a5f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("items", sa.Column("label_note", sa.String(), nullable=True), schema="warehouse")


def downgrade() -> None:
    op.drop_column("items", "label_note", schema="warehouse")
