"""The API and WebSocket schemas (Pydantic). A change here changes `openapi/*.json`;
operator-facing ones are contract v2 (`tests/contracts/client_v2.json`): additive only."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import List, Optional, Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator, Field

from .common import (
    ADDRESS_PATTERN,
    CONFIG_VERSION_DESCRIPTION,
    DEFAULT_LANGUAGE,
    DEVICE_NONCE_PATTERN,
    DEVICE_TOKEN_DESCRIPTION,
    DeviceCommandKind,
    LOCATION_MAX_LENGTH,
    Language,
    NONCE_PATTERN,
    ORDER_SN_MAX_LENGTH,
    SCAN_MAX_LENGTH,
    SKU_MAX_LENGTH,
    TAGS_MAX_ITEMS,
    TAG_MAX_LENGTH,
    TASK_LINES_MAX_ITEMS,
    TASK_NOTE_MAX_LENGTH,
    TASK_REASON_MAX_LENGTH,
    TASK_REFERENCE_MAX_LENGTH,
    TaskStatus,
    TaskType,
    UTCDateTime,
    Username,
    resolved_language,
)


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


class DeviceRegisterResponse(DeviceResponse):
    device_token: Optional[str] = Field(None, description=DEVICE_TOKEN_DESCRIPTION)
    config_version: Optional[str] = Field(None, description=CONFIG_VERSION_DESCRIPTION)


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
    scan_input: Optional[Literal["wedge", "camera"]] = Field(
        None,
        description="How the device scans: `wedge` (a keyboard-wedge scanner) or `camera` (the "
        "phone's camera, app 3.2.0+; older apps read it as `wedge`). Step 23, P-324.",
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
    scan_input: Optional[Literal["wedge", "camera"]] = None
    scan_suffix: Optional[Literal["enter", "tab"]] = None
    warehouse_map: Optional[bool] = None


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
            "`skipped_no_key`, `skipped_discontinued`, `shopee_sku_cleared`, "
            "`console_owned_kept` (`SKU field: kept X, workbook Y` for fields edited in the "
            "console, T22.4)."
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


class HandoffAvailability(BaseModel):
    available: bool = Field(
        description="True when this account may open routers and routers is configured."
    )


class HandoffResponse(BaseModel):
    code: str = Field(description="One-time code for routers; single use.")
    expires_in: int = Field(description="Code lifetime in seconds.", examples=[60])
    url: str = Field(
        description="Routers' sign-in page; open it with `#code=<code>` appended.",
        examples=["https://routers.example/sso"],
    )


class HandoffRedeemRequest(BaseModel):
    code: str = Field(max_length=128, description="The code from `POST /auth/handoff`.")


class HandoffRedeemResponse(BaseModel):
    sub: str = Field(description="The order-checker username.")
    sid: str = Field(description="The order-checker session; pass it to introspect.")
    lang: str = Field(description="The account's language (`id` or `en`).")
    routers_role: Literal["admin", "view"] = Field(description="The role in routers.")


class IntrospectRequest(BaseModel):
    sid: str = Field(max_length=128)
    sub: str = Field(max_length=128)


class IntrospectResponse(BaseModel):
    active: bool
    routers_role: Optional[Literal["admin", "view"]] = None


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


# ------------------------------------------------------------------------------
# Labels (IMPLEMENTATION_PLAN T22.3; LABEL_PRINTING_DELTA)
# ------------------------------------------------------------------------------
from ..domain.labels.model import FIELDS as LABEL_FIELDS  # noqa: E402
from ..domain.labels.model import LabelKind, LabelLayout, LabelStock, LabelType  # noqa: E402

LabelValues = Annotated[
    dict[str, Optional[str]],
    Field(
        default_factory=dict,
        max_length=20,
        description="Values typed on the page; they win over the item's (an empty one clears it).",
    ),
]


class LabelItemEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=64)
    count: int = Field(1, ge=1, le=500, description="Labels of this item.")
    values: LabelValues


class LabelLocationEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: str = Field(min_length=1, max_length=80)
    count: int = Field(1, ge=1, le=500)
    values: LabelValues


class LabelJob(BaseModel):
    """What to draw: the layout, the code's payload and the items or locations (T22.3)."""

    model_config = ConfigDict(extra="forbid")
    kind: LabelKind
    layout: str = Field(min_length=1, max_length=40, description="A layout id of this kind.")
    payload: Optional[str] = Field(
        None,
        max_length=80,
        description="A preset name of the label type, or a payload format such as `{sku}`. "
        "Default: the type's payload.",
    )
    items: List[LabelItemEntry] = Field(default_factory=list, max_length=200)
    locations: List[LabelLocationEntry] = Field(default_factory=list, max_length=500)
    layout_override: Optional[LabelLayout] = Field(
        None, description="An edited copy of the layout, for this preview only (P-305)."
    )
    stock_override: Optional[LabelStock] = Field(
        None,
        description="An edited copy of the layout's stock (same id), for this job only; its "
        "queue is ignored, printing always uses the configured one.",
    )


