from __future__ import annotations
import re
from enum import Enum as PyEnum
from datetime import date, datetime, UTC
from typing import List, Optional, Union, Annotated, Any, Literal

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship, Mapped, mapped_column, DeclarativeBase
from sqlalchemy.ext.associationproxy import association_proxy, AssociationProxy
from pydantic import (
    AfterValidator,
    PlainSerializer,
    WithJsonSchema,
    BaseModel,
    ConfigDict,
    Discriminator,
    Tag,
    field_validator,
    model_validator,
    Field,
)

from .timezone import as_utc


def _iso_utc_z(value: datetime) -> str:
    return as_utc(value).isoformat().replace("+00:00", "Z")


# F-M6 / T4.6: every API and WS datetime is UTC with a ``Z`` suffix, e.g.
# ``2026-11-20T21:05:00.123456Z``, which Dart's DateTime.parse reads as UTC.
UTCDateTime = Annotated[
    datetime,
    AfterValidator(as_utc),
    PlainSerializer(_iso_utc_z, return_type=str, when_used="json"),
    # keep the documented contract shape (string, date-time) for the serialized form
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]


class Base(DeclarativeBase):
    pass


# Enums ----
class WSMessageType(str, PyEnum):
    OUTBOUNDS = "outbound_update"
    USERS = "users_update"
    ORDERS = "orders_update"  # also sent under its old name: conn_mgr.OLD_FRAME_NAMES
    PICK_ITEM_ENTRIES = "pick_item_entries_update"
    STOCKS = "stocks_update"
    LOGIN_REQUESTS = "login_requests_update"
    DEVICES = "devices_update"  # admins only (T8.4a)
    TASKS = "tasks_update"  # v2 operator sockets and admins only, never v1 operators (T9.2)
    SHOPEE_IP = "shopee_ip_update"  # admins only, on a change (T11.1)
    DEVICE_COMMAND = "device_command"  # the device's own v2 sockets only (T8.4b)
    ERROR = "error"


class ShopeeOrderStatus(str, PyEnum):
    UNPAID = "UNPAID"
    READY_TO_SHIP = "READY_TO_SHIP"
    PROCESSED = "PROCESSED"
    SHIPPED = "SHIPPED"
    TO_CONFIRM_RECEIVE = "TO_CONFIRM_RECEIVE"
    COMPLETED = "COMPLETED"
    RETRY_SHIP = "RETRY_SHIP"
    IN_CANCEL = "IN_CANCEL"
    CANCELLED = "CANCELLED"
    TO_RETURN = "TO_RETURN"


class ShopeeLogisticsStatus(str, PyEnum):
    """Package `logistics_status` values of Shopee's `get_order_detail`.

    Not used to validate: the column and `ODPackageList` stay plain strings, so a value
    Shopee adds later is stored as it came. Spelling follows Shopee (`REQUEST_CANCELED`, one L).
    """

    NOT_START = "LOGISTICS_NOT_START"
    PENDING_ARRANGE = "LOGISTICS_PENDING_ARRANGE"
    READY = "LOGISTICS_READY"
    REQUEST_CREATED = "LOGISTICS_REQUEST_CREATED"
    PICKUP_DONE = "LOGISTICS_PICKUP_DONE"
    DELIVERY_DONE = "LOGISTICS_DELIVERY_DONE"
    INVALID = "LOGISTICS_INVALID"
    REQUEST_CANCELED = "LOGISTICS_REQUEST_CANCELED"
    PICKUP_FAILED = "LOGISTICS_PICKUP_FAILED"
    PICKUP_RETRY = "LOGISTICS_PICKUP_RETRY"
    DELIVERY_FAILED = "LOGISTICS_DELIVERY_FAILED"
    LOST = "LOGISTICS_LOST"
    COD_REJECTED = "LOGISTICS_COD_REJECTED"


# A package in one of these states was replaced (a re-arranged shipment gets a new
# `package_number`) or never will ship: it is not a parcel on the shelf (T16.1, P-259).
DEAD_LOGISTICS_STATUSES = frozenset(
    {
        ShopeeLogisticsStatus.INVALID.value,
        ShopeeLogisticsStatus.REQUEST_CANCELED.value,
        "CANCELLED",  # a TikTok Shop package (findings F26)
    }
)


# SQLAlchemy Models ----
# auth
# The worker's language (V2_LOCALIZATION_DELTA rounds 4-5). NULL in the column means the default.
LANGUAGES = ("id", "en")
DEFAULT_LANGUAGE = "id"
Language = Literal["id", "en"]


def resolved_language(value: Optional[str]) -> str:
    """The language an account uses: its own, or the default when unset or unknown."""
    return value if value in LANGUAGES else DEFAULT_LANGUAGE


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


DEVICE_STATUSES = ("pending", "active", "revoked")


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


class DeviceRegisterRequest(BaseModel):
    public_key: str = Field(
        max_length=1024, description="Base64 DER SubjectPublicKeyInfo of an EC P-256 key."
    )
    model: str = Field(max_length=128)
    android_version: str = Field(max_length=32)
    app_version_code: int = Field(ge=0)
    signature: str = Field(
        max_length=512,
        description=(
            "Base64 DER ECDSA signature (SHA-256) over the UTF-8 `sid` claim of the caller's "
            "access token, made with the Keystore private key."
        ),
    )
    needs_token: bool = Field(
        False,
        description=(
            "The app holds no update token (T8.2). An `active` device then gets a new "
            "`device_token` in the answer; it replaces any earlier one."
        ),
    )


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    label: Optional[str] = None
    model: Optional[str] = None
    android_version: Optional[str] = None
    app_version_code: Optional[int] = None
    current_username: Optional[str] = None
    enrolled_at: UTCDateTime
    last_seen_at: Optional[UTCDateTime] = None


DEVICE_TOKEN_DESCRIPTION = (
    "Update token for `X-Device-Token` on `/v2/client/*` (T8.2). Only when the request said "
    "`needs_token` and the device is `active`; shown once, the server keeps only its hash."
)


CONFIG_VERSION_DESCRIPTION = (
    "Version of this device's config (T8.5, P-75). When it differs from the one the app "
    "applied, fetch `GET /v2/device/config`."
)


class DeviceRegisterResponse(DeviceResponse):
    device_token: Optional[str] = Field(None, description=DEVICE_TOKEN_DESCRIPTION)
    config_version: Optional[str] = Field(None, description=CONFIG_VERSION_DESCRIPTION)


ADDRESS_PATTERN = r"^https?://[^\s/?#]+(:[0-9]+)?/?$"


