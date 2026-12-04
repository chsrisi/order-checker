"""auth.devices.config (IMPLEMENTATION_PLAN T8.5, V2_DEVICE_CONTROL_DELTA DC8, P-73)

Per-device settings pushed to the operator app: only the keys set for that device (server
profile addresses, scan input, scanner suffix). Nullable and additive: existing devices get
NULL (nothing pushed). Downgrade drops the column and the pushed settings with it; the apps
keep the values they already applied.

Revision ID: d7e9a1c3b5f2
Revises: c3f5a7b9d1e2
Create Date: 2026-12-05 09:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d7e9a1c3b5f2"
down_revision: Union[str, Sequence[str], None] = "c3f5a7b9d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "devices",
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema="auth",
    )


def downgrade() -> None:
    op.drop_column("devices", "config", schema="auth")