class LabelRenderRequest(LabelJob):
    format: Literal["pdf", "zpl"]


class LabelPrintRequest(LabelJob):
    copies: int = Field(1, ge=1, le=50, description="Repeats the whole job.")


class LabelResult(BaseModel):
    subject: str = Field(description="The entry's SKU or location.")
    warnings: List[str]
    errors: List[str]
    saved_note: Optional[str] = Field(None, description="The item's own `label_note` (D41).")


class LabelPreviewResponse(BaseModel):
    rows: List[str] = Field(description="One SVG per row of labels, true size in mm.")
    row_w: float
    label_w: float
    label_h: float
    columns: int
    column_gap: float
    left_offset: float
    labels: int = Field(description="Labels in the job (rows x columns, blanks not counted).")
    results: List[LabelResult] = Field(description="Per entry, in request order.")
    payload: str = Field(description="The payload format used.")
    ok: bool = Field(description="No entry has an error; only then can the job print.")


class LabelPrintResponse(BaseModel):
    mode: Literal["dry_run", "cups"]
    job_id: str
    labels: int


class LabelConfigResponse(BaseModel):
    types: List[LabelType]
    layouts: List[LabelLayout]
    stocks: List[LabelStock]
    fields: dict[str, List[str]] = Field(description="The fields each label kind can show.")
    printing: Literal["off", "dry_run", "cups"]


class LabelLocation(BaseModel):
    location: str
    cluster: Optional[str] = None
    skus: int = Field(description="SKUs stored there; 0 for a map location without stock.")


class MapPrintRequest(BaseModel):
    wall: Literal["left", "right", "both"] = Field(
        description="Page 1 is for the left wall, page 2 for the right."
    )
    copies: int = Field(1, ge=1, le=20)


class MapPrintResponse(BaseModel):
    mode: Literal["dry_run", "cups"]
    job_id: str
    pages: int = Field(description="A4 pages printed.")


class LabelQueue(BaseModel):
    stock: str = Field(description="The label stock, or `map` for the A4 map's printer.")
    queue: str
    state: Literal["idle", "printing", "disabled", "unknown"]
    detail: str


_ = LABEL_FIELDS  # re-exported for the router


# ------------------------------------------------------------------------------
# Item editing (IMPLEMENTATION_PLAN T22.4, P-312; LABEL_PRINTING_DELTA D20)
# ------------------------------------------------------------------------------
_ItemText = Annotated[Optional[str], Field(None, max_length=200)]


class ItemEdit(BaseModel):
    """Only the fields sent are saved (and, but for `label_note`, become owned by the console);
    null clears one."""

    model_config = ConfigDict(extra="forbid")
    desc_label: _ItemText
    item_name: _ItemText
    uom: Annotated[Optional[str], Field(None, max_length=40)]
    category: Annotated[Optional[str], Field(None, max_length=80)]
    qty_per_pack: Optional[float] = Field(None, ge=0, le=1_000_000)
    qty_per_box: Annotated[Optional[str], Field(None, max_length=40)]
    whole_uom: Annotated[Optional[str], Field(None, max_length=40)]
    whole_deno: Optional[float] = Field(None, ge=0, le=1_000_000)
    label_note: Annotated[Optional[str], Field(None, max_length=120)]

    @field_validator(
        "desc_label", "item_name", "uom", "category", "qty_per_box", "whole_uom", "label_note"
    )
    @classmethod
    def _trimmed(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = " ".join(v.split())
        return v or None


class ItemDetail(BaseModel):
    sku: str
    desc_label: Optional[str] = None
    item_name: Optional[str] = None
    uom: Optional[str] = None
    category: Optional[str] = None
    qty_per_pack: Optional[float] = None
    qty_per_box: Optional[str] = None
    whole_uom: Optional[str] = None
    whole_deno: Optional[float] = None
    label_note: Optional[str] = Field(None, description="Default note on the item's labels.")
    location: Optional[str] = None
    console_fields: List[str] = Field(
        description="Fields edited in the console; the workbook import keeps their values."
    )