class DeviceServerAddresses(BaseModel):
    """The addresses of a pushed server profile (V2_SERVER_ADDRESS §4.2)."""

    primary: str = Field(
        max_length=200, pattern=ADDRESS_PATTERN, examples=["https://api.example.com"]
    )
    fallback: Optional[str] = Field(
        None, max_length=200, pattern=ADDRESS_PATTERN, examples=["http://192.168.1.50:8000"]
    )


class DeviceConfigSettings(BaseModel):
    """What the console can set per device (T8.5, P-73). A key left out (or null) is not
    pushed: the app keeps its own value."""

    model_config = ConfigDict(extra="forbid")

    server_profile: Optional[DeviceServerAddresses] = None
    scan_input: Optional[Literal["wedge"]] = Field(
        None,
        description="How the device scans. Only `wedge` (a keyboard-wedge scanner) until the "
        "camera reader exists (V2_DEVICE_CONTROL_DELTA DC8, DC12).",
    )
    scan_suffix: Optional[Literal["enter", "tab"]] = Field(
        None, description="The key the wedge scanner sends after each barcode."
    )
    warehouse_map: Optional[bool] = Field(
        None,
        description="Whether this device shows the warehouse map in the Finder tray (T13.8, "
        "P-91). The map also needs the server's `WAREHOUSE_MAP`.",
    )


class DeviceServerProfile(DeviceServerAddresses):
    access_client_id: Optional[str] = Field(
        None, description="Cloudflare Access service token id, from the server's settings."
    )
    access_client_secret: Optional[str] = Field(
        None, description="Cloudflare Access service token secret, from the server's settings."
    )


class DeviceConfigResponse(BaseModel):
    """The device's pushed settings (T8.5). Keys that are null are not pushed."""

    version: str = Field(description=CONFIG_VERSION_DESCRIPTION)
    label: Optional[str] = Field(None, description="The device's name in the console.")
    server_profile: Optional[DeviceServerProfile] = None
    scan_input: Optional[Literal["wedge"]] = None
    scan_suffix: Optional[Literal["enter", "tab"]] = None
    warehouse_map: Optional[bool] = None


DEVICE_ASSIGN_MODES = ("direct", "preselect")


class AdminDeviceAssignment(BaseModel):
    """A worker switch waiting for the device (T8.4a)."""

    username: str
    mode: Literal["direct", "preselect"]
    admin: str
    created_at: UTCDateTime
    expires_at: UTCDateTime


class AdminDeviceLastAssignment(BaseModel):
    """What happened to the device's last assignment, kept for an hour."""

    username: str
    mode: Literal["direct", "preselect"]
    admin: str
    outcome: Literal["collected", "expired", "replaced", "cancelled", "invalid"] = Field(
        description="`invalid`: the worker was deleted, had their password reset or became "
        "an admin before the device collected it, or the device was revoked."
    )
    at: UTCDateTime


class AdminDeviceResponse(DeviceResponse):
    """Admin listing: the device plus whether one of its sessions has a live socket now
    (V2_DELTA D8 / Q35). ``last_seen_at`` only moves on HTTP requests, so an idle but connected
    device would otherwise look stale."""

    online: bool = False
    config: Optional[DeviceConfigSettings] = Field(
        None, description="Settings pushed to this device (T8.5); null: nothing pushed."
    )
    has_update_token: bool = Field(
        False,
        description="The device holds an update token (T8.2, P-72). Public update access can "
        "be closed once every device in use has one.",
    )
    reachable: bool = Field(
        False,
        description=(
            "The device polled its state within the last 30 s (it is on its login screen). "
            "With `online` false: logged out but reachable (P-27)."
        ),
    )
    assignment: Optional[AdminDeviceAssignment] = Field(
        None, description="A worker switch waiting for the device to collect it."
    )
    last_assignment: Optional[AdminDeviceLastAssignment] = None
    commands: List[AdminDeviceCommand] = Field(
        default_factory=list, description="Commands waiting for the device (T8.4b)."
    )
    last_command: Optional[AdminDeviceLastCommand] = None


DeviceCommandKind = Literal["update_now", "refresh_config"]


class DeviceCommand(BaseModel):
    """A command for the device (T8.4b, P-77). Delivered until acknowledged; ignore an `id`
    already handled."""

    id: str
    kind: DeviceCommandKind = Field(
        description="`update_now`: check for an update now and offer to install it. "
        "`refresh_config`: fetch `GET /v2/device/config` again."
    )


class AdminDeviceCommand(DeviceCommand):
    admin: str
    created_at: UTCDateTime
    expires_at: UTCDateTime


class AdminDeviceLastCommand(BaseModel):
    """How the device's last command ended, kept for an hour."""

    id: str
    kind: DeviceCommandKind
    admin: str
    outcome: Literal["done", "failed", "cancelled"]
    detail: Optional[str] = Field(None, description="What the device reported, e.g. `up_to_date`.")
    at: UTCDateTime


class AdminDeviceCommandCreate(BaseModel):
    kind: DeviceCommandKind


class AdminDeviceUpdate(BaseModel):
    label: Optional[str] = Field(
        None,
        max_length=40,
        description="The name the console shows, e.g. `MT67-2`. Empty or null clears it.",
    )

    @field_validator("label")
    @classmethod
    def strip_label(cls, v: Optional[str]) -> Optional[str]:
        v = v.strip() if v is not None else None
        return v or None


