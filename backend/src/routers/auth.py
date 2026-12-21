import logging

from fastapi import APIRouter, Depends, HTTPException, Request

from ..exceptions import CodedHTTPException
from ..models import (
    HandoffAvailability,
    HandoffResponse,
    MessageResponse,
    RefreshTokenRequest,
    Token,
    UserAuth,
    WebSocketTicketResponse,
)
from ..services import auth_service, handoff_service
from ..permissions import Perm
from ..services.auth_service import Principal, get_current_principal, get_current_user
from ..services.managers import ticket_mgr

logger = logging.getLogger("backend.routers.auth")

router = APIRouter(prefix="/auth", tags=["authentication"])
# Served only under /v2 (routers/v2, P-299): the operator login left the root with v1.
v2_source = APIRouter(prefix="/auth", tags=["authentication"])


def _client_info(request: Request) -> dict:
    """Recorded on the session at login (``auth.sessions.ip_address/agent``)."""
    return {
        "ip_address": request.client.host if request.client else None,
        "agent": request.headers.get("user-agent"),
    }


@v2_source.post(
    "/login",
    response_model=Token,
    summary="Log in an operator",
    description="Authenticates any existing account for the operator application.",
    responses={
        401: {"description": "Invalid credentials"},
        429: {"description": "Too many failed attempts for this username; retry later"},
    },
)
async def login_client(auth: UserAuth, request: Request):
    return await auth_service.login_throttled(auth.username, auth.password, **_client_info(request))


@router.post(
    "/admin",
    response_model=Token,
    summary="Log in an administrator",
    description="Authenticates credentials only when the account has the admin scope.",
    responses={
        401: {"description": "Invalid credentials or non-admin account"},
        429: {"description": "Too many failed attempts for this username; retry later"},
    },
)
async def login_admin(auth: UserAuth, request: Request):
    return await auth_service.login_throttled(
        auth.username, auth.password, required_permission=Perm.CONSOLE, **_client_info(request)
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Log out",
    description=(
        "Ends the refresh token's session: its access and refresh tokens stop working at once "
        "and its WebSocket connections are closed."
    ),
    responses={400: {"description": "Malformed refresh token"}},
)
async def logout(body: RefreshTokenRequest):
    return await auth_service.logout_user(body.refresh_token)


@router.post(
    "/ws-token",
    response_model=WebSocketTicketResponse,
    summary="Create a WebSocket ticket",
    description="Returns a one-use ticket that expires after configured TTL.",
    responses={
        401: {"description": "Invalid bearer token"},
        503: {"description": "Redis unavailable"},
    },
)
async def create_ws_token(
    principal: Principal = Depends(get_current_principal),
):
    ttl = ticket_mgr.default_ttl
    try:
        ticket = await ticket_mgr.generate_ticket(
            principal.user.username, ttl_seconds=ttl, sid=principal.sid
        )
    except RuntimeError as exc:
        raise CodedHTTPException(
            status_code=503,
            detail="WebSocket ticket service unavailable",
            code="ws_ticket_unavailable",
        ) from exc
    return {"token": ticket, "expires_in": ttl}


@router.get(
    "/handoff",
    response_model=HandoffAvailability,
    summary="Can this account open routers?",
    description=(
        'Whether the console offers "Open routers": the account has a routers permission '
        "and routers' console URL is configured (T24.2)."
    ),
    responses={401: {"description": "Invalid bearer token"}},
)
def handoff_available(user=Depends(get_current_user)):
    return {"available": handoff_service.available(user)}


@router.post(
    "/handoff",
    response_model=HandoffResponse,
    summary="Get a one-time code for routers",
    description=(
        "Returns a single-use code (60 s) bound to this session, for routers' sign-in page. "
        "Routers redeems it through order-checker's internal app (T24.2, UNIFIED_LOGIN_SPEC §5)."
    ),
    responses={
        401: {"description": "Invalid bearer token"},
        403: {"description": "The account has no routers permission"},
        429: {"description": "More than 5 codes in a minute"},
        503: {"description": "Routers not configured, or Redis unavailable"},
    },
)
async def create_handoff(principal: Principal = Depends(get_current_principal)):
    return await handoff_service.issue(principal.user, principal.sid)


@router.post(
    "/refresh",
    response_model=Token,
    summary="Rotate a refresh token",
    description="Consumes a stored refresh token and returns a replacement token pair.",
    responses={401: {"description": "Invalid, expired, revoked, or already consumed token"}},
)
def refresh(body: RefreshTokenRequest):
    return auth_service.refresh_tokens(body.refresh_token)
