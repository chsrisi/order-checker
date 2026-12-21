"""auth.service_keys: hashed keys of sister services (T24.1, P-332)

IMPLEMENTATION_PLAN T24.1; UNIFIED_LOGIN_SPEC F3; UNIFIED_LOGIN_DELTA U3.

One row per key a sister service (routers) presents to the internal app as
``ocs_<id>.<secret>``. Only the SHA-256 of the secret is stored. Additive: a new table, nothing
else changes. Downgrade drops it, which revokes every service key.

Revision ID: e7b3c9d1a5f8
Revises: d5e8a1c3f7b2
Create Date: 2026-12-21 12:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e7b3c9d1a5f8"
down_revision: Union[str, Sequence[str], None] = "d5e8a1c3f7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "service_keys",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("secret_hash", sa.String(), nullable=False),
        sa.Column("audience", sa.String(), nullable=False),
        sa.Column(
            "scopes",
            postgresql.ARRAY(sa.String()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        schema="auth",
    )
    op.create_index("ix_auth_service_keys_name", "service_keys", ["name"], schema="auth")


def downgrade() -> None:
    op.drop_index("ix_auth_service_keys_name", table_name="service_keys", schema="auth")
    op.drop_table("service_keys", schema="auth")