class AdminDeviceAssign(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$")
    mode: Literal["direct", "preselect"] = Field(
        "direct",
        description=(
            "`direct`: the device is logged in as the worker without a password (needs an "
            "`active` device). `preselect`: the login screen selects the worker and asks for "
            "the password."
        ),
    )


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


# The marketplace connection an order or a listing comes from (P-286). A sync only ever touches
# its own source's orders.
SOURCE_SHOPEE = "shopee"
# One TikTok Shop connection brings Tokopedia and TikTok Shop orders (IMPLEMENTATION_PLAN step 18).
SOURCE_TIKTOK = "tiktok"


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
    # Order times (T19.3, P-290; src/services/order_times.py): the marketplace's, our first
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


TASK_TYPES = ("count", "pick")
TASK_STATUSES = ("open", "blocked", "done", "cancelled")
TASK_LINE_KINDS = ("count", "entered", "leaf")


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


# Pydantic Models ----
# Request size limits (IMPLEMENTATION_PLAN T2.14). They bound abusive input; real scanner
# payloads (including multi-line QR content) stay far below them.
SCAN_MAX_LENGTH = 1024
ORDER_SN_MAX_LENGTH = 64
LOCATION_MAX_LENGTH = 128
TAG_MAX_LENGTH = 64
TAGS_MAX_ITEMS = 16
CLOSE_MAX_ITEMS = 10_000


class OutboundCreate(BaseModel):
    content: str = Field(
        min_length=1,
        max_length=SCAN_MAX_LENGTH,
        description="Order number or shipping label value.",
        examples=["240719ABC123"],
    )
    tags: Optional[List[Annotated[str, Field(max_length=TAG_MAX_LENGTH)]]] = Field(
        default=None,
        max_length=TAGS_MAX_ITEMS,
        description="Optional scanner-supplied classification tags.",
    )


class OutboundResponse(BaseModel):
    id: int
    content: str
    tags: List[str] = Field(default_factory=list)
    created_at: UTCDateTime
    owner_user: str
    closed: bool = False
    closed_at: Optional[UTCDateTime] = None

    model_config = ConfigDict(from_attributes=True)


class WarehouseItemResponse(BaseModel):
    sku: str
    item_name: Optional[str] = None
    location: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str = Field(description="Short-lived RS256 bearer token.")
    refresh_token: str = Field(description="Single-use-on-refresh token valid for 24 hours.")
    token_type: Literal["bearer"] = "bearer"


class UserAuth(BaseModel):
    username: str = Field(min_length=1, max_length=64, examples=["operator_1"])
    password: str = Field(min_length=1, max_length=256, examples=["correct-horse-battery-staple"])

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_]+$", v):
            raise ValueError("Username can only contain alphanumeric characters, and underscores.")
        return v


NONCE_PATTERN = r"^[A-Za-z0-9_-]{16,64}$"


# Device state polls (T8.4a, P-25): the device's Unix time, a dash, then random characters.
DEVICE_NONCE_PATTERN = r"^[0-9]{10}-[A-Za-z0-9_]{8,48}$"


class DeviceStateRequest(BaseModel):
    """A signature by the registered device key over ``oc-device:state:<device_id>:<nonce>``."""

    device_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    nonce: str = Field(
        pattern=DEVICE_NONCE_PATTERN,
        description=(
            "`<unix seconds>-<8–48 random [A-Za-z0-9_]>`, fresh per call. Refused when the time "
            "is more than 5 minutes off the server's, or the nonce was used before."
        ),
    )
    signature: str = Field(
        max_length=512,
        description=(
            "Base64 DER ECDSA signature (SHA-256) over the UTF-8 string "
            "`oc-device:state:<device_id>:<nonce>`."
        ),
    )
    needs_token: bool = Field(
        False,
        description="The app holds no update token (T8.2); see `device_token` in the answer.",
    )


class DeviceStateAssignment(BaseModel):
    username: str
    mode: Literal["direct", "preselect"] = Field(
        description="`direct`: `tokens` hold the new session. `preselect`: select the worker "
        "and ask for the password."
    )
    tokens: Optional[Token] = Field(None, description="Only with `direct`, handed over once.")


class DeviceLogoutReason(BaseModel):
    kind: Literal["logout", "switch"] = Field(
        description="`logout`: the admin logged this device out. `switch`: the admin switched "
        "it to `username`."
    )
    username: Optional[str] = None


class DeviceStateResponse(BaseModel):
    assignment: Optional[DeviceStateAssignment] = Field(
        None, description="A worker switch by the admin, handed over once."
    )
    logout_reason: Optional[DeviceLogoutReason] = Field(
        None,
        description="Why the device was last logged out by the admin, given once (W8).",
    )
    device_token: Optional[str] = Field(None, description=DEVICE_TOKEN_DESCRIPTION)
    config_version: Optional[str] = Field(None, description=CONFIG_VERSION_DESCRIPTION)
    commands: List[DeviceCommand] = Field(
        default_factory=list,
        description="Commands waiting for this device (T8.4b), until acknowledged.",
    )


class AdminEnrollmentCode(BaseModel):
    """A one-time code to enroll a device (T8.3, P-78)."""

    code: str = Field(description="8 characters, shown for typing.")
    qr_text: str = Field(description="`oc-enroll:1:<address>:<code>`, drawn as the QR.")
    address: str
    expires_at: UTCDateTime


class DeviceEnrollRequest(BaseModel):
    """Enrollment by the code from the console (T8.3): proves the key by a signature over
    ``oc-device:enroll:<code>``."""

    code: str = Field(
        min_length=4,
        max_length=32,
        description="As shown or scanned; case and dashes don't matter.",
    )
    public_key: str = Field(
        max_length=1024, description="Base64 DER SubjectPublicKeyInfo of an EC P-256 key."
    )
    model: str = Field(max_length=128)
    android_version: str = Field(max_length=32)
    app_version_code: int = Field(ge=0)
    signature: str = Field(
        max_length=512,
        description="Base64 DER ECDSA signature (SHA-256) over the UTF-8 string "
        "`oc-device:enroll:<code>` (the code as sent).",
    )


class DeviceEnrollResponse(BaseModel):
    device: DeviceResponse
    device_token: str = Field(description=DEVICE_TOKEN_DESCRIPTION)
    config: DeviceConfigResponse


class DeviceAckRequest(BaseModel):
    """A signature by the device key over
    ``oc-device:ack:<device_id>:<command_id>:<nonce>``."""

    device_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    command_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    result: Literal["done", "failed"]
    detail: Optional[str] = Field(
        None,
        max_length=200,
        description="Short and without secrets, e.g. `up_to_date`, `installing 9`, "
        "`profile_unreachable`.",
    )
    nonce: str = Field(pattern=DEVICE_NONCE_PATTERN, description="As for `/v2/device/state`.")
    signature: str = Field(
        max_length=512,
        description="Base64 DER ECDSA signature (SHA-256) over the UTF-8 string "
        "`oc-device:ack:<device_id>:<command_id>:<nonce>`.",
    )


class DeviceAckResponse(BaseModel):
    acknowledged: bool = Field(
        description="False when the command was gone already (acked, replaced, cancelled or "
        "expired); nothing to do either way."
    )


class LoginRequestProof(BaseModel):
    """A signature by the device key over ``oc-login-request:<action>:<subject>:<nonce>``:
    action ``create`` (subject: the username), ``poll`` or ``cancel`` (subject: the id)."""

    nonce: str = Field(pattern=NONCE_PATTERN, description="Fresh per call; never reused.")
    signature: str = Field(
        max_length=512,
        description=(
            "Base64 DER ECDSA signature (SHA-256) over the UTF-8 string "
            "`oc-login-request:<create|poll|cancel>:<username or request id>:<nonce>`."
        ),
    )


