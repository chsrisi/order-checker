"""auth.users.scope CHECK and auth.audit_log (IMPLEMENTATION_PLAN T11.3, DEV_SCOPE_DELTA
DQ2, DQ13; P-48, P-51)

The role column only accepts ``client``, ``admin`` and ``dev`` (``ck_users_scope``). Before
deploying, check production with ``SELECT scope, count(*) FROM auth.users GROUP BY 1``: another
value makes this migration fail. ``auth.audit_log`` records maintenance actions.

Downgrade drops the table and the CHECK; a ``dev`` account would then be a role with no
permissions (fail closed), so remove it first if the code goes back too.

Revision ID: c3f5a7b9d1e2
Revises: b8e2d4f6a1c3
Create Date: 2026-12-04 12:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c3f5a7b9d1e2"
down_revision: Union[str, Sequence[str], None] = "b8e2d4f6a1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_users_scope", "users", "scope IN ('client', 'admin', 'dev')", schema="auth"
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target", sa.String(), nullable=True),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("result", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        schema="auth",
    )
    op.create_index("ix_auth_audit_log_at", "audit_log", ["at"], schema="auth")


def downgrade() -> None:
    op.drop_index("ix_auth_audit_log_at", table_name="audit_log", schema="auth")
    op.drop_table("audit_log", schema="auth")
    op.drop_constraint("ck_users_scope", "users", schema="auth", type_="check")
