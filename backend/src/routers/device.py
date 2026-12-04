"""v2 device registration (IMPLEMENTATION_PLAN T6.6). Not gated by ``X-Client-Version``: the
body reports the app version, and an outdated app must still be identifiable."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, Request

from ..models import (
    DeviceAckRequest,
    DeviceAckResponse,
    DeviceConfigResponse,
    DeviceEnrollRequest,
    DeviceEnrollResponse,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceStateRequest,
    DeviceStateResponse,
)
from ..services import device_assignment_service, device_config_service, device_service
from ..services.auth_service import Principal, get_current_principal
from .v2 import GATE_RESPONSES, require_client_version

router = APIRouter(prefix="/v2/device", tags=["v2 · device"])


@router.post(
    "/register",
    response_model=DeviceRegisterResponse,
    summary="Register this device",
    description=(
        "Operator access token required. Registers the device by its Keystore public key "
        "(new devices are `pending`) and binds the caller's session to it. Idempotent: call "
        "it after every login. `signature` signs the token's `sid` claim."
    ),
    responses={
        400: {"description": "Invalid public key or signature"},
        401: {"description": "Invalid bearer token"},
        403: {"description": "Device revoked (the calling session is revoked too)"},
    },
)
async def register_device(
    body: DeviceRegisterRequest,
    principal: Principal = Depends(get_current_principal),
):
    return await device_service.register(body, principal.user.username or "", principal.sid)


@router.post(
    "/state",
    response_model=DeviceStateResponse,
    summary="Poll this device's state",
    description=(
        "No user token: signed with the registered device key (T8.4a). The login screen calls "
        "it every 5 s while in the foreground, at most once per 2 s. Returns a worker switch by "
        "the admin once (`direct`: with the new session's tokens, bound to this device), and "
        "why the device was last logged out by the admin, once."
    ),
    dependencies=[Depends(require_client_version)],
    responses={
        **GATE_RESPONSES,
        400: {
            "description": (
                "X-Client-Version missing, bad signature, nonce reused or more than 5 minutes "
                "off the server's time"
            )
        },
        403: {"description": "Device not registered, or revoked"},
        429: {"description": "Polling faster than once per 2 s"},
        503: {"description": "Redis unavailable"},
    },
)
async def device_state(body: DeviceStateRequest, request: Request):
    return await device_assignment_service.state(
        body, request.client.host if request.client else None
    )


@router.get(
    "/config",
    response_model=DeviceConfigResponse,
    summary="This device's pushed settings",
    description=(
        "No user token: the device's update token in `X-Device-Token` (T8.2), always required. "
        "The settings the console set for this device (T8.5); a null key is not pushed and the "
        "app keeps its own value. Fetch it when `config_version` in the register or state "
        "answer differs from the applied one. Apply a new `server_profile` only after its "
        "primary (or fallback) answers `GET /v2/meta`."
    ),
    dependencies=[Depends(require_client_version)],
    responses={
        **GATE_RESPONSES,
        401: {"description": "`device_token_required`: no valid update token"},
    },
)
async def device_config(
    x_device_token: Optional[str] = Header(
        None, alias="X-Device-Token", max_length=256, description="The device's update token."
    ),
):
    return await device_config_service.for_token(x_device_token)


@router.post(
    "/ack",
    response_model=DeviceAckResponse,
    summary="Report how a command ended",
    description=(
        "No user token: signed with the registered device key over "
        "`oc-device:ack:<device_id>:<command_id>:<nonce>` (T8.4b). Removes the command, so it "
        "is not delivered again. `acknowledged: false` when it was gone already."
    ),
    dependencies=[Depends(require_client_version)],
    responses={
        **GATE_RESPONSES,
        400: {"description": "Bad signature, nonce reused or more than 5 minutes off"},
        403: {"description": "Device not registered, or revoked"},
        503: {"description": "Redis unavailable"},
    },
)
async def device_ack(body: DeviceAckRequest):
    return await device_assignment_service.acknowledge(body)


@router.post(
    "/enroll",
    response_model=DeviceEnrollResponse,
    summary="Enroll this device with a code from the console",
    description=(
        "No user token (T8.3). `code` from the console's QR (`oc-enroll:1:<address>:<code>`) or "
        "typed; `signature` over `oc-device:enroll:<code>` with the Keystore key. Consumes the "
        "code and makes the device `active` (new, or `pending` before); answers the device, its "
        "update token (keep it as from register) and its config (apply it as from "
        "`GET /v2/device/config`). Then log in as usual."
    ),
    dependencies=[Depends(require_client_version)],
    responses={
        **GATE_RESPONSES,
        400: {"description": "Bad key or signature"},
        403: {"description": "`device_revoked`: this key is revoked; reinstall the app"},
        404: {"description": "`enrollment_code_invalid`: unknown, used or expired"},
        429: {"description": "`too_many_enrollments`: more than 10 tries a minute"},
        503: {"description": "Redis unavailable"},
    },
)
async def enroll_device(body: DeviceEnrollRequest, request: Request):
    return await device_assignment_service.enroll(
        body, request.client.host if request.client else None
    )