class LoginRequestCreate(LoginRequestProof):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$")
    public_key: str = Field(
        max_length=1024, description="Base64 DER SubjectPublicKeyInfo of the registered key."
    )


class LoginRequestCreated(BaseModel):
    id: str
    match_code: str = Field(description="Two digits, also shown to the admin.")
    expires_in: int = Field(description="Seconds an admin has to decide.")


class LoginRequestPoll(BaseModel):
    status: str = Field(
        description="`pending`, `approved`, `denied` or `expired` (also: cancelled, collected)."
    )
    tokens: Optional[Token] = Field(None, description="Only with `approved`, once.")


class AdminLoginRequest(BaseModel):
    id: str
    username: str
    match_code: str
    device_id: str
    device_name: str
    ip_address: Optional[str] = None
    created_at: UTCDateTime
    expires_at: UTCDateTime


class AdminUserCreate(UserAuth):
    """Admin-side operator creation (A-3). Reuses the ``UserAuth`` username rule."""

    password: str = Field(
        min_length=1,
        # HARDENING(password-min-length): to enforce, delete the line above and uncomment below.
        # min_length=8,
        max_length=256,
        examples=["correct-horse-battery-staple"],
    )


class AdminPasswordReset(BaseModel):
    password: str = Field(
        min_length=1,
        # HARDENING(password-min-length): to enforce, delete the line above and uncomment below.
        # min_length=8,
        max_length=256,
        examples=["correct-horse-battery-staple"],
    )


class UserResponse(BaseModel):
    username: str
    scope: str
    language: Language = Field(
        DEFAULT_LANGUAGE, description="The account's language; `id` when it never chose one."
    )

    @field_validator("language", mode="before")
    @classmethod
    def resolve_language(cls, v: Optional[str]) -> str:
        return resolved_language(v)

    model_config = ConfigDict(from_attributes=True)


class AccountResponse(UserResponse):
    """The logged-in console account (T11.2, P-49): what it may do, so the console never
    compares role names."""

    permissions: list[str] = Field(
        default_factory=list,
        description="The role's permissions (`console`, `shopee.ip`, …), sorted.",
        examples=[["console", "shopee.credentials", "shopee.ip"]],
    )


class AccountCreate(BaseModel):
    """A new admin account (T11.3). The password rule (at least 12) is checked by the service,
    so the console and the script answer the same coded error."""

    username: str = Field(min_length=1, max_length=64, examples=["admin_ana"])
    password: str = Field(min_length=1, max_length=256)


class AuditEntry(BaseModel):
    """One audit-log row (T11.3, P-51)."""

    id: int
    at: datetime
    actor: str = Field(description="Username, or `cli` for a server script.")
    action: str = Field(examples=["account.create.admin"])
    target: Optional[str] = None
    inputs: Optional[dict[str, Any]] = Field(
        default=None, description="What was asked, without secrets."
    )
    ok: bool
    result: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LanguageUpdate(BaseModel):
    language: Language = Field(description="`id` (Indonesian) or `en` (English).")


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(
        min_length=1, description="Refresh token returned by login or registration."
    )


class BOMStandardHeaderResponse(BaseModel):
    id: int
    sku: str
    item_name: Optional[str] = None
    note: Optional[str] = None


class BOMMarketplaceHeaderResponse(BaseModel):
    shopee_id: int
    item_name: Optional[str] = None
    quantity_standard: Optional[int] = None


class BOMHeadersResponse(BaseModel):
    standard: List[BOMStandardHeaderResponse]
    marketplace: List[BOMMarketplaceHeaderResponse]


class BOMNodeResponse(BaseModel):
    """A resolved BOM node. ``is_not_primary_child`` exists on standard nodes only."""

    sku: str
    name: str
    quantity: int
    type: Literal["standard", "marketplace"]
    is_not_primary_child: Optional[bool] = None
    children: List["BOMNodeResponse"] = Field(default_factory=list)


class ShopeeOrderItemBOMResponse(BaseModel):
    component_sku: str
    component_name: Optional[str] = None
    quantity: int
    location: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ShopeeOrderRecipientResponse(BaseModel):
    id: int
    name: Optional[str] = None
    city: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ShopeeOrderInfoResponse(BaseModel):
    id: int
    package_number: Optional[str] = None
    logistics_status: Optional[str] = None
    tracking_number: Optional[str] = None
    pickup_code: Optional[str] = None
    note: Optional[str] = None
    # Additive (P-262): false for a superseded, invalid or cancelled package. `info` itself is
    # never filtered, so a client that ignores the flag keeps seeing every package.
    live: bool = True

    model_config = ConfigDict(from_attributes=True)


class ShopeeOrderResponse(BaseModel):
    order_sn: str
    platform: str = Field(
        "shopee",
        description="Where the buyer ordered: `shopee`, `tokopedia`, `tiktok_shop`. Show an "
        "unfamiliar value as it is.",
    )
    delivery_option: Optional[str] = Field(
        None, description="The delivery speed the buyer chose, when the marketplace names it."
    )
    split_up: Optional[bool] = None
    status: str
    ship_by: UTCDateTime
    owner_user: Optional[str] = None
    shipping_carrier: Optional[str] = None
    done: bool = False
    done_at: Optional[UTCDateTime] = None
    item_list: List[ShopeeOrderItemBOMResponse] = Field(default_factory=list)
    recipient_address: Optional[ShopeeOrderRecipientResponse] = None
    info: List[ShopeeOrderInfoResponse] = Field(default_factory=list)
    # Order times (T19.3, P-290, P-292). Additive: the operator app ignores them.
    marketplace_created_at: Optional[UTCDateTime] = Field(
        None, description="When the buyer placed the order, as the marketplace says."
    )
    paid_at: Optional[UTCDateTime] = Field(
        None, description="When the buyer paid; empty for cash on delivery."
    )
    first_seen_at: Optional[UTCDateTime] = Field(
        None, description="When our sync first stored the order; empty for older orders."
    )
    ready_at: Optional[UTCDateTime] = Field(
        None,
        description="When the order became processable (Shopee ready to ship, TikTok awaiting "
        "shipment): the console's *Our order created*. Set once.",
    )
    after_cutoff: bool = Field(
        False,
        description="`ready_at` (else `first_seen_at`) is at or after `ORDER_DAY_CUTOFF` "
        "(business time, default 17:00) on its day: the order is worked on the next day.",
    )

    model_config = ConfigDict(from_attributes=True)

    @field_validator("info", mode="before")
    @classmethod
    def convert_info_to_list(cls, v: Any) -> Any:
        if v is None:
            _t: list[Any] = []
            return _t
        if not isinstance(v, list):
            return [v]
        return v


