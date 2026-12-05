"""Dev-only console endpoints (T11.3-T11.5, DEV_SCOPE_SPEC §4, P-52). Each one asks for its own
permission; only the ``dev`` role has them. The imports (T11.6), which admins have too since
DQ19, live in ``admin_imports.py`` (DQ20)."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, Path, Query, Response

from ..models import (
    LogPage,
    ShopeeAuthLink,
    AccountCreate,
    AuditEntry,
    AdminPasswordReset,
    User,
    UserResponse,
)
from ..permissions import Perm
from ..services import account_service, log_service, queries, shopee_auth
from ..services.auth_service import require

dev_router = APIRouter(prefix="/dev", tags=["dev"])

USERNAME = Path(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$")
_accounts = require(Perm.ADMINS_MANAGE)


@dev_router.get(
    "/accounts",
    response_model=list[UserResponse],
    summary="Console accounts",
    description="Every account that can log in to the console (admins and devs), by name.",
)
async def list_accounts(current_user: User = Depends(_accounts)):
    return await account_service.list_accounts()


@dev_router.post(
    "/accounts",
    response_model=UserResponse,
    status_code=201,
    summary="Create an admin account",
    description=(
        "A new **admin** (never a dev: those come only from `scripts.create_account`). Password "
        "at least 12 characters. 409 `username_taken`; 422 `invalid_username`, "
        "`password_too_short`. Audited."
    ),
)
async def create_admin(body: AccountCreate, current_user: User = Depends(_accounts)):
    return await account_service.create_admin(body.username, body.password, current_user.username)


@dev_router.post(
    "/accounts/{username}/password",
    status_code=204,
    summary="Reset an admin's password",
    description=(
        "Sets a new password and ends every session of that admin. 404 `account_not_found` for "
        "anything but an admin. Audited."
    ),
)
async def reset_admin_password(
    body: AdminPasswordReset,
    username: str = USERNAME,
    current_user: User = Depends(_accounts),
):
    await account_service.reset_admin_password(username, body.password, current_user.username)
    return Response(status_code=204)


@dev_router.delete(
    "/accounts/{username}",
    status_code=204,
    summary="Remove an admin account",
    description=(
        "Deletes an admin account (its sessions end). 404 `account_not_found` for anything but "
        "an admin; 409 `account_seeded` for `ADMIN_USERNAME`, `account_is_you` for yourself. "
        "Audited."
    ),
)
async def remove_admin(username: str = USERNAME, current_user: User = Depends(_accounts)):
    await account_service.remove_admin(username, current_user.username)
    return Response(status_code=204)


@dev_router.get(
    "/audit",
    response_model=list[AuditEntry],
    summary="Audit log",
    description="Maintenance actions, newest first. Page back with `before` = the smallest `id` seen.",
)
def read_audit(
    before: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require(Perm.AUDIT_READ)),
):
    return queries.list_audit(before_id=before, limit=limit)


@dev_router.get(
    "/shopee/auth-link",
    response_model=ShopeeAuthLink,
    summary="Shopee shop-authorization link",
    description=(
        "Signed `/api/v2/shop/auth_partner` URL (T11.4). Shopee sends the owner back to "
        "`redirect` with `code` and `shop_id`; paste the code into the exchange. The link "
        "expires a few minutes after it is made. 503 `shopee_not_configured`."
    ),
)
def shopee_auth_link(
    redirect: str = Query(min_length=8, max_length=512, pattern=r"^https?://"),
    current_user: User = Depends(require(Perm.SHOPEE_CREDENTIALS)),
):
    return {"url": shopee_auth.auth_link(redirect)}


@dev_router.get(
    "/logs",
    response_model=LogPage,
    summary="Backend log",
    description=(
        "Lines of `backend.log` and its rotated copies, newest first, masked (T11.5). Filters: "
        "`level` (minimum), `logger` (name prefix), `q` (text), `request_id`. Page back with "
        "`before` = the previous page's `next`. Read-only; no raw download."
    ),
)
def read_logs(
    level: Optional[Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]] = None,
    logger: Optional[str] = Query(default=None, max_length=200),
    q: Optional[str] = Query(default=None, max_length=200),
    request_id: Optional[str] = Query(default=None, max_length=100),
    before: Optional[str] = Query(default=None, max_length=64, pattern=r"^\d+:\d+$"),
    limit: int = Query(default=200, ge=1, le=log_service.MAX_LIMIT),
    current_user: User = Depends(require(Perm.LOGS_READ)),
):
    filters = log_service.Filters(level, logger or None, q or None, request_id or None)
    return log_service.read(filters, before, limit)
