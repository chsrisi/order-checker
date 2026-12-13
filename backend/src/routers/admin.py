import logging
from dataclasses import replace
from datetime import date, datetime
from typing import Any, List, Optional
from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import StreamingResponse

from .bom import bom_router
from .admin_shopee import shopee_config_router, shopee_connection_router
from .admin_tiktok import tiktok_connection_router
from .admin_tasks import tasks_router
from .admin_orders import new_router as new_orders_router, old_orders_router, orders_router
from .admin_dev import dev_router
from .admin_imports import imports_router
from .admin_labels import labels_router
from .admin_items import items_router as admin_items_router
from .admin_order_issues import order_issues_router
from ..models import (
    AdminDayDetailResponse,
    AdminDayResponse,
    AdminLookupResponse,
    AdminLoginRequest,
    AdminDeviceAssign,
    AdminDeviceUpdate,
    AdminDeviceResponse,
    AdminDeviceCommandCreate,
    AdminEnrollmentCode,
    DeviceCommandKind,
    DeviceConfigSettings,
    AdminPasswordReset,
    AdminUserCreate,
    LanguageUpdate,
    DeleteCountResponse,
    MessageResponse,
    OutboundResponse,
    LocationCoverageResponse,
    StockChangeResponse,
    ShopeeOrderResponse,
    User,
    UserResponse,
    AccountResponse,
)
from ..dependencies import require_admin
from ..permissions import permissions_of
from ..timezone import business_time
from ..services import (
    auth_service,
    device_assignment_service,
    device_service,
    layout_service,
    login_request_service,
    outbound_service,
    queries,
    shopee_service,
)

logger = logging.getLogger("backend.routers.admin")

router = APIRouter(prefix="/admin", tags=["admin"])
router.include_router(bom_router)
router.include_router(shopee_config_router)
router.include_router(shopee_connection_router)
router.include_router(tiktok_connection_router)
router.include_router(dev_router)
router.include_router(imports_router)
router.include_router(labels_router)
router.include_router(admin_items_router)
router.include_router(order_issues_router)
router.include_router(tasks_router)
router.include_router(orders_router)
router.include_router(old_orders_router)
router.include_router(new_orders_router)


@router.get(
    "/users",
    response_model=List[UserResponse],
    summary="List operator accounts",
    description="Returns usernames and scopes for all client accounts. Password hashes are never serialized.",
    responses={403: {"description": "Admin scope required"}},
)
def get_users(current_user: User = Depends(require_admin)):
    users = queries.get_all_user_data()
    logger.info(f"Admin {current_user.username} fetched {len(users)} client users")
    return users


@router.post(
    "/users",
    response_model=UserResponse,
    summary="Create an operator account",
    description=(
        "Creates a client-scope account. This is how operator accounts are created when "
        "self-registration is disabled (production)."
    ),
    responses={
        403: {"description": "Admin scope required"},
        409: {"description": "Username already exists"},
    },
)
async def create_user(body: AdminUserCreate, current_user: User = Depends(require_admin)):
    user = await auth_service.admin_create_user(body.username, body.password)
    logger.info(f"Admin {current_user.username} created user {body.username}")
    return user


@router.post(
    "/users/{username}/password",
    response_model=MessageResponse,
    summary="Reset an operator password",
    description=(
        "Sets a new password, revokes all of the user's sessions (tokens stop working on the "
        "next request) and closes their WebSocket connections, so every device must log in "
        "again."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Client account not found"},
    },
)
async def reset_user_password(
    body: AdminPasswordReset,
    username: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$"),
    current_user: User = Depends(require_admin),
):
    await auth_service.admin_reset_password(username, body.password)
    logger.info(f"Admin {current_user.username} reset the password of {username}")
    return {"message": "Password reset; all sessions revoked"}


@router.put(
    "/users/{username}/language",
    response_model=UserResponse,
    summary="Set an operator's language",
    description=(
        "Sets a client account's language (`id` or `en`). It applies at that worker's next "
        "session start: the apps read the `lang` claim of the next token pair "
        "(V2_LOCALIZATION_DELTA LQ18, LQ19)."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Client account not found"},
    },
)
async def set_user_language(
    body: LanguageUpdate,
    username: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$"),
    current_user: User = Depends(require_admin),
):
    user = await auth_service.set_language(username, body.language, client_only=True)
    logger.info(f"Admin {current_user.username} set the language of {username}")
    return user