class ShopeeConfigUnlockRequest(BaseModel):
    password: str = Field(
        min_length=1, max_length=256, description="Current administrator password."
    )


class ShopeeConnectionStatus(BaseModel):
    """Dev → Marketplaces (Shopee): what is connected and how long it lasts. Never a token."""

    configured: bool = Field(
        description="`SHOPEE_URL`, `PARTNER_ID`, `PARTNER_KEY`, `SHOP_ID` set."
    )
    connected: bool = Field(description="An access and a refresh token are stored.")
    reauth_required: bool = Field(
        description="The refresh token was refused: the sync stopped until the shop authorizes again."
    )
    shop_id: Optional[str] = None
    shop_name: Optional[str] = None
    shop_region: Optional[str] = None
    authorization_days_left: Optional[float] = Field(
        None, description="Days until the seller must authorize again (GetShopInfo `expire_time`)."
    )
    refresh_days_left: Optional[float] = Field(
        None,
        description="Days the refresh token still works (30 from when it was issued; each "
        "refresh issues a new one). Unknown for tokens saved by hand.",
    )
    access_days_left: Optional[float] = Field(
        None,
        description="Days (a fraction: 4 hours at most) the access token still works; the "
        "server renews it by itself. Unknown for tokens saved by hand.",
    )


class TikTokConnectionStatus(BaseModel):
    """Dev → Marketplaces (TikTok Shop / Tokopedia): what is connected. Never a token."""

    configured: bool = Field(description="`TIKTOK_APP_KEY` and the app secret are set.")
    service_id_set: bool = Field(description="`TIKTOK_SERVICE_ID` is set (needed for our link).")
    connected: bool
    shop_id: Optional[str] = None
    shop_name: Optional[str] = None
    shop_region: Optional[str] = None
    access_days_left: Optional[float] = Field(
        None, description="Days the access token still works; the server renews it by itself."
    )
    authorization_days_left: Optional[float] = Field(
        None, description="Days until the seller must authorize again (about 90 after it)."
    )


class TikTokAuthLink(BaseModel):
    url: str = Field(description="The seller authorization link, with a one-time `state`.")
    expires_in: int = Field(description="Seconds the `state` stays valid.")


class TikTokConnectRequest(BaseModel):
    address: Optional[str] = Field(
        None,
        max_length=4096,
        description="The whole address TikTok sent the browser to (its `code` and `state` are "
        "read from it). Or give `code` and `state`.",
    )
    code: Optional[str] = Field(None, max_length=1024)
    state: Optional[str] = Field(None, max_length=256)
    shop_id: Optional[str] = Field(
        None, max_length=64, description="When the seller authorized more than one shop."
    )
    dev_shop: bool = Field(
        False,
        description="The link came from a Development Shop's own console: it carries no `state` "
        "of ours, so none is checked (OPERATIONS).",
    )


class ShopeeCodeExchange(BaseModel):
    """The one-time code from Shopee's authorization redirect (T11.4)."""

    code: str = Field(min_length=1, max_length=256, description="Never logged or stored.")
    shop_id: Optional[int] = Field(
        default=None, ge=1, description="Defaults to the configured `SHOP_ID`."
    )


class LogPage(BaseModel):
    """A page of the backend log, newest first (T11.5, P-54). Each entry is the log line's JSON
    (``timestamp``, ``level``, ``logger``, ``message``, ``request_id`` and any extras), masked,
    plus ``cursor``; a line that isn't JSON comes as ``{message, level, raw: true}``."""

    entries: list[dict[str, Any]]
    next: Optional[str] = Field(
        default=None, description="Pass as `before` for older lines; null at the oldest."
    )


class ImportCount(BaseModel):
    read: int = Field(description="Rows in the sheet (blank rows not counted)")
    skipped: int = Field(description="Rows without a key or marked discontinued")
    inserted: int
    updated: int
    deleted: int


class ImportIssue(BaseModel):
    code: str = Field(
        description=(
            "Errors: `sheet_missing`, `both_sheets_needed`, `unknown_sku`, `unmatched_detail`, "
            "`negative_stock`, `still_referenced`, `id_stored_as_number`, "
            "`unknown_marketplace`, `sku_spaces`, `sku_case_clash`, `item_without_name`, "
            "`bad_quantity`, `item_twice` (the last seven list `row N: value` or the SKUs "
            "involved). Warnings: `duplicate_rows`, "
            "`skipped_no_key`, `skipped_discontinued`, `shopee_sku_cleared`."
        )
    )
    part: Optional[str] = Field(
        description="`items`, `stocks`, `bom_headers`, `bom_details`, `mp_headers`, "
        "`mp_details`, `bom`, `bom_marketplace`, or null"
    )
    count: int
    values: list[str] = Field(description="Up to 20 of the values concerned")


class ImportReport(BaseModel):
    """A dry run or an apply of a warehouse import (T11.6, P-53)."""

    import_id: Optional[str] = None
    target: str
    mode: str
    applied: bool
    confirm_required: bool = Field(
        default=False, description="Apply needs `confirm` = the target's name (DQ9)"
    )
    sheets: dict[str, str] = Field(description="Part → the sheet it was read from")
    tables: dict[str, ImportCount]
    errors: list[ImportIssue]
    warnings: list[ImportIssue]


class ImportApply(BaseModel):
    confirm: Optional[str] = Field(default=None, max_length=32)


class ShopeeAuthLink(BaseModel):
    url: str


class ShopeeConfigUpdateRequest(BaseModel):
    access_token: str = Field(
        min_length=1, description="Shopee access token; never returned in logs."
    )
    refresh_token: str = Field(
        min_length=1, description="Shopee refresh token; never returned in logs."
    )


class PickItemEntryCreate(BaseModel):
    sku: str = Field(
        min_length=1, max_length=SCAN_MAX_LENGTH, description="Warehouse SKU or recognized barcode."
    )
    qty: int = Field(gt=0, description="Quantity to add to the pick list.")
    order_sn: Optional[str] = Field(default=None, max_length=ORDER_SN_MAX_LENGTH)


