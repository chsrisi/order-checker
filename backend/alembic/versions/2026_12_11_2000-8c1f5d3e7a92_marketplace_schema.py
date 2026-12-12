"""Order tables out of the "shopee" schema, marketplace ids as text (IMPLEMENTATION_PLAN T18.1)

Renames only (P-271): no row is copied, every key and link is kept.

- shopee.orders, order_info, order_item_list, order_recipient_address become
  marketplace.orders, packages, order_lines, recipients.
- warehouse.bom_headers_marketplace and bom_details_marketplace become listing_boms and
  listing_bom_parts, keyed by (source, listing_id). ``source`` comes from the old free-text
  ``marketplace`` column; a value other than Shopee stops the upgrade, because nothing read that
  column and guessing could attach a BOM to the wrong listing.
- Ids the marketplace issued become text (P-285). Model id 0 meant "no variant": NULL now.
- warehouse.shopee_items, which nothing read, is dropped. The workbook can recreate its data.

The code before this revision can't run on the result: downgrade before rolling back. The
downgrade recreates shopee_items empty and loses nothing else: a listing BOM of another
marketplace is tagged ``v3:<source>`` and comes back as it was (BACK_TAG).

Revision ID: 8c1f5d3e7a92
Revises: a8c2e4f6b1d3
Create Date: 2026-12-11 20:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c1f5d3e7a92"
down_revision: Union[str, Sequence[str], None] = "a8c2e4f6b1d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# old schema.table -> new schema.table
TABLES = (
    ("shopee", "orders", "marketplace", "orders"),
    ("shopee", "order_info", "marketplace", "packages"),
    ("shopee", "order_item_list", "marketplace", "order_lines"),
    ("shopee", "order_recipient_address", "marketplace", "recipients"),
)
BOMS = "warehouse.listing_boms"
PARTS = "warehouse.listing_bom_parts"
OLD_FK = "bom_details_marketplace_shopee_id_fkey"
NEW_FK = "fk_listing_bom_parts_listing"


def _ddl(statement: str) -> None:
    """Run a statement built from this migration's own constants (TABLES, BOMS, PARTS, the
    constraint names) or from index names read from the catalog: no input reaches it, and DDL
    can't take identifiers as bound parameters."""
    # nosemgrep: python.lang.security.audit.formatted-sql-query.formatted-sql-query, python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query -- identifiers are constants of this migration or catalog names, no input
    op.execute(statement)


def _rename_indexes(old: str, new: str, schema: str, table: str) -> None:
    """Plain indexes named after the table follow it, so models and database agree."""
    names = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT indexname FROM pg_indexes WHERE schemaname = :s AND tablename = :t"
                " AND indexname LIKE :p"
            ),
            {"s": schema, "t": table, "p": old.replace("_", r"\_") + r"\_%"},
        )
        .scalars()
        .all()
    )
    for name in names:
        _ddl(f'ALTER INDEX "{schema}"."{name}" RENAME TO "{new + name[len(old) :]}"')


def _drop_schema_if_ours(schema: str) -> None:
    """Only an empty schema this role owns: one made by another role stays, harmlessly."""
    owned = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT pg_has_role(current_user, nspowner, 'USAGE') FROM pg_namespace"
                " WHERE nspname = :s"
            ),
            {"s": schema},
        )
        .scalar()
    )
    if owned:
        _ddl(f'DROP SCHEMA "{schema}"')


# The old version never reads `marketplace`. A downgrade writes `v3:<source>` there for a listing
# BOM of another marketplace (imported for TikTok, T18.7), and the upgrade takes exactly that
# back, so a rollback doesn't block the next deploy (T18.12). Other free text still stops it.
BACK_TAG = "^v3:[a-z_]+$"


