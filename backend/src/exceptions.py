import logging
from typing import Any, Optional, TypeVar

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.responses import JSONResponse

logger = logging.getLogger("backend.exceptions")


# ---------------------------------------------------------------------- error codes
# V2_LOCALIZATION_DELTA LQ4, P-38: an error the operator or admin can see carries a stable
# snake_case ``code`` (and ``params`` for the values in its message), so the apps can show it in
# their language. ``detail`` stays English and unchanged. Codes are never reused for another
# meaning; the list is in docs/API.md ("Error codes").

E = TypeVar("E", bound=BaseException)


def with_code(exc: E, code: str, **params: Any) -> E:
    """Tags an exception (any type, raised anywhere) with its code; returns it for ``raise``."""
    exc.code = code  # ty: ignore[missing-attribute]  # tagged onto any exception type
    exc.params = params or None  # ty: ignore[missing-attribute]  # tagged onto any exception type
    return exc


def error_code(exc: BaseException) -> tuple[Optional[str], Optional[dict[str, Any]]]:
    return getattr(exc, "code", None), getattr(exc, "params", None)


# The console's login and the routers handoff at the root carry codes; the console's other root
# routes answer as they always did.
CODED_ROOT_PATHS = {"/auth/admin", "/auth/handoff"}


def coded_paths(path: str) -> bool:
    """Codes go to the v2 operator contract, the admin API, the console login and the internal
    API of the sister services (step 24)."""
    return (
        path.startswith("/v2/")
        or path.startswith("/admin/")
        or path.startswith("/internal/")
        or path in CODED_ROOT_PATHS
    )


class ErrorBody(BaseModel):
    """An error answer on /v2 and the admin API (OpenAPI only; handlers build it as a dict)."""

    detail: str = Field(description="English text; shown as it is when the app has no translation")
    code: Optional[str] = Field(
        None, description='Stable snake_case error code (docs/API.md, "Error codes")'
    )
    params: Optional[dict[str, str]] = Field(
        None, description="Values the message names, as text (for example `sku`, `requested`)"
    )


def add_error_body(spec: dict[str, Any]) -> dict[str, Any]:
    """Documents [ErrorBody] on every 4xx/5xx of a coded path that has no body schema yet
    (applied to the generated OpenAPI document, so it covers mirrored and native routes)."""
    if "ErrorBody" in spec.get("components", {}).get("schemas", {}):
        return spec
    spec.setdefault("components", {}).setdefault("schemas", {})["ErrorBody"] = (
        ErrorBody.model_json_schema(ref_template="#/components/schemas/{model}")
    )
    ref = {"$ref": "#/components/schemas/ErrorBody"}
    for path, operations in spec.get("paths", {}).items():
        if not coded_paths(path):
            continue
        for operation in operations.values():
            for status, response in operation.get("responses", {}).items():
                if status.isdigit() and int(status) >= 400 and "content" not in response:
                    response["content"] = {"application/json": {"schema": ref}}
    return spec


def error_body(
    request: Request, detail: Any, code: Optional[str], params: Optional[dict[str, Any]]
) -> dict:
    body: dict[str, Any] = {"detail": detail}
    if code and coded_paths(request.url.path):
        body["code"] = code
        if params:
            # Strings only: they fill in message text, and every client can type a string map.
            body["params"] = {key: str(value) for key, value in params.items()}
    return body


class DomainException(Exception):
    def __init__(
        self,
        status_code: int,
        detail: str,
        code: Optional[str] = None,
        params: Optional[dict[str, Any]] = None,
    ):
        self.status_code = status_code
        self.detail = detail
        self.code = code
        self.params = params

    @classmethod
    def from_error(cls, status_code: int, exc: BaseException) -> "DomainException":
        """``detail=str(exc)``, keeping the code [with_code] gave it where it was raised."""
        code, params = error_code(exc)
        return cls(status_code=status_code, detail=str(exc), code=code, params=params)


class CodedHTTPException(HTTPException):
    """An ``HTTPException`` with a code (auth, version gate, routers)."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        code: str,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ):
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.code = code
        self.params = params


async def coded_http_exception_handler(request: Request, exc: Exception):
    assert isinstance(exc, CodedHTTPException)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(request, exc.detail, exc.code, exc.params),
        headers=exc.headers,
    )


async def domain_exception_handler(request: Request, exc: Exception):
    status_code = exc.status_code if isinstance(exc, DomainException) else 500
    detail = exc.detail if isinstance(exc, DomainException) else "Internal server error"
    code, params = (exc.code, exc.params) if isinstance(exc, DomainException) else (None, None)
    logger.warning(
        "domain_error",
        extra={
            "event": "domain.error",
            "http_method": request.method,
            "http_path": request.url.path,
            "http_status": status_code,
            "detail": detail,
        },
    )
    return JSONResponse(
        status_code=status_code,
        content=error_body(request, detail, code, params),
    )


class ClientUpgradeRequired(Exception):
    """A /v2 client below the published ``min_supported_version_code`` (T6.3, spec §3.4)."""

    def __init__(self, min_supported_version_code: int):
        self.min_supported_version_code = min_supported_version_code


async def client_upgrade_required_handler(request: Request, exc: Exception):
    minimum = exc.min_supported_version_code if isinstance(exc, ClientUpgradeRequired) else 0
    return JSONResponse(
        status_code=426,
        content={
            **error_body(request, "Client update required", "client_update_required", None),
            "min_supported_version_code": minimum,
        },
    )
