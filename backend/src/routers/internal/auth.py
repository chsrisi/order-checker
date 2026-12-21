"""Routers' backend redeems handoff codes and checks sessions here (IMPLEMENTATION_PLAN T24.3,
UNIFIED_LOGIN_SPEC §5). Served only by the internal app (port 8001, ``oc-internal``), never by
``src.main:app``: the tunnel and the LAN reach the main app, not this one (spec F1)."""

from typing import Any

from fastapi import APIRouter, Depends

from ...models import (
    HandoffRedeemRequest,
    HandoffRedeemResponse,
    IntrospectRequest,
    IntrospectResponse,
)
from ...services import handoff_service
from ...services.service_key_service import (
    SCOPE_HANDOFF_REDEEM,
    SCOPE_INTROSPECT,
    ServiceCaller,
    require_service_scope,
)

router = APIRouter(prefix="/internal/auth", tags=["internal"])

_KEY_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Invalid service key (any reason): `invalid_service_key`"},
    429: {"description": "Too many failed attempts; `Retry-After`"},
    503: {"description": "Redis unavailable: `service_auth_unavailable`"},
}


@router.post(
    "/handoff/redeem",
    response_model=HandoffRedeemResponse,
    summary="Redeem a handoff code",
    description=(
        "Takes a one-time code from `POST /auth/handoff` once. Answers the user, the session "
        "and the routers role if the code was made for this key's audience and the session and "
        "permission still hold; otherwise 400 `invalid_code`."
    ),
    responses={400: {"description": "Invalid or expired code: `invalid_code`"}, **_KEY_ERRORS},
)
async def redeem(
    body: HandoffRedeemRequest,
    caller: ServiceCaller = Depends(require_service_scope(SCOPE_HANDOFF_REDEEM)),
):
    return await handoff_service.redeem(body.code, caller)


@router.post(
    "/introspect",
    response_model=IntrospectResponse,
    summary="Is this session still live?",
    description=(
        "`{active: true, routers_role}` while the session is live and its user still has a "
        "routers permission; `{active: false, routers_role: null}` for every other case. Read "
        "only: never counts as activity."
    ),
    responses=_KEY_ERRORS,
)
async def introspect(
    body: IntrospectRequest,
    caller: ServiceCaller = Depends(require_service_scope(SCOPE_INTROSPECT)),
):
    return await handoff_service.introspect(body.sid, body.sub)
