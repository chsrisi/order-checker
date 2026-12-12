"""Operator-client contract v2 under ``/v2`` (V2-5, V2_DELTA D1, IMPLEMENTATION_PLAN T6.3).

The v2 surface mirrors the operations the v1 operator client calls, minus registration and
JWKS (P-11, Q11), plus ``/v2/meta``. Each operation is registered here one by one, **reusing
the v1 endpoint function and its OpenAPI metadata**, so the two contracts share handlers and
services (routers stay thin) and cannot drift apart by accident. Picks differ (``order_picks``). Whole routers are not
re-included because they also hold admin operations.

Every gated operation requires ``X-Client-Version`` (the app's integer ``versionCode``):
missing or malformed → 400; below the published ``min_supported_version_code`` → 426, so the
app shows its update screen (P-10). ``/v2/meta`` and the OTA/device-registration endpoints are
exempt: a client that is too old must still find its update.
"""

from __future__ import annotations

from enum import Enum

from fastapi import APIRouter, Depends, FastAPI, Header, Request
from fastapi.routing import APIRoute

from ...dependencies import require_operator
from ...services import client_releases

V2_PREFIX = "/v2"

# (method, v1 path) mirrored at /v2<path>, gated by the client version.
MIRRORED_OPERATIONS: list[tuple[str, str]] = [
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
    ("POST", "/auth/ws-token"),
    ("POST", "/outbound"),
    ("GET", "/orders"),
    ("POST", "/orders/acquire"),
    ("GET", "/shopee/orders"),  # old names (T18.3)
    ("POST", "/shopee/orders/acquire"),
    ("GET", "/items/find"),
    ("POST", "/stocks/update"),
]

# Mirrored, but closed to admin accounts: order work (V2_PICKING_DELTA Q69, Q75). Picks are not
# mirrored at all, see order_picks.py.
OPERATOR_ONLY: set[tuple[str, str]] = {
    ("POST", "/outbound"),
    ("POST", "/orders/acquire"),
    ("POST", "/shopee/orders/acquire"),
}

# Mirrored without the version gate.
UNGATED_OPERATIONS: list[tuple[str, str]] = [("GET", "/meta")]

GATE_RESPONSES = {
    400: {"description": "Missing or malformed X-Client-Version header"},
    426: {
        "description": (
            "Client update required: `{detail, min_supported_version_code}`; the app must "
            "update before it can continue"
        )
    },
}


def require_client_version(
    request: Request,
    x_client_version: str | None = Header(
        None,
        alias="X-Client-Version",
        description="Required. The app's integer versionCode.",
    ),
) -> int:
    version = client_releases.check_client_version(x_client_version)
    # Read by get_current_principal to touch the session's device (T6.6).
    request.state.client_version = version
    return version


def v2_tag(tag: str | Enum) -> str:
    return f"v2 · {tag}"


def _find_route(app_routes, method: str, path: str) -> APIRoute:
    for route in app_routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            return route
    raise LookupError(f"v1 operation {method} {path} not found; cannot mirror it under /v2")


def build_v2_router(app_routes) -> APIRouter:
    """Build the /v2 router from the v1 routes (each ``route.path`` includes its prefix)."""
    router = APIRouter(prefix=V2_PREFIX)
    for operations, gated in ((MIRRORED_OPERATIONS, True), (UNGATED_OPERATIONS, False)):
        for method, path in operations:
            src = _find_route(app_routes, method, path)
            responses = dict(src.responses)
            if gated:
                responses = {**GATE_RESPONSES, **responses}
            dependencies = [Depends(require_client_version)] if gated else []
            if (method, path) in OPERATOR_ONLY:
                dependencies.append(Depends(require_operator))
                responses[403] = {"description": "Admin accounts cannot work on orders"}
            router.add_api_route(
                path,
                src.endpoint,
                methods=[method],
                response_model=src.response_model,
                status_code=src.status_code,
                summary=src.summary,
                description=src.description,
                responses=responses,
                tags=[v2_tag(t) for t in (src.tags or ["v2"])],
                dependencies=dependencies,
                operation_id=None,
                name=f"v2_{src.name}",
                deprecated=src.deprecated,
            )
    return router


def include_v2(app: FastAPI, source_routers: list[APIRouter]) -> None:
    """Mount /v2, built from the v1 routers (FastAPI ≥ 0.139 keeps included routers wrapped,
    so the source routes are looked up there rather than in ``app.routes``)."""
    routes = [route for router in source_routers for route in router.routes]
    app.include_router(build_v2_router(routes))