def upgrade() -> None:
    bind = op.get_bind()
    odd = (
        bind.execute(
            sa.text(
                "SELECT DISTINCT marketplace FROM warehouse.bom_headers_marketplace"
                " WHERE lower(trim(coalesce(marketplace, ''))) NOT IN ('', 'shopee')"
                " AND marketplace !~ :tag"
                " ORDER BY 1 LIMIT 10"
            ),
            {"tag": BACK_TAG},
        )
        .scalars()
        .all()
    )
    if odd:
        raise RuntimeError(
            "warehouse.bom_headers_marketplace has rows of another marketplace: "
            f"{', '.join(odd)}. Correct or remove them, then run the migration again."
        )

    op.execute("CREATE SCHEMA IF NOT EXISTS marketplace")
    for schema, table, new_schema, new_table in TABLES:
        _ddl(f"ALTER TABLE {schema}.{table} SET SCHEMA {new_schema}")
        if table != new_table:
            _ddl(f"ALTER TABLE {new_schema}.{table} RENAME TO {new_table}")
        _rename_indexes(
            f"ix_{schema}_{table}", f"ix_{new_schema}_{new_table}", new_schema, new_table
        )
    op.execute(
        "ALTER TABLE marketplace.packages RENAME CONSTRAINT"
        " uq_order_info_order_sn_package_number TO uq_packages_order_sn_package_number"
    )
    op.execute(
        "ALTER TABLE marketplace.order_lines"
        " ALTER item_id TYPE varchar USING item_id::text,"
        " ALTER model_id TYPE varchar USING nullif(model_id, 0)::text"
    )

    _ddl(f"ALTER TABLE warehouse.bom_details_marketplace DROP CONSTRAINT {OLD_FK}")
    op.execute("ALTER TABLE warehouse.bom_headers_marketplace RENAME TO listing_boms")
    op.execute("ALTER TABLE warehouse.bom_details_marketplace RENAME TO listing_bom_parts")
    for table in (BOMS, PARTS):
        _ddl(f"ALTER TABLE {table} RENAME shopee_id TO listing_id")
        _ddl(f"ALTER TABLE {table} ALTER listing_id TYPE varchar USING listing_id::text")
        _ddl(f"ALTER TABLE {table} ADD source varchar")
    # A row a downgrade tagged keeps its source (see BACK_TAG); every other row was Shopee's.
    op.execute(
        sa.text(
            "UPDATE warehouse.listing_boms SET source = CASE WHEN marketplace ~ :tag"
            " THEN substr(marketplace, 4) ELSE 'shopee' END"
        ).bindparams(tag=BACK_TAG)
    )
    _ddl(f"UPDATE {PARTS} p SET source = b.source FROM {BOMS} b WHERE b.listing_id = p.listing_id")
    for table in (BOMS, PARTS):
        _ddl(f"ALTER TABLE {table} ALTER source SET NOT NULL")
    _ddl(f"ALTER TABLE {BOMS} DROP CONSTRAINT bom_headers_marketplace_pkey")
    _ddl(f"ALTER TABLE {BOMS} ADD CONSTRAINT listing_boms_pkey PRIMARY KEY (source, listing_id)")
    _ddl(f"ALTER TABLE {BOMS} DROP COLUMN marketplace")
    _ddl(
        f"ALTER TABLE {PARTS} ADD CONSTRAINT {NEW_FK} FOREIGN KEY (source, listing_id)"
        f" REFERENCES {BOMS} (source, listing_id)"
    )

    op.drop_table("shopee_items", schema="warehouse")
    _drop_schema_if_ours("shopee")


def downgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS shopee")
    op.create_table(
        "shopee_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.String(), nullable=True),
        sa.Column("item_name", sa.String(), nullable=True),
        sa.Column("model_id", sa.String(), nullable=True),
        sa.Column("model_name", sa.String(), nullable=True),
        sa.Column("has_variant", sa.Boolean(), nullable=True),
        sa.Column("sku", sa.String(), nullable=True),
        sa.Column("sell_price_factor", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("factor_x", sa.Float(), nullable=True),
        sa.Column("factor_plus", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["sku"], ["warehouse.items.sku"]),
        sa.PrimaryKeyConstraint("id"),
        schema="warehouse",
    )

    _ddl(f"ALTER TABLE {PARTS} DROP CONSTRAINT {NEW_FK}")
    _ddl(f"ALTER TABLE {BOMS} ADD marketplace varchar")
    _ddl(
        f"UPDATE {BOMS} SET marketplace = CASE WHEN source = 'shopee' THEN 'SHOPEE'"
        " ELSE 'v3:' || source END"
    )
    _ddl(f"ALTER TABLE {BOMS} DROP CONSTRAINT listing_boms_pkey")
    for table in (BOMS, PARTS):
        _ddl(f"ALTER TABLE {table} DROP COLUMN source")
        _ddl(f"ALTER TABLE {table} ALTER listing_id TYPE bigint USING listing_id::bigint")
        _ddl(f"ALTER TABLE {table} RENAME listing_id TO shopee_id")
    _ddl(f"ALTER TABLE {BOMS} RENAME TO bom_headers_marketplace")
    _ddl(f"ALTER TABLE {PARTS} RENAME TO bom_details_marketplace")
    op.execute(
        "ALTER TABLE warehouse.bom_headers_marketplace"
        " ADD CONSTRAINT bom_headers_marketplace_pkey PRIMARY KEY (shopee_id)"
    )
    _ddl(
        f"ALTER TABLE warehouse.bom_details_marketplace ADD CONSTRAINT {OLD_FK}"
        " FOREIGN KEY (shopee_id) REFERENCES warehouse.bom_headers_marketplace (shopee_id)"
    )

    op.execute(
        "ALTER TABLE marketplace.order_lines"
        " ALTER item_id TYPE bigint USING item_id::bigint,"
        " ALTER model_id TYPE bigint USING model_id::bigint"
    )
    op.execute(
        "ALTER TABLE marketplace.packages RENAME CONSTRAINT"
        " uq_packages_order_sn_package_number TO uq_order_info_order_sn_package_number"
    )
    for schema, table, new_schema, new_table in TABLES:
        _rename_indexes(
            f"ix_{new_schema}_{new_table}", f"ix_{schema}_{table}", new_schema, new_table
        )
        if table != new_table:
            _ddl(f"ALTER TABLE {new_schema}.{new_table} RENAME TO {table}")
        _ddl(f"ALTER TABLE {new_schema}.{table} SET SCHEMA {schema}")
    _drop_schema_if_ours("marketplace")
