"""Warehouse imports from Excel (T11.6, DEV_SCOPE_SPEC §4, P-53): admins and devs
(``warehouse.import``, DEV_SCOPE_DELTA DQ19); out of ``/admin/dev`` since DQ20."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile

from ..exceptions import DomainException
from ..models import ImportApply, ImportReport, User
from ..permissions import Perm
from ..services import import_service
from ..services.auth_service import require

imports_router = APIRouter(prefix="/imports", tags=["imports"])


_import = require(Perm.WAREHOUSE_IMPORT)
IMPORT_ID = Path(pattern=r"^[0-9a-f]{16}$")


@imports_router.post(
    "",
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


@imports_router.post(
    "/{import_id}/apply",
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
