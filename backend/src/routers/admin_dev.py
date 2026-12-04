"""Console maintenance endpoints (T11.3-T11.6, DEV_SCOPE_SPEC §4, P-52). Each one asks for its
own permission; only the ``dev`` role has them, except ``warehouse.import`` (the imports), which
admins have too (DEV_SCOPE_DELTA DQ19)."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Path, Query, Response, UploadFile

from ..models import (
    ImportApply,
    ImportReport,
    LogPage,
    ShopeeAuthLink,
    AccountCreate,
    AuditEntry,
    AdminPasswordReset,
    User,
    UserResponse,
)
from ..exceptions import DomainException
from ..permissions import Perm
from ..services import account_service, import_service, log_service, queries, shopee_auth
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


_import = require(Perm.WAREHOUSE_IMPORT)
IMPORT_ID = Path(pattern=r"^[0-9a-f]{16}$")


@dev_router.post(
    "/imports",
    response_model=ImportReport,
    summary="Upload a warehouse workbook (dry run)",
    description=(
        "Multipart: `file` (`.xlsx`, at most 20 MB), `target` (`items`, `stocks`, `bom`, "
        "`bom_marketplace`, `shopee_items`, `all`), `mode` (`update` or `seed`). Stores the file "
        "for an hour and answers the dry run with `import_id` (T11.6, P-53); `import_id` is null "
        "when the dry run found errors. Nothing is written. 400 `import_bad_file`; 413 "
        "`import_too_large`; 409 `import_busy`. Audited."
    ),
)
async def upload_import(
    file: UploadFile = File(...),
    target: Literal["items", "stocks", "bom", "bom_marketplace", "shopee_items", "all"] = Form(),
    mode: Literal["update", "seed"] = Form("update"),
    current_user: User = Depends(_import),
):
    data = await file.read(import_service.MAX_BYTES + 1)
    if len(data) > import_service.MAX_BYTES:
        raise DomainException(
            status_code=413, detail="The file is larger than 20 MB", code="import_too_large"
        )
    import_id = import_service.store(data, target, mode, current_user.username, file.filename or "")
    try:
        report = await import_service.run_locked(
            data, target, mode, apply=False, actor=current_user.username, ref=import_id
        )
    except Exception:
        import_service.discard(import_id)
        raise
    if report["errors"]:
        import_service.discard(import_id)  # nothing to apply
        import_id = None
    return {
        **report,
        "import_id": import_id,
        "confirm_required": import_service.confirm_required(mode),
    }


@dev_router.post(
    "/imports/{import_id}/apply",
    response_model=ImportReport,
    summary="Apply an uploaded workbook",
    description=(
        "Applies the file, target and mode of that upload in one transaction; the checks run "
        "again first. A seed outside development needs `confirm` = the target's name (400 "
        "`import_confirm_required`, DQ9). 404 `import_not_found` once applied or after an hour; "
        "409 `import_busy`. Audited."
    ),
)
async def apply_import(
    body: ImportApply,
    import_id: str = IMPORT_ID,
    current_user: User = Depends(_import),
):
    data, meta = import_service.load(import_id)
    target, mode = meta["target"], meta["mode"]
    if import_service.confirm_required(mode) and body.confirm != target:
        raise DomainException(
            status_code=400,
            detail=f"Type the target name ({target}) to seed",
            code="import_confirm_required",
            params={"target": target},
        )
    report = await import_service.run_locked(
        data, target, mode, apply=True, actor=current_user.username, ref=import_id
    )
    if report["applied"]:
        import_service.discard(import_id)
    return {
        **report,
        "import_id": None if report["applied"] else import_id,
        "confirm_required": import_service.confirm_required(mode),
    }
