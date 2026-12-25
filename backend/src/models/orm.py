"""The database tables (SQLAlchemy). A change here comes with an Alembic migration."""

from __future__ import annotations

from datetime import datetime, UTC
from typing import List, Optional

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Integer,
    String,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Boolean,
    BigInteger,
    Float,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import relationship, Mapped, mapped_column, DeclarativeBase
from sqlalchemy.ext.associationproxy import association_proxy, AssociationProxy

from .common import DEAD_LOGISTICS_STATUSES, SOURCE_SHOPEE


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("language IS NULL OR language IN ('id', 'en')", name="ck_users_language"),
        CheckConstraint("scope IN ('client', 'admin', 'dev')", name="ck_users_scope"),
        {"schema": "auth"},
    )
    username: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    password_hash: Mapped[str] = mapped_column(String)
    scope: Mapped[str] = mapped_column(String)  # the role; permissions in src/permissions.py
    language: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    orders: Mapped[List["MarketplaceOrder"]] = relationship(
        "MarketplaceOrder", back_populates="owner"
    )
    pies: Mapped[List["PickItemEntry"]] = relationship("PickItemEntry", back_populates="owner")
    outbounds: Mapped[List["OutboundItem"]] = relationship("OutboundItem", back_populates="owner")


class AuditLog(Base):
    """Maintenance actions (T11.3, DEV_SCOPE_DELTA DQ13, P-51): who did what, with which inputs
    (never a password, token or code), and how it ended. Written by the service functions, so
    the console and the scripts (actor ``cli``) leave the same rows. Kept indefinitely."""

    __tablename__ = "audit_log"
    __table_args__ = {"schema": "auth"}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
    actor: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    target: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    # JSONB on PostgreSQL (the migration); plain JSON where unit tests build the schema on SQLite.
    inputs: Mapped[Optional[dict]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=True
    )
    ok: Mapped[bool] = mapped_column(Boolean)
    result: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class AuthSession(Base):
    """One login (V2_DELTA D3.2, IMPLEMENTATION_PLAN T6.2). Its id is the ``sid`` claim of every
    access and refresh token issued for that login; rotation keeps it. A session is live while
    ``revoked_at`` is NULL. Revoking (logout, password reset, admin "log out everywhere")
    sets ``revoked_at`` and deletes its refresh tokens, so the next request with any of its
    tokens gets 401. Rows are removed by the refresh-cleanup task once ``expires_at`` passed."""

    __tablename__ = "sessions"
    __table_args__ = {"schema": "auth"}
    id: Mapped[str] = mapped_column(String, primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey("auth.users.username"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ip_address: Mapped[Optional[str]] = mapped_column(String)
    agent: Mapped[Optional[str]] = mapped_column(String)
    # The v2 device this session registered from (T6.6); NULL for v1 apps and the admin.
    device_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("auth.devices.id", ondelete="SET NULL"), index=True
    )


class Device(Base):
    """A v2 operator device, identified by its Android Keystore public key (V2_SPEC §4A,
    IMPLEMENTATION_PLAN T6.6). Registered as ``pending`` at the first login; approval,
    revocation and the device credential (``token_hash``) come in step 8."""

    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'active', 'revoked')", name="ck_devices_status"),
        {"schema": "auth"},
    )
    id: Mapped[str] = mapped_column(String, primary_key=True)
    label: Mapped[Optional[str]] = mapped_column(String)
    model: Mapped[Optional[str]] = mapped_column(String)
    android_version: Mapped[Optional[str]] = mapped_column(String)
    app_version_code: Mapped[Optional[int]] = mapped_column(Integer)
    # Base64 DER SubjectPublicKeyInfo of the device's P-256 key.
    public_key: Mapped[str] = mapped_column(String, unique=True)
    status: Mapped[str] = mapped_column(String, default="pending")
    token_hash: Mapped[Optional[str]] = mapped_column(String)
    # Settings pushed to the app (T8.5, P-73): only the keys set for this device.
    config: Mapped[Optional[dict]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=True
    )
    # The operator who last registered or used it. ("current_user" is reserved in SQL.)
    current_username: Mapped[Optional[str]] = mapped_column(
        ForeignKey("auth.users.username", ondelete="SET NULL")
    )
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = {"schema": "auth"}
    jti: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(ForeignKey("auth.users.username"))
    session_id: Mapped[str] = mapped_column(
        ForeignKey("auth.sessions.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ip_address: Mapped[Optional[str]] = mapped_column(String)
    agent: Mapped[Optional[str]] = mapped_column(String)


class ServiceKey(Base):
    """A sister service's key (UNIFIED_LOGIN_SPEC F3, P-332): ``ocs_<id>.<secret>``, sent as a
    bearer token to the internal app. Only the SHA-256 of the secret is stored. Not a user: it
    can't log in, has no role, and appears in no account list. Several live keys may share a
    ``name`` so a rotation can overlap. Created and revoked by ``scripts.create_service_key``."""

    __tablename__ = "service_keys"
    __table_args__ = {"schema": "auth"}
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, index=True)
    secret_hash: Mapped[str] = mapped_column(String)
    audience: Mapped[str] = mapped_column(String)
    # text[] on PostgreSQL (the migration); JSON where unit tests build the schema on SQLite.
    scopes: Mapped[list[str]] = mapped_column(
        JSON().with_variant(ARRAY(String), "postgresql"), default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# marketplace
class MarketplaceOrder(Base):
    __tablename__ = "orders"
    __table_args__ = {"schema": "marketplace"}
    # One number, one order, whatever the marketplace: a scan holds nothing else (P-286).
    order_sn: Mapped[str] = mapped_column(String, index=True, primary_key=True)
    source: Mapped[str] = mapped_column(String, default=SOURCE_SHOPEE)
    # Where the buyer ordered, for people: shopee, tokopedia, tiktok_shop, ...
    platform: Mapped[str] = mapped_column(String, default="shopee")
    # The marketplace's own status, where ``status`` holds its Shopee equivalent.
    marketplace_status: Mapped[Optional[str]] = mapped_column(String)
    delivery_option: Mapped[Optional[str]] = mapped_column(String)
    split_up: Mapped[bool] = mapped_column(Boolean)
    ship_by: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    owner_user: Mapped[Optional[str]] = mapped_column(ForeignKey("auth.users.username"))
    status: Mapped[str] = mapped_column(String)
    shipping_carrier: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Order times (T19.3, P-290; src/domain/order_times.py): the marketplace's, our first
    # sight, and when the order became processable (set once).
    marketplace_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    owner: Mapped[Optional["User"]] = relationship("User", back_populates="orders")
    # Sorted, so "the first line" is the same on every read (BOM_RESOLUTION_TEST_REVIEW Q7).
    item_list: Mapped[List["MarketplaceOrderLine"]] = relationship(
        "MarketplaceOrderLine", back_populates="order", order_by="MarketplaceOrderLine.id"
    )
    recipient_address: Mapped["MarketplaceRecipient"] = relationship(
        "MarketplaceRecipient", back_populates="order"
    )
    # One row per package; split orders have several (T4.5).
    info: Mapped[List["MarketplacePackage"]] = relationship(
        "MarketplacePackage", back_populates="order", order_by="MarketplacePackage.id"
    )
    pies: Mapped[List["PickItemEntry"]] = relationship("PickItemEntry", back_populates="order")


class MarketplacePackage(Base):
    __tablename__ = "packages"
    __table_args__ = (
        UniqueConstraint("order_sn", "package_number", name="uq_packages_order_sn_package_number"),
        {"schema": "marketplace"},
    )
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    order_sn: Mapped[str] = mapped_column(ForeignKey("marketplace.orders.order_sn"))
    package_number: Mapped[Optional[str]] = mapped_column(String)
    logistics_status: Mapped[Optional[str]] = mapped_column(String)
    tracking_number: Mapped[Optional[str]] = mapped_column(String, index=True)
    pickup_code: Mapped[Optional[str]] = mapped_column(String)
    note: Mapped[Optional[str]] = mapped_column(String)
    # Set when Shopee stops returning this package (a re-arranged shipment gets a new number);
    # the row is kept as history (T16.2, P-257). Cleared if the package returns.
    superseded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    order: Mapped["MarketplaceOrder"] = relationship("MarketplaceOrder", back_populates="info")

    @property
    def live(self) -> bool:
        """A parcel to pack: Shopee still returns it and it is not replaced or cancelled
        (T16.4, P-259). A real split is two or more live packages; `split_up` says nothing."""
        return self.superseded_at is None and self.logistics_status not in DEAD_LOGISTICS_STATUSES


class MarketplaceRecipient(Base):
    __tablename__ = "recipients"
    __table_args__ = {"schema": "marketplace"}
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    order_sn: Mapped[str] = mapped_column(ForeignKey("marketplace.orders.order_sn"))
    name: Mapped[Optional[str]] = mapped_column(String)
    city: Mapped[Optional[str]] = mapped_column(String)

    order: Mapped["MarketplaceOrder"] = relationship(
        "MarketplaceOrder", back_populates="recipient_address"
    )


class MarketplaceOrderLine(Base):
    __tablename__ = "order_lines"
    __table_args__ = {"schema": "marketplace"}
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    order_sn: Mapped[str] = mapped_column(ForeignKey("marketplace.orders.order_sn"))
    # Ids the marketplace issued are text (P-285). No variant: model_id is NULL.
    item_id: Mapped[Optional[str]] = mapped_column(String)
    item_name: Mapped[Optional[str]] = mapped_column(String)
    item_sku: Mapped[Optional[str]] = mapped_column(String)
    model_id: Mapped[Optional[str]] = mapped_column(String)
    model_name: Mapped[Optional[str]] = mapped_column(String)
    model_sku: Mapped[Optional[str]] = mapped_column(String)
    model_quantity_purchased: Mapped[Optional[int]] = mapped_column(Integer)
    image_url: Mapped[Optional[str]] = mapped_column(String)

    order: Mapped["MarketplaceOrder"] = relationship("MarketplaceOrder", back_populates="item_list")


class MarketplaceOrderIssue(Base):
    """Something a sync could not handle for one order (IMPLEMENTATION_PLAN T18.5, P-279).

    One row per order and reason; seen again, it is reopened rather than duplicated. Never
    buyer data: ``detail`` holds a status, a field name or the like."""

    __tablename__ = "order_issues"
    __table_args__ = (
        UniqueConstraint("source", "order_id", "reason", name="uq_order_issues_order_reason"),
        {"schema": "marketplace"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String)
    # Not a foreign key: the order may never have been stored (no deadline, say).
    order_id: Mapped[str] = mapped_column(String)
    reason: Mapped[str] = mapped_column(String)
    detail: Mapped[Optional[str]] = mapped_column(String)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True)


# orders
class OutboundItem(Base):
    __tablename__ = "outbound_items"
    __table_args__ = {"schema": "orders"}
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    content: Mapped[str] = mapped_column(String, index=True)  # The scanned text
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    owner_user: Mapped[str] = mapped_column(ForeignKey("auth.users.username"))
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped["User"] = relationship("User", back_populates="outbounds")
    tags_rel: Mapped[List["OutboundTag"]] = relationship(
        "OutboundTag",
        back_populates="outbound",
        cascade="all, delete-orphan",
        lazy="joined",
    )
    tags: AssociationProxy[List[str]] = association_proxy(
        "tags_rel", "content", creator=lambda c: OutboundTag(content=c)
    )


class OutboundTag(Base):
    __tablename__ = "tags"
    __table_args__ = {"schema": "orders"}
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    outbound_id: Mapped[int] = mapped_column(
        ForeignKey("orders.outbound_items.id", ondelete="CASCADE"), index=True
    )
    content: Mapped[str] = mapped_column(String, index=True)

    outbound: Mapped["OutboundItem"] = relationship("OutboundItem", back_populates="tags_rel")


class PickItemEntry(Base):
    """A picked quantity of one SKU: of an order (``order_sn``, one line per order and SKU) or of
    a task line (``task_line_id``, V2_TASKS_DELTA T2; never in an order payload), never both or
    neither (T21.3: v1's pool of unassigned picks is gone). Only a task pick can lose its owner
    (a deleted worker, P-32): the task owns its picks (T12)."""

    __tablename__ = "pick_item_entries"
    __table_args__ = (
        CheckConstraint(
            "owner_user IS NOT NULL OR task_line_id IS NOT NULL",
            name="ck_pick_item_entries_owner",
        ),
        CheckConstraint(
            "(order_sn IS NULL) <> (task_line_id IS NULL)",
            name="ck_pick_item_entries_target",
        ),
        Index(
            "uq_pick_item_entries_order_sku",
            "order_sn",
            "sku",
            unique=True,
            postgresql_where=text("order_sn IS NOT NULL"),
            sqlite_where=text("order_sn IS NOT NULL"),
        ),
        {"schema": "orders"},
    )
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    sku: Mapped[str] = mapped_column(String, index=True)
    qty: Mapped[int] = mapped_column(Integer)
    order_sn: Mapped[Optional[str]] = mapped_column(
        ForeignKey("marketplace.orders.order_sn"), nullable=True
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    # NULL only on a task pick whose worker was deleted (ck_pick_item_entries_owner).
    owner_user: Mapped[Optional[str]] = mapped_column(
        ForeignKey("auth.users.username"), nullable=True
    )
    task_line_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("orders.task_lines.id"), nullable=True, index=True
    )

    owner: Mapped[Optional["User"]] = relationship("User", back_populates="pies")
    order: Mapped[Optional["MarketplaceOrder"]] = relationship(
        "MarketplaceOrder", back_populates="pies"
    )
    allocations: Mapped[List["PickStockAllocation"]] = relationship(
        "PickStockAllocation",
        back_populates="entry",
        cascade="all, delete-orphan",
        order_by="PickStockAllocation.id",
    )


class PickStockAllocation(Base):
    """Where a pick entry's deducted stock came from (delta D4.3 rule 1): the restore source.

    ``sum(qty)`` can be lower than the entry's ``qty`` when the pick found too little stock
    (shortfall); only allocated quantity is ever restored."""

    __tablename__ = "pick_stock_allocations"
    __table_args__ = {"schema": "orders"}
    id: Mapped[int] = mapped_column(primary_key=True)
    pick_entry_id: Mapped[int] = mapped_column(
        ForeignKey("orders.pick_item_entries.id", ondelete="CASCADE"), index=True
    )
    sku: Mapped[str] = mapped_column(String)
    location: Mapped[Optional[str]] = mapped_column(String)
    qty: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    entry: Mapped["PickItemEntry"] = relationship("PickItemEntry", back_populates="allocations")


class Task(Base):
    """Work an admin hands to a worker (V2_TASKS_SPEC, IMPLEMENTATION_PLAN T9.1). It completes
    implicitly: a count on its count, a pick task when every leaf is picked exactly.

    ``assigned_to`` is set to NULL when the worker is deleted (P-32), so an open task shows as
    unassigned; ``assigned_name`` keeps the name as text for history. ``in progress`` is
    derived from the picks, never stored (P-31)."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("type IN ('count', 'pick')", name="ck_tasks_type"),
        CheckConstraint(
            "status IN ('open', 'blocked', 'done', 'cancelled')", name="ck_tasks_status"
        ),
        {"schema": "orders"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="open", index=True)
    assigned_to: Mapped[Optional[str]] = mapped_column(
        ForeignKey("auth.users.username", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_name: Mapped[Optional[str]] = mapped_column(String)
    created_by: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    note: Mapped[Optional[str]] = mapped_column(String)
    reference: Mapped[Optional[str]] = mapped_column(String)
    blocked_reason: Mapped[Optional[str]] = mapped_column(String)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[Optional[str]] = mapped_column(String)

    lines: Mapped[List["TaskLine"]] = relationship(
        "TaskLine",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskLine.id",
        lazy="selectin",
    )


class TaskLine(Base):
    """One line of a task. ``count``: the SKU to count, and its bin in ``multi`` mode (P-29).
    ``entered``: a pick line as the admin typed it (a bundle stays a bundle), for display.
    ``leaf``: a SKU to pick after BOM expansion, one per SKU and task, snapshotted at creation
    (P-28); task picks link to these."""

    __tablename__ = "task_lines"
    __table_args__ = (
        CheckConstraint("kind IN ('count', 'entered', 'leaf')", name="ck_task_lines_kind"),
        {"schema": "orders"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("orders.tasks.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String)
    sku: Mapped[str] = mapped_column(String)
    qty: Mapped[Optional[int]] = mapped_column(Integer)  # NULL on a count line
    location: Mapped[Optional[str]] = mapped_column(String)
    counted_qty: Mapped[Optional[int]] = mapped_column(Integer)

    task: Mapped["Task"] = relationship("Task", back_populates="lines")


# warehouse
class WarehouseItem(Base):
    __tablename__ = "items"
    __table_args__ = {"schema": "warehouse"}
    sku: Mapped[str] = mapped_column(String, primary_key=True, index=True)
    item_name: Mapped[Optional[str]] = mapped_column(String, index=True)
    uom: Mapped[Optional[str]] = mapped_column(String)
    manufacturer: Mapped[Optional[str]] = mapped_column(String)
    item_name_manufacturer: Mapped[Optional[str]] = mapped_column(String)
    dimension_notes: Mapped[Optional[str]] = mapped_column(String)
    sell_price: Mapped[Optional[float]] = mapped_column(Float)
    manufacturer_price: Mapped[Optional[float]] = mapped_column(Float)
    price_before_discount_tax: Mapped[Optional[float]] = mapped_column(Float)
    jar_length: Mapped[Optional[float]] = mapped_column(Float)  # dim 1
    jar_width: Mapped[Optional[float]] = mapped_column(Float)  # dim 1
    jar_height: Mapped[Optional[float]] = mapped_column(Float)  # dim 1
    box_length: Mapped[Optional[float]] = mapped_column(Float)
    box_width: Mapped[Optional[float]] = mapped_column(Float)
    box_height: Mapped[Optional[float]] = mapped_column(Float)
    qty_per_box: Mapped[Optional[str]] = mapped_column(String)
    qty_per_pack: Mapped[Optional[float]] = mapped_column(Float)
    boxes_per_bundle: Mapped[Optional[float]] = mapped_column(Float)
    whole_uom: Mapped[Optional[str]] = mapped_column(String)
    whole_deno: Mapped[Optional[float]] = mapped_column(Float)
    jar_group: Mapped[Optional[str]] = mapped_column(String)
    moq: Mapped[Optional[float]] = mapped_column(Float)
    price_list_name: Mapped[Optional[str]] = mapped_column(String)
    item_group: Mapped[Optional[str]] = mapped_column(String)
    sell_price_bh: Mapped[Optional[float]] = mapped_column(Float)
    weight_per_pcs: Mapped[Optional[float]] = mapped_column(Float)
    hide_in_price_list: Mapped[Optional[bool]] = mapped_column(Boolean)
    sku_factory: Mapped[Optional[str]] = mapped_column(String)
    is_parent: Mapped[Optional[bool]] = mapped_column(Boolean)
    is_child: Mapped[Optional[bool]] = mapped_column(Boolean)
    sell_price_tokped: Mapped[Optional[float]] = mapped_column(Float)
    jar_type: Mapped[Optional[str]] = mapped_column(String)
    jar_capacity_gr: Mapped[Optional[float]] = mapped_column(Float)
    top_length: Mapped[Optional[float]] = mapped_column(Float)  # dim 2
    top_width: Mapped[Optional[float]] = mapped_column(Float)  # dim 2
    bottom_length: Mapped[Optional[float]] = mapped_column(Float)  # dim 2
    bottom_width: Mapped[Optional[float]] = mapped_column(Float)  # dim 2
    height: Mapped[Optional[float]] = mapped_column(Float)  # dim 2
    sales_commission_percent: Mapped[Optional[float]] = mapped_column(Float)
    salesman_base_kelp_order: Mapped[Optional[float]] = mapped_column(Float)
    salesman_base_uom_order: Mapped[Optional[str]] = mapped_column(String)
    salesman_base_price_list_intv: Mapped[Optional[float]] = mapped_column(Float)
    salesman_whole_uom_order: Mapped[Optional[str]] = mapped_column(String)
    salesman_group_barang: Mapped[Optional[str]] = mapped_column(String)
    exclude_stock_control: Mapped[Optional[bool]] = mapped_column(Boolean)
    note: Mapped[Optional[str]] = mapped_column(String)
    update_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    volume_m3: Mapped[Optional[float]] = mapped_column(Float)
    picture: Mapped[Optional[str]] = mapped_column(String)
    lid_type: Mapped[Optional[str]] = mapped_column(String)
    category: Mapped[Optional[str]] = mapped_column(String)
    desc_label: Mapped[Optional[str]] = mapped_column(String)
    # The default note on the item's labels, console only (LABEL_PRINTING_DELTA D41).
    label_note: Mapped[Optional[str]] = mapped_column(String)
    # The label fields edited in the console; the import keeps them (T22.4, P-312). An array on
    # PostgreSQL (the migration), JSON where unit tests build the schema on SQLite.
    console_fields: Mapped[list[str]] = mapped_column(
        JSON().with_variant(ARRAY(String), "postgresql"),
        default=list,
        server_default=text("'{}'"),
        nullable=False,
    )
    supplier_barcode: Mapped[Optional[str]] = mapped_column(String)
    item_value_intv: Mapped[Optional[float]] = mapped_column(Float)
    item_value_target: Mapped[Optional[float]] = mapped_column(Float)
    photo: Mapped[Optional[str]] = mapped_column(String)
    weight_kg: Mapped[Optional[float]] = mapped_column(Float)

    stocks: Mapped[List["Stock"]] = relationship("Stock", back_populates="item", lazy="selectin")

    @property
    def location(self) -> Optional[str]:
        if self.stocks:
            unique_locs = sorted(list({s.location for s in self.stocks if s.location}))
            if unique_locs:
                return ", ".join(unique_locs)
        return None


class Stock(Base):
    # one (WarehouseItem) to many (Stock); at most one row per (sku, location), NULL included
    __tablename__ = "stocks"
    __table_args__ = (
        Index(
            "uq_stocks_sku_location",
            "sku",
            text("coalesce(location, '')"),
            unique=True,
        ),
        {"schema": "warehouse"},
    )
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    sku: Mapped[str] = mapped_column(ForeignKey("warehouse.items.sku"))
    stock: Mapped[int] = mapped_column(Integer)
    location: Mapped[Optional[str]] = mapped_column(String)

    item: Mapped["WarehouseItem"] = relationship("WarehouseItem", back_populates="stocks")


class StocksLog(Base):
    """Stock audit trail. ``message`` is the legacy free-text form; rows written since T4.3
    also carry the structured fields (``reason`` values: see queries/stocks.py REASONS)."""

    __tablename__ = "stocks_log"
    __table_args__ = {"schema": "warehouse"}
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    message: Mapped[str] = mapped_column(String)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    sku: Mapped[Optional[str]] = mapped_column(String, index=True)
    location: Mapped[Optional[str]] = mapped_column(String)
    delta: Mapped[Optional[int]] = mapped_column(Integer)
    before: Mapped[Optional[int]] = mapped_column(Integer)
    after: Mapped[Optional[int]] = mapped_column(Integer)
    reason: Mapped[Optional[str]] = mapped_column(String)
    actor: Mapped[Optional[str]] = mapped_column(String)
    ref_type: Mapped[Optional[str]] = mapped_column(String)
    ref_id: Mapped[Optional[str]] = mapped_column(String)


class BOMHeader(Base):
    __tablename__ = "bom_headers"
    __table_args__ = {"schema": "warehouse"}
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String, ForeignKey("warehouse.items.sku"), unique=True)
    quantity_standard: Mapped[Optional[int]] = mapped_column(Integer)
    factor_f5: Mapped[Optional[float]] = mapped_column(Float)


class BOMDetail(Base):
    __tablename__ = "bom_details"
    __table_args__ = {"schema": "warehouse"}
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bom_header_id: Mapped[int] = mapped_column(Integer, ForeignKey("warehouse.bom_headers.id"))
    component_sku: Mapped[str] = mapped_column(String, ForeignKey("warehouse.items.sku"))
    quantity_standard: Mapped[int] = mapped_column(Integer)
    is_not_primary_child: Mapped[Optional[bool]] = mapped_column(Boolean)


class ListingBOM(Base):
    """What one listing (a variant, or a listing without variants) sold on a marketplace is
    made of. ``listing_id`` is the marketplace's own id, as text (P-285)."""

    __tablename__ = "listing_boms"
    __table_args__ = {"schema": "warehouse"}
    source: Mapped[str] = mapped_column(String, primary_key=True, default=SOURCE_SHOPEE)
    listing_id: Mapped[str] = mapped_column(String, primary_key=True)
    item_name: Mapped[Optional[str]] = mapped_column(String)
    model_name: Mapped[Optional[str]] = mapped_column(String)
    quantity_standard: Mapped[Optional[int]] = mapped_column(Integer)
    created_date: Mapped[Optional[datetime]] = mapped_column(DateTime)


class ListingBOMPart(Base):
    __tablename__ = "listing_bom_parts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source", "listing_id"],
            ["warehouse.listing_boms.source", "warehouse.listing_boms.listing_id"],
            name="fk_listing_bom_parts_listing",
        ),
        {"schema": "warehouse"},
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String, default=SOURCE_SHOPEE)
    listing_id: Mapped[str] = mapped_column(String)
    component_sku: Mapped[str] = mapped_column(String, ForeignKey("warehouse.items.sku"))
    quantity_standard: Mapped[Optional[int]] = mapped_column(Integer)
    is_not_primary_child: Mapped[Optional[bool]] = mapped_column(Boolean)
    created_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