class PickItemEntryResponse(BaseModel):
    id: int
    sku: str
    qty: int
    order_sn: Optional[str] = None
    timestamp: UTCDateTime
    owner_user: str
    item_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OrderPickRequest(BaseModel):
    """v2: add to, or take off, one order (the order is in the path)."""

    sku: str = Field(
        min_length=1, max_length=SCAN_MAX_LENGTH, description="Warehouse SKU or recognized barcode."
    )
    qty: int = Field(gt=0)


class OrderPickResponse(BaseModel):
    order_sn: str
    sku: str = Field(description="The resolved warehouse SKU.")
    qty: int = Field(ge=0, description="What the order now has of this SKU.")
    item_name: Optional[str] = None


class PickItemEntryAssign(BaseModel):
    order_sn: str = Field(
        min_length=1, max_length=ORDER_SN_MAX_LENGTH, description="Claimed Shopee order number."
    )
    qty: Optional[int] = Field(
        default=None, gt=0, description="Quantity to assign; defaults to the full entry."
    )

    model_config = ConfigDict(from_attributes=True)


class StockCreate(BaseModel):
    sku: str = Field(
        min_length=1, max_length=SCAN_MAX_LENGTH, description="Warehouse SKU or recognized barcode."
    )
    stock: int = Field(ge=0, description="Quantity to set/add, or transfer amount.")
    mode: Literal["add", "set"] = Field(
        default="set", description="Adjustment behavior when not transferring."
    )
    location: Optional[str] = Field(default=None, max_length=LOCATION_MAX_LENGTH)
    move_to: Optional[str] = Field(default=None, max_length=LOCATION_MAX_LENGTH)

    @model_validator(mode="after")
    def validate_transfer(self):
        if self.move_to is not None:
            if self.stock <= 0:
                raise ValueError("Transfer quantity must be positive")
            if self.location == self.move_to:
                raise ValueError("Source and destination locations must differ")
        return self


class StockResponse(BaseModel):
    id: int
    sku: str
    stock: int
    location: Optional[str] = None
    item_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PickItemEntryUnassign(BaseModel):
    order_sn: str = Field(min_length=1, max_length=ORDER_SN_MAX_LENGTH)
    sku: str = Field(min_length=1, max_length=SCAN_MAX_LENGTH)
    qty: int = Field(gt=0)


# Tasks (IMPLEMENTATION_PLAN T9.2) ----
TASK_NOTE_MAX_LENGTH = 500
TASK_REFERENCE_MAX_LENGTH = 200
TASK_REASON_MAX_LENGTH = 200
TASK_LINES_MAX_ITEMS = 200
SKU_MAX_LENGTH = 200

Username = Annotated[str, Field(min_length=1, max_length=64)]
TaskType = Literal["count", "pick"]
TaskStatus = Literal["open", "blocked", "done", "cancelled"]


class TaskCountCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=SKU_MAX_LENGTH, description="Internal SKU.")
    assigned_to: Username
    location: Optional[str] = Field(
        default=None,
        max_length=LOCATION_MAX_LENGTH,
        description="The bin to count: required in `multi` mode, refused in `single` mode.",
    )
    note: Optional[str] = Field(default=None, max_length=TASK_NOTE_MAX_LENGTH)


class TaskPickLine(BaseModel):
    sku: str = Field(
        min_length=1, max_length=SKU_MAX_LENGTH, description="Internal SKU; a bundle expands."
    )
    qty: int = Field(gt=0)


class TaskPickCreate(BaseModel):
    lines: List[TaskPickLine] = Field(min_length=1, max_length=TASK_LINES_MAX_ITEMS)
    assigned_to: Username
    reference: Optional[str] = Field(default=None, max_length=TASK_REFERENCE_MAX_LENGTH)
    note: Optional[str] = Field(default=None, max_length=TASK_NOTE_MAX_LENGTH)


class TaskCancelRequest(BaseModel):
    return_stock: bool = Field(
        default=True,
        description="Return picked stock (default), or keep it deducted when the goods left.",
    )


class TaskReassignRequest(BaseModel):
    assigned_to: Username


class TaskBlockRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=TASK_REASON_MAX_LENGTH)


class TaskCountRequest(BaseModel):
    sku: str = Field(
        min_length=1, max_length=SCAN_MAX_LENGTH, description="Scanned SKU or barcode."
    )
    qty: int = Field(ge=0, description="The quantity counted.")
    location: Optional[str] = Field(
        default=None,
        max_length=LOCATION_MAX_LENGTH,
        description="The scanned location: required in `multi` mode, a check in `single` mode.",
    )


class TaskLineResponse(BaseModel):
    id: int
    kind: Literal["count", "entered", "leaf"]
    sku: str
    item_name: Optional[str] = None
    qty: Optional[int] = Field(default=None, description="Required quantity; none on a count.")
    location: Optional[str] = Field(default=None, description="A count's bin (`multi` mode).")
    picked: Optional[int] = Field(default=None, description="Picked so far (leaf lines).")
    counted_qty: Optional[int] = Field(default=None, description="The count, once done.")


class TaskResponse(BaseModel):
    """A task. Never carries the recorded stock: counts are blind (T6)."""

    id: int
    type: TaskType
    status: TaskStatus
    in_progress: bool = Field(description="Something is picked (derived, never stored).")
    assigned_to: Optional[str] = Field(description="NULL once the worker was deleted.")
    assigned_name: Optional[str] = None
    created_by: str
    created_at: UTCDateTime
    note: Optional[str] = None
    reference: Optional[str] = None
    blocked_reason: Optional[str] = None
    closed_at: Optional[UTCDateTime] = None
    closed_by: Optional[str] = None
    current_location: Optional[str] = Field(
        default=None, description="Count tasks: where the item is now (its bins)."
    )
    lines: List[TaskLineResponse]


class TaskStockLogResponse(BaseModel):
    id: int
    timestamp: UTCDateTime
    sku: Optional[str] = None
    location: Optional[str] = None
    delta: Optional[int] = None
    before: Optional[int] = None
    after: Optional[int] = None
    reason: Optional[str] = None
    actor: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AdminTaskDetailResponse(TaskResponse):
    stock_log: List[TaskStockLogResponse]
    recorded_before: Optional[int] = Field(
        default=None, description="A done count: the recorded quantity it replaced."
    )
    difference: Optional[int] = Field(
        default=None, description="A done count: counted minus recorded (negative: missing)."
    )


class TaskPickResponse(BaseModel):
    task_id: int
    sku: str = Field(description="The resolved warehouse SKU.")
    qty: int = Field(ge=0, description="What the task now has of this SKU.")
    required: int
    item_name: Optional[str] = None
    status: TaskStatus = Field(description="`done` once every line is picked exactly.")


