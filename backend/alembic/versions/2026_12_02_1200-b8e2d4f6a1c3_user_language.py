"""auth.users.language: the worker's own language (IMPLEMENTATION_PLAN T10.7, V2_LOCALIZATION_DELTA
rounds 4-5)

Additive: one nullable column, guarded by the CHECK ``ck_users_language`` (``'id'`` or ``'en'``).
NULL means the default, Indonesian. Nothing is backfilled (LQ20). Downgrade drops the column, so
every account goes back to the default.

Revision ID: b8e2d4f6a1c3
Revises: a7d1c3e5f2b4
Create Date: 2026-12-02 12:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8e2d4f6a1c3"
down_revision: Union[str, Sequence[str], None] = "a7d1c3e5f2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("language", sa.String(), nullable=True), schema="auth")
    op.create_check_constraint(
        "ck_users_language",
        "users",
        "language IS NULL OR language IN ('id', 'en')",
        schema="auth",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_language", "users", schema="auth", type_="check")
    op.drop_column("users", "language", schema="auth")