@router.get(
    "/me",
    response_model=AccountResponse,
    summary="Your own account and permissions",
    description=(
        "Who is logged in and what their role may do (T11.2). The console shows pages and "
        "actions by these permissions, never by role name."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def read_own_account(current_user: User = Depends(require_admin)):
    return AccountResponse(
        username=current_user.username,
        scope=current_user.scope,
        language=current_user.language,
        permissions=sorted(permissions_of(current_user.scope)),
    )


@router.put(
    "/me/language",
    response_model=UserResponse,
    summary="Set your own language",
    description=(
        "The console account menu (V2_LOCALIZATION_DELTA LQ17). Returned in the `lang` claim "
        "from the next token pair on."
    ),
    responses={403: {"description": "Admin scope required"}},
)
async def set_own_language(body: LanguageUpdate, current_user: User = Depends(require_admin)):
    return await auth_service.set_language(current_user.username, body.language, client_only=False)


@router.get(
    "/devices",
    response_model=List[AdminDeviceResponse],
    summary="List v2 devices",
    description=(
        "Registered v2 operator devices, most recently seen first: status, current operator, "
        "model, Android version, app versionCode, last contact, `online` (a session of the "
        "device has an open live-update socket right now), `reachable` (it polled from its "
        "login screen within 30 s), a waiting worker switch (`assignment`) and what happened "
        "to the last one. Live updates: the admin WebSocket frame `devices_update` carries "
        "this same list."
    ),
    responses={403: {"description": "Admin scope required"}},
)
async def list_devices(_admin: User = Depends(require_admin)):
    return await device_assignment_service.admin_devices()


DEVICE_ACTION_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: {"description": "Admin scope required"},
    404: {"description": "Device not found"},
    409: {"description": "Not allowed from the device's current status"},
}
DeviceId = Path(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


async def _device_action(device_id: str, status: str, admin: User) -> AdminDeviceResponse:
    await device_service.set_status(device_id, status, admin.username or "")
    if status == "revoked":
        await device_assignment_service.drop_for_revoked(device_id, admin.username or "")
    else:
        await device_assignment_service.announce()
    return await device_assignment_service.admin_device(device_id)


@router.post(
    "/devices/{device_id}/approve",
    response_model=AdminDeviceResponse,
    summary="Approve a device",
    description=(
        "`pending` → `active`: the scanner is trusted (a direct worker switch needs it). "
        "Idempotent on an `active` device; a `revoked` device answers 409."
    ),
    responses=DEVICE_ACTION_RESPONSES,
)
async def approve_device(device_id: str = DeviceId, current_user: User = Depends(require_admin)):
    return await _device_action(device_id, "active", current_user)


@router.post(
    "/devices/{device_id}/revoke",
    response_model=AdminDeviceResponse,
    summary="Revoke a device",
    description=(
        "`pending` or `active` → `revoked`, final: every session on the device ends at once "
        "(its sockets close) and it can no longer log in, register or ask for a login. The "
        "workers stay logged in on their other devices. Idempotent on a `revoked` device."
    ),
    responses=DEVICE_ACTION_RESPONSES,
)
async def revoke_device(device_id: str = DeviceId, current_user: User = Depends(require_admin)):
    return await _device_action(device_id, "revoked", current_user)


@router.patch(
    "/devices/{device_id}",
    response_model=AdminDeviceResponse,
    summary="Rename a device",
    description="Sets the name the console shows (`label`, at most 40 characters; empty clears it).",
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device not found"},
    },
)
async def update_device(
    body: AdminDeviceUpdate,
    device_id: str = DeviceId,
    current_user: User = Depends(require_admin),
):
    return await device_assignment_service.rename(device_id, body, current_user.username or "")


@router.put(
    "/devices/{device_id}/config",
    response_model=AdminDeviceResponse,
    summary="Set the settings pushed to a device",
    description=(
        "Replaces the device's pushed settings (T8.5, P-73): `server_profile` (addresses; the "
        "Cloudflare service token comes from the server's settings), `scan_input` (only "
        "`wedge`), `scan_suffix`. A key left out or null is not pushed. The device fetches "
        "them at its next register or login-screen poll, or on `refresh_config`."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device not found"},
    },
)
async def set_device_config(
    body: DeviceConfigSettings,
    device_id: str = DeviceId,
    current_user: User = Depends(require_admin),
):
    return await device_assignment_service.set_config(device_id, body, current_user.username or "")


@router.post(
    "/devices/enrollment-code",
    response_model=AdminEnrollmentCode,
    summary="Create a code to enroll a device",
    description=(
        "A one-time code, valid 10 minutes, to show as a QR (`qr_text`) and as text (T8.3, "
        "P-78). A new code replaces this admin's previous one. The device that sends it with its "
        "key is enrolled as `active`. 409 `enrollment_not_configured` while "
        "`DEVICE_ENROLL_ADDRESS` is unset; 503 Redis down."
    ),
    responses={
        403: {"description": "Admin scope required"},
        409: {"description": "`enrollment_not_configured`"},
        503: {"description": "Redis unavailable"},
    },
)
async def create_enrollment_code(current_user: User = Depends(require_admin)):
    return await device_assignment_service.enrollment_code(current_user.username or "")


@router.post(
    "/devices/{device_id}/commands",
    response_model=AdminDeviceResponse,
    summary="Send a command to a device",
    description=(
        "`update_now` (check for an update now and offer it to install) or `refresh_config` "
        "(fetch the pushed settings again) (T8.4b). Replaces a waiting command of the same "
        "kind. Delivered to the device's open sockets at once, otherwise at its next login or "
        "login-screen poll, within `DEVICE_COMMAND_TTL_SECONDS` (24 h). The device reports "
        "back; `last_command` shows how it ended."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device not found"},
        409: {"description": "`device_is_revoked`"},
        503: {"description": "Redis unavailable (nothing sent)"},
    },
)
async def send_device_command(
    body: AdminDeviceCommandCreate,
    device_id: str = DeviceId,
    current_user: User = Depends(require_admin),
):
    return await device_assignment_service.send_command(
        device_id, body.kind, current_user.username or ""
    )


@router.delete(
    "/devices/{device_id}/commands/{kind}",
    response_model=AdminDeviceResponse,
    summary="Cancel a waiting device command",
    description="Idempotent (T8.4b).",
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device not found"},
        503: {"description": "Redis unavailable"},
    },
)
async def cancel_device_command(
    kind: DeviceCommandKind,
    device_id: str = DeviceId,
    current_user: User = Depends(require_admin),
):
    return await device_assignment_service.cancel_command(
        device_id, kind, current_user.username or ""
    )