class OrderTaskResponse(BaseModel):
    """A claimed order that is not *Picked* yet, shown as a task (derived, V2_TASKS_DELTA R1.3)."""

    order_sn: str
    owner_user: str
    ship_by: UTCDateTime
    status: str
    state: Literal["not_started", "partial", "extra"]
    done_skus: int
    required_skus: int


class V2TaskListResponse(BaseModel):
    tasks: List[TaskResponse] = Field(description="Open and blocked tasks, oldest first.")
    order_tasks: List[OrderTaskResponse] = Field(description="Claimed orders not yet picked.")


class MessageResponse(BaseModel):
    message: str


class DeleteCountResponse(MessageResponse):
    deleted: int = Field(ge=0)


class WebSocketTicketResponse(BaseModel):
    token: str = Field(description="One-use WebSocket ticket.")
    expires_in: int = Field(description="Ticket lifetime in seconds.", examples=[30])


class TemporaryTokenResponse(BaseModel):
    token: str = Field(description="Short-lived token for a protected follow-up operation.")
    expires_in: int = Field(description="Token lifetime in seconds.", examples=[120])


class ShopeeIpStatus(BaseModel):
    """The server's IP as Shopee last saw it (T11.1, P-44). All null when Shopee never refused
    an IP. ``undeclared_since`` is set while Shopee refuses it (the console shows a warning)."""

    ip: Optional[str] = Field(
        default=None, description="The IP Shopee last named.", examples=["203.0.113.7"]
    )
    undeclared_since: Optional[str] = Field(
        default=None,
        description="UTC time of the first refusal in the current run; null once Shopee accepts the IP again.",
    )
    last_seen_at: Optional[str] = Field(
        default=None, description="UTC time Shopee last named this IP in a refusal."
    )


class ShopeeConfigResponse(BaseModel):
    access_token: str
    refresh_token: str
    current_ip: str


class AdminLookupResponse(BaseModel):
    """Where an exact label is (V2_ORDERS_DELTA Q49): its orders and its scans, open or closed."""

    label: str
    orders: List[ShopeeOrderResponse] = Field(
        description="Orders whose SN or a tracking number is the label (ongoing or done)."
    )
    scans: List[OutboundResponse] = Field(
        description="Scans of the label, open and closed, newest first."
    )
    day: Optional[date] = Field(None, description="The History day it left on, if it left.")


class AdminDayResponse(BaseModel):
    """One business day of History (V2_ORDERS_DELTA C2): scans count on the day they were made."""

    day: date
    outbound: int = Field(ge=0, description="Scans closed.")
    orders_done: int = Field(
        ge=0,
        description="History orders of that day: completed by a close, or left (shipped, to "
        "confirm, completed, to return) without one. The name is kept from when only completed "
        "orders counted.",
    )
    orders_unscanned: int = Field(
        0,
        ge=0,
        description="Of those, orders with no closed scan: on the day they were done, else on "
        "their ship-by day.",
    )
    tags: List[str] = Field(description="Distinct tags of the closed scans.")


class AdminDayDetailResponse(BaseModel):
    day: date
    orders: List[ShopeeOrderResponse]
    scans: List[OutboundResponse]


class OutboundCloseResponse(BaseModel):
    outbound: int = Field(ge=0, description="Scans closed.")
    unknown: int = Field(ge=0, description="Submitted values without an open scan.")
    orders_done: int = Field(ge=0, description="Orders marked complete.")


class ItemPartResponse(BaseModel):
    sku: str
    item_name: Optional[str] = Field(default=None, description="Null when not in the catalogue.")
    quantity: int = Field(description="How many go into one of the item.")


class ItemPartsResponse(BaseModel):
    """What one item is made of (T13.3, P-81): its standard BOM down to parts."""

    sku: str
    assembled: bool = Field(description="False for a plain item; then `parts` is empty.")
    parts: List[ItemPartResponse]


class UnrecordedPartResponse(BaseModel):
    """A part that sold in the window with no located stock (T13.2)."""

    sku: str
    item_name: Optional[str] = Field(default=None, description="Null when not in the catalogue.")
    lines: int = Field(description="Order lines in the window that need this part.")
    unlocated_qty: int = Field(description="Stock recorded without a location (normally 0).")


class LocationCoverageResponse(BaseModel):
    """Location coverage of the parts that sell (T13.2, V2_STOCK_DELTA MQ9, MQ14)."""

    days: int
    sold: int = Field(description="Parts the orders of the window need.")
    located: int = Field(description="Of those, parts with stock at a location.")
    unrecorded: List[UnrecordedPartResponse] = Field(
        description="The other parts, most order lines first."
    )


class OrderIssueResponse(BaseModel):
    """One open issue of a marketplace sync (T18.8, P-279). Never buyer data."""

    source: str = Field(description="The connection: `shopee` or `tiktok`.")
    order_sn: str = Field(
        description="The marketplace's order number, as text (TikTok: 18 digits)."
    )
    reason: str = Field(
        description="`unknown_status`, `missing_deadline`, `missing_field`, `bundle`, "
        "`number_conflict`, `not_found`; for devs also `unknown_platform`."
    )
    detail: Optional[str] = Field(
        None, description="The status, field name or source the reason is about."
    )
    first_seen: UTCDateTime
    last_seen: UTCDateTime
    platform: Optional[str] = Field(None, description="The stored order's platform, if stored.")
    stored: bool = Field(description="False when the order couldn't be stored (no deadline).")


class UnmappedLineResponse(BaseModel):
    """A line of an open order that resolves to no item: no listing BOM, and its SKU is neither
    an item nor a standard BOM (T18.8, CATALOG_DATA_DISCUSSION revision 2)."""

    order_sn: str
    platform: str
    listing_id: Optional[str] = Field(
        None, description="The variant (else listing) id, as text: TikTok's have 19 digits."
    )
    sku: Optional[str] = Field(None, description="The seller SKU the marketplace sent, if any.")
    name: Optional[str] = Field(None, description="The listing and variant name.")
    quantity: int


class MarketplaceWarningResponse(BaseModel):
    """A technical warning about a marketplace connection, for devs (T18.8, LQ1)."""

    code: str = Field(
        description="`tiktok_not_connected`, `tiktok_authorization_ending` (`days` left, "
        "`since` = when it ends), `tiktok_sync_failing` (`since` = the last good run), "
        "`no_tokopedia_orders` (`days` without one, `since` = the last one)."
    )
    days: Optional[float] = None
    since: Optional[UTCDateTime] = None


