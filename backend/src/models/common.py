"""Shared by the tables and the API schemas: enums, limits, value sets and annotated types."""

from __future__ import annotations

from enum import Enum as PyEnum
from datetime import datetime
from typing import Optional, Annotated, Literal

from pydantic import AfterValidator, PlainSerializer, WithJsonSchema, Field

from ..timezone import as_utc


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


DEVICE_STATUSES = ("pending", "active", "revoked")


DEVICE_TOKEN_DESCRIPTION = (
    "Update token for `X-Device-Token` on `/v2/client/*` (T8.2). Only when the request said "
    "`needs_token` and the device is `active`; shown once, the server keeps only its hash."
)


CONFIG_VERSION_DESCRIPTION = (
    "Version of this device's config (T8.5, P-75). When it differs from the one the app "
    "applied, fetch `GET /v2/device/config`."
)


ADDRESS_PATTERN = r"^https?://[^\s/?#]+(:[0-9]+)?/?$"


DEVICE_ASSIGN_MODES = ("direct", "preselect")


DeviceCommandKind = Literal["update_now", "refresh_config"]


# The marketplace connection an order or a listing comes from (P-286). A sync only ever touches
# its own source's orders.
SOURCE_SHOPEE = "shopee"


# One TikTok Shop connection brings Tokopedia and TikTok Shop orders (IMPLEMENTATION_PLAN step 18).
SOURCE_TIKTOK = "tiktok"


TASK_TYPES = ("count", "pick")


TASK_STATUSES = ("open", "blocked", "done", "cancelled")


TASK_LINE_KINDS = ("count", "entered", "leaf")


# Pydantic Models ----
# Request size limits (IMPLEMENTATION_PLAN T2.14). They bound abusive input; real scanner
# payloads (including multi-line QR content) stay far below them.
SCAN_MAX_LENGTH = 1024


ORDER_SN_MAX_LENGTH = 64


LOCATION_MAX_LENGTH = 128


TAG_MAX_LENGTH = 64


TAGS_MAX_ITEMS = 16


CLOSE_MAX_ITEMS = 10_000


NONCE_PATTERN = r"^[A-Za-z0-9_-]{16,64}$"


# Device state polls (T8.4a, P-25): the device's Unix time, a dash, then random characters.
DEVICE_NONCE_PATTERN = r"^[0-9]{10}-[A-Za-z0-9_]{8,48}$"


# Tasks (IMPLEMENTATION_PLAN T9.2) ----
TASK_NOTE_MAX_LENGTH = 500


TASK_REFERENCE_MAX_LENGTH = 200


TASK_REASON_MAX_LENGTH = 200


TASK_LINES_MAX_ITEMS = 200


SKU_MAX_LENGTH = 200


Username = Annotated[str, Field(min_length=1, max_length=64)]


TaskType = Literal["count", "pick"]


TaskStatus = Literal["open", "blocked", "done", "cancelled"]