@router.post(
    "/devices/{device_id}/logout",
    response_model=MessageResponse,
    summary="Log out this device",
    description=(
        "Ends every session on the device at once (its sockets close) and drops a waiting "
        "worker switch. The workers stay logged in on their other devices. The device's login "
        "screen is told why on its next state poll."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device not found"},
        409: {"description": "Device is revoked"},
    },
)
async def logout_device(device_id: str = DeviceId, current_user: User = Depends(require_admin)):
    count = await device_assignment_service.logout(device_id, current_user.username or "")
    return {"message": f"{count} session(s) revoked"}


@router.post(
    "/devices/{device_id}/assign",
    response_model=AdminDeviceResponse,
    summary="Switch the worker on a device",
    description=(
        "Ends the device's sessions and leaves an assignment that the device collects on its "
        "next state poll, within `DEVICE_ASSIGNMENT_TTL_SECONDS` (600). `direct` logs the "
        "worker in without a password and needs an `active` device; `preselect` selects the "
        "worker on the login screen. A new assignment replaces the previous one. The worker's "
        "sessions on other devices are untouched."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device or client account not found"},
        409: {"description": "Device is revoked, or not approved (direct mode)"},
        503: {"description": "Redis unavailable (nothing was changed)"},
    },
)
async def assign_device(
    body: AdminDeviceAssign,
    device_id: str = DeviceId,
    current_user: User = Depends(require_admin),
):
    return await device_assignment_service.assign(device_id, body, current_user.username or "")


@router.delete(
    "/devices/{device_id}/assign",
    response_model=AdminDeviceResponse,
    summary="Cancel a worker switch",
    description="Drops the waiting assignment; idempotent. The device stays logged out.",
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Device not found"},
        503: {"description": "Redis unavailable"},
    },
)
async def cancel_device_assignment(
    device_id: str = DeviceId, current_user: User = Depends(require_admin)
):
    return await device_assignment_service.cancel(device_id, current_user.username or "")