class OrderAttentionResponse(BaseModel):
    """What needs somebody's attention among the orders (T18.8)."""

    issues: List[OrderIssueResponse]
    unmapped: List[UnmappedLineResponse]
    warnings: List[MarketplaceWarningResponse] = Field(
        description="Only for accounts with `marketplace.alerts` (devs); empty otherwise."
    )


class StockChangeResponse(BaseModel):
    """One ``warehouse.stocks_log`` row for the console (T7.13). Rows from before T4.3 have only
    ``message``; the structured fields are then null."""

    id: int
    timestamp: UTCDateTime
    sku: Optional[str] = None
    item_name: Optional[str] = None
    location: Optional[str] = None
    delta: Optional[int] = None
    before: Optional[int] = None
    after: Optional[int] = None
    reason: Optional[str] = Field(
        default=None,
        description=(
            "adjust_set, adjust_add, transfer_out, transfer_in, pick, pick_shortfall, "
            "pick_restore, mode_merge, cutover_clear, migration_merge, task_cancel_keep, "
            "drop_empty; null on legacy rows."
        ),
    )
    actor: Optional[str] = None
    ref_type: Optional[str] = Field(default=None, description="For example pick_entry or transfer.")
    ref_id: Optional[str] = None
    message: str
    order_sn: Optional[str] = Field(
        default=None, description="For picks: the order of the pick entry, while it exists."
    )
    task_id: Optional[int] = Field(
        default=None,
        description="The task of a task count, or of a task pick's entry while it exists.",
    )


class StockUpdateResponse(BaseModel):
    success: bool
    sku: str
    stock: int
    item_name: Optional[str] = None
    location: Optional[str] = None


class ShopeeAcquireResponse(MessageResponse):
    order_sn: str


class OrderHolderResponse(BaseModel):
    """Who holds an order after a takeover, release or reassign (T12.4)."""

    order_sn: str
    owner_user: Optional[str] = None
    previous_owner: Optional[str] = None


class OrderSyncResponse(BaseModel):
    """What the console's *Sync orders* did, per connection (IMPLEMENTATION_PLAN T19.1, P-288)."""

    shopee: Literal["ok", "failed"] = Field(description="Whether the Shopee sync went through.")
    shopee_error: Optional[str] = Field(
        None,
        description=(
            "The error code when `shopee` is `failed`: `shopee_fetch_failed` or "
            "`shopee_reauth_required`."
        ),
    )
    tiktok: Literal["ok", "shadow", "recent", "running", "off", "failed"] = Field(
        description=(
            "The TikTok Shop / Tokopedia sync: `ok` ran; `shadow` ran in shadow mode (nothing "
            "shows in the lists); `recent` a run finished less than 30 s ago and went well; "
            "`running` one is running now; `off` the sync is switched off (`TIKTOK_SYNC`); "
            "`failed` this run, or the one less than 30 s ago, failed (see `tiktok.sync.failed` "
            "in the log)."
        )
    )
    orders: List[ShopeeOrderResponse] = Field(
        default_factory=list,
        description="Active orders of every marketplace, as `GET /orders` returns them to an admin.",
    )


class OrderReassignRequest(BaseModel):
    username: Username


# Shopee Response Models ----
class ILImageInfo(BaseModel):
    image_url: str


class ODItemList(BaseModel):
    item_id: int
    item_name: str
    item_sku: str
    model_id: Optional[int] = None
    model_name: Optional[str] = None
    model_sku: Optional[str] = None
    model_quantity_purchased: int
    image_info: ILImageInfo


class ODRecipientAddress(BaseModel):
    name: str
    city: str


class ODPackageList(BaseModel):
    package_number: str
    logistics_status: str
    shipping_carrier: str


class ShpOrderDetails(BaseModel):
    order_sn: str
    order_status: str
    ship_by_date: datetime
    note: Optional[str] = None
    item_list: List[ODItemList]
    package_list: List[ODPackageList]
    split_up: bool
    recipient_address: ODRecipientAddress
    # Unix seconds (T19.3): create_time comes by default, pay_time when asked for; 0 or absent
    # when there is none (COD has no pay_time).
    create_time: Optional[int] = None
    pay_time: Optional[int] = None


class ShpOrderListItem(BaseModel):
    order_sn: str
    order_status: Optional[str] = None


class ShpOrderList(BaseModel):
    more: bool
    next_cursor: Optional[str] = None
    order_list: List[ShpOrderListItem]


class MTNFailList(BaseModel):
    package_number: str
    fail_reason: str


class MTNSuccessList(BaseModel):
    package_number: str
    tracking_number: str
    pickup_code: Optional[str] = None


class ShpMassTrackingNumber(BaseModel):
    success_list: List[MTNSuccessList]
    fail_list: List[MTNFailList]


class OrderListT(BaseModel):
    order_list: List[ShpOrderDetails]


class ShopeeTokenResponse(BaseModel):
    """Response model for /api/v2/auth/access_token/get"""

    error: Optional[str] = None
    message: Optional[str] = None
    request_id: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expire_in: Optional[int] = None


def get_payload(v: Any) -> str:
    if isinstance(v, ShpOrderList):
        return "ol"
    if isinstance(v, ShpMassTrackingNumber):
        return "mtn"
    if isinstance(v, OrderListT):
        return "olT"

    if isinstance(v, BaseModel):
        return v.__class__.__name__

    if isinstance(v, dict):
        if "order_list" in v and "more" in v:
            return "ol"
        if "success_list" in v and "fail_list" in v:
            return "mtn"
        if "order_list" in v:
            return "olT"

    raise TypeError(f"Unexpected payload type: {type(v)}")


PayloadType = Annotated[
    Union[
        Annotated[ShpOrderList, Tag("ol")],
        Annotated[ShpMassTrackingNumber, Tag("mtn")],
        Annotated[OrderListT, Tag("olT")],
    ],
    Discriminator(get_payload),
]


class ShopeeResponse(BaseModel):
    error: Optional[str] = None
    message: Optional[str] = None
    request_id: str
    response: Optional[PayloadType] = None
    warning: Optional[str] = None


class ShopeeShopInfo(ShopeeResponse):
    """GetShopInfo (`/api/v2/shop/get_shop_info`): its fields are top-level, not in `response`.
    Only what Dev → Marketplaces shows is kept."""

    shop_name: Optional[str] = None
    region: Optional[str] = None
    auth_time: Optional[int] = None
    expire_time: Optional[int] = Field(None, description="When the authorization ends (epoch s).")