@router.get(
    "/login-requests",
    response_model=List[AdminLoginRequest],
    summary="List pending login requests",
    description="Operators waiting on their login screen for an admin's approval, oldest first.",
    responses={
        403: {"description": "Admin scope required"},
        503: {"description": "Redis unavailable"},
    },
)
async def list_login_requests(_admin: User = Depends(require_admin)):
    return await login_request_service.pending()


DECIDE_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: {"description": "Admin scope required"},
    404: {"description": "Request expired, cancelled or unknown"},
    409: {"description": "Already decided"},
    503: {"description": "Redis unavailable"},
}
LoginRequestId = Path(..., pattern=r"^[0-9a-f]{32}$")


@router.post(
    "/login-requests/{request_id}/approve",
    response_model=MessageResponse,
    summary="Approve a login request",
    description="The device that asked can collect one session within a short window.",
    responses=DECIDE_RESPONSES,
)
async def approve_login_request(
    request_id: str = LoginRequestId, current_user: User = Depends(require_admin)
):
    await login_request_service.decide(request_id, "approved", current_user.username or "")
    return {"message": "Login approved"}


@router.post(
    "/login-requests/{request_id}/deny",
    response_model=MessageResponse,
    summary="Deny a login request",
    description="The waiting device is told and returns to its login screen.",
    responses=DECIDE_RESPONSES,
)
async def deny_login_request(
    request_id: str = LoginRequestId, current_user: User = Depends(require_admin)
):
    await login_request_service.decide(request_id, "denied", current_user.username or "")
    return {"message": "Login denied"}


@router.post(
    "/users/{username}/logout",
    response_model=MessageResponse,
    summary="Log an operator out everywhere",
    description=(
        "Revokes every session of a client account: its access and refresh tokens stop "
        "working on the next request and its WebSocket connections are closed. Each device "
        "returns to its login screen; the password is unchanged."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Client account not found"},
    },
)
async def logout_user_everywhere(
    username: str = Path(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$"),
    current_user: User = Depends(require_admin),
):
    count = await auth_service.admin_logout_user(username)
    logger.info(f"Admin {current_user.username} logged out {username} everywhere")
    return {"message": f"{count} session(s) revoked"}


@router.delete(
    "/users",
    response_model=MessageResponse,
    summary="Delete an operator account",
    description=(
        "Deletes a client account and its refresh tokens and outbound scans. Its pick "
        "entries are deleted with their stock restored, and its claimed orders are released."
    ),
    responses={
        403: {"description": "Admin scope required"},
        404: {"description": "Client account not found"},
    },
)
async def delete_user(
    username: str = Query(...),
    current_user: User = Depends(require_admin),
):
    await auth_service.delete_user(username, actor=current_user.username)
    logger.info(f"Admin {current_user.username} deleted user {username}")
    return {"message": "User and associated data deleted successfully"}


# T5.2: history pages, newest first; X-Total-Count carries the full size.
HISTORY_LIMIT = Query(500, ge=1, le=2000, description="Page size (newest first).")
HISTORY_OFFSET = Query(0, ge=0, description="Rows to skip.")
# Delta 9 (Q40): server-side filters. Times are ISO 8601; without an offset they are UTC.
CLOSED_FROM = Query(None, description="Closed at or after this time (inclusive).")
CLOSED_TO = Query(None, description="Closed at or before this time (inclusive).")
# V2_ORDERS_DELTA Q53: business days, by scan time.
DAY_FROM = Query(None, description="On or after this business day (YYYY-MM-DD).")
DAY_TO = Query(None, description="On or before this business day (YYYY-MM-DD).")
SEARCH = Query(None, max_length=100, description="Case-insensitive substring search.")


def _history_filter(closed_from, closed_to, day_from, day_to, q) -> queries.HistoryFilter:
    return queries.HistoryFilter(
        closed_from=closed_from, closed_to=closed_to, day_from=day_from, day_to=day_to, q=q
    )


@router.get(
    "/history/outbound",
    response_model=List[OutboundResponse],
    summary="Get closed outbound history",
    description=(
        "Returns only scans that have been closed by an administrator. Optional filters: close "
        "time range, day range (scan time), and `q` over label, worker and tags."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def get_outbound_history(
    response: Response,
    limit: int = HISTORY_LIMIT,
    offset: int = HISTORY_OFFSET,
    current_user: User = Depends(require_admin),
    closed_from: Optional[datetime] = CLOSED_FROM,
    closed_to: Optional[datetime] = CLOSED_TO,
    day_from: Optional[date] = DAY_FROM,
    day_to: Optional[date] = DAY_TO,
    q: Optional[str] = SEARCH,
):
    items, total = queries.get_outbound_history(
        limit=limit,
        offset=offset,
        f=_history_filter(closed_from, closed_to, day_from, day_to, q),
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get(
    "/stock-changes",
    response_model=List[StockChangeResponse],
    summary="Stock change history",
    description=(
        "Every stock change from the stock log, newest first, paged (`X-Total-Count`). "
        "Filters: `sku` and `actor` (exact, case-insensitive), `reason` (repeatable), and a "
        "`from` / `to` time range (inclusive). Rows from before the structured log have only "
        "`message`."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def get_stock_changes(
    response: Response,
    limit: int = Query(100, ge=1, le=500, description="Page size (newest first)."),
    offset: int = HISTORY_OFFSET,
    current_user: User = Depends(require_admin),
    sku: Optional[str] = Query(None, max_length=200),
    actor: Optional[str] = Query(None, max_length=64),
    reason: Optional[List[str]] = Query(None, max_length=20, description="Any of these reasons."),
    since: Optional[datetime] = Query(None, alias="from", description="At or after this time."),
    until: Optional[datetime] = Query(None, alias="to", description="At or before this time."),
):
    rows, total = queries.get_stock_changes(
        limit=limit,
        offset=offset,
        f=queries.StockChangeFilter(
            sku=sku, actor=actor, reasons=tuple(reason or ()), since=since, until=until
        ),
    )
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get(
    "/stock/unrecorded",
    response_model=LocationCoverageResponse,
    summary="Parts to record",
    description=(
        "Location coverage of the parts the orders of the last `days` need (by ship-by date), "
        "resolved like the order payload: the listing's marketplace BOM, else the line's SKU, "
        "then the standard BOM down to parts. Lists the parts without stock at a location, "
        "most order lines first."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def get_unrecorded_parts(
    current_user: User = Depends(require_admin),
    days: int = Query(90, ge=7, le=365, description="Window in days, by ship-by date."),
):
    cov = queries.location_coverage(days)
    return LocationCoverageResponse(
        days=cov.days,
        sold=cov.sold,
        located=cov.located,
        unrecorded=[
            {
                "sku": p.sku,
                "item_name": p.item_name,
                "lines": p.lines,
                "unlocated_qty": p.unlocated_qty,
            }
            for p in cov.unrecorded
        ],
    )


@router.get(
    "/history/shopee/orders",
    response_model=List[ShopeeOrderResponse],
    summary="Get completed order history",
    description="Old name of `/admin/history/orders` (T18.3).",
    responses={403: {"description": "Admin scope required"}},
    deprecated=True,
)
@router.get(
    "/history/orders",
    response_model=List[ShopeeOrderResponse],
    summary="Get shipped and completed order history",
    description=(
        "History orders: orders that left (`SHIPPED`, `TO_CONFIRM_RECEIVE`, `COMPLETED`, "
        "`TO_RETURN`) and orders a close completed, newest first by close time, else by ship-by "
        "time. One that left without a close has `done: false`. Optional "
        "filters: completion (close) time range, day range, `q` over order SN, worker, "
        "tracking number and pickup code, and `platform` (where the buyer ordered: `shopee`, "
        "`tokopedia`, `tiktok_shop`)."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def get_orders_history(
    response: Response,
    limit: int = HISTORY_LIMIT,
    offset: int = HISTORY_OFFSET,
    current_user: User = Depends(require_admin),
    closed_from: Optional[datetime] = CLOSED_FROM,
    closed_to: Optional[datetime] = CLOSED_TO,
    day_from: Optional[date] = DAY_FROM,
    day_to: Optional[date] = DAY_TO,
    q: Optional[str] = SEARCH,
    platform: Optional[str] = Query(
        None, max_length=40, description="Only orders from this platform (T18.9)."
    ),
):
    f = _history_filter(closed_from, closed_to, day_from, day_to, q)
    orders, total = queries.get_shopee_orders_history(
        limit=limit,
        offset=offset,
        f=replace(f, platform=platform),
    )
    response.headers["X-Total-Count"] = str(total)
    return shopee_service.build_shopee_order_responses(orders)


@router.get(
    "/history/days",
    response_model=List[AdminDayResponse],
    summary="List history days",
    description=(
        "One row per business day (`BUSINESS_UTC_OFFSET`), newest first: the closed scans made "
        "that day, the History orders of that day (`orders_done`: those of its scans, and those "
        "with no scan on the day they were done, else their ship-by day; `orders_unscanned` of "
        "them had no scan), and the scans' tags. Optional day range, "
        "and `q`: only days holding a scan or an order that matches (same fields as the two "
        "history lists)."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def get_day_history(
    response: Response,
    limit: int = Query(50, ge=1, le=500, description="Page size (newest first)."),
    offset: int = HISTORY_OFFSET,
    _admin: User = Depends(require_admin),
    day_from: Optional[date] = DAY_FROM,
    day_to: Optional[date] = DAY_TO,
    q: Optional[str] = SEARCH,
):
    days, total = queries.get_day_history(
        limit=limit,
        offset=offset,
        f=queries.HistoryFilter(day_from=day_from, day_to=day_to, q=q),
    )
    response.headers["X-Total-Count"] = str(total)
    return days


@router.get(
    "/history/days/{day}",
    response_model=AdminDayDetailResponse,
    summary="Get one history day",
    description="All closed scans made on one business day and the History orders of that day.",
    responses={403: {"description": "Admin scope required"}},
)
def get_day(day: date, _admin: User = Depends(require_admin)):
    found = queries.get_day(day)
    return {
        "day": day,
        "orders": shopee_service.build_shopee_order_responses(found["orders"]),
        "scans": found["scans"],
    }


@router.get(
    "/lookup",
    response_model=AdminLookupResponse,
    summary="Find an exact label",
    description=(
        'Answers "did it leave?" for an order SN, a tracking number or a scanned label: the '
        "orders it names (ongoing or done, with `done_at` = its close) and its scans, open or "
        "closed. Exact match after trimming."
    ),
    responses={403: {"description": "Admin scope required"}},
)
def lookup_label(
    label: str = Query(..., min_length=1, max_length=1024, description="The exact label."),
    _admin: User = Depends(require_admin),
):
    found = queries.lookup_label(label)
    return {
        "label": label,
        "orders": shopee_service.build_shopee_order_responses(found["orders"]),
        "scans": found["scans"],
        "day": found["day"],
    }


@router.get(
    "/export/scans",
    summary="Export all outbound scans as CSV",
    description="Streams every outbound scan record, open and closed, newest first, as a timestamped CSV file.",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}, 403: {"description": "Admin scope required"}},
)
def export_scanned_items(current_user: User = Depends(require_admin)):
    csv_data = queries.get_export_scans_csv()
    return StreamingResponse(
        iter([csv_data]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=scanned_items_{business_time().strftime('%Y%m%d_%H%M%S')}.csv"
        },
    )


@router.get(
    "/export/stocks",
    summary="Export inventory as CSV",
    description="Streams stock quantities, locations, and item names as a timestamped CSV file.",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}, 403: {"description": "Admin scope required"}},
)
def export_stocks(current_user: User = Depends(require_admin)):
    csv_data = queries.get_export_stocks_csv(layout_service.label_lookup())
    return StreamingResponse(
        iter([csv_data]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=inventory_stocks_{business_time().strftime('%Y%m%d_%H%M%S')}.csv"
        },
    )


@router.delete(
    "/clear/outbound-items",
    response_model=DeleteCountResponse,
    summary="Clear every outbound scan",
    description="Permanently deletes open and closed outbound scan records. Use only after exporting required history.",
    responses={403: {"description": "Admin scope required"}},
)
async def clear_outbound_items(current_user: User = Depends(require_admin)):
    count = await outbound_service.clear_outbound_items(current_user.username)
    return {"message": "Outbound scans cleared", "deleted": count}
