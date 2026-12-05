"""Device commands (IMPLEMENTATION_PLAN T8.4b, V2_DEVICE_CONTROL_DELTA DC6/DC7/DC11, P-77).

An admin asks a device to ``update_now`` or ``refresh_config``. The command waits in Redis
until the device acknowledges it. Delivery: a ``device_command`` frame to the device's own v2
sockets (logged in), and the ``commands`` list of every state poll (login screen). A socket that
connects later gets the waiting commands too. The device ignores ids it already handled.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime

from fastapi.encoders import jsonable_encoder

from ..exceptions import DomainException
from ..models import (
    AdminDeviceCommand,
    AdminDeviceLastCommand,
    DeviceAckRequest,
    DeviceAckResponse,
    DeviceCommand,
    WSMessageType,
)
from . import device_audit, queries
from .device_service import verify_signature
from .managers import conn_mgr
from .managers import device_assignment_manager as store
from .managers.device_assignment_manager import device_assignment_mgr as assignments
from .managers.device_command_manager import Command, device_command_mgr as mgr

logger = logging.getLogger("backend.services.device_command_service")


def _for_device(c: Command) -> DeviceCommand:
    return DeviceCommand(id=c.id, kind=c.kind)  # ty: ignore[invalid-argument-type]  # a CHECK constraint limits the column to the Literal


def admin_view(c: Command) -> AdminDeviceCommand:
    return AdminDeviceCommand(
        id=c.id,
        kind=c.kind,  # ty: ignore[invalid-argument-type]  # a CHECK constraint limits the column to the Literal
        admin=c.admin,
        created_at=datetime.fromtimestamp(c.created_at, UTC),
        expires_at=datetime.fromtimestamp(c.expires_at, UTC),
    )


def last_view(raw: dict) -> AdminDeviceLastCommand:
    return AdminDeviceLastCommand.model_validate(
        {**raw, "at": datetime.fromtimestamp(raw["at"], UTC)}
    )


async def deliver(device_id: str, sid: str | None = None) -> int:
    """Send the waiting commands to the device's live v2 sockets (only ``sid``'s when given).
    Best effort: the state poll and the next connect deliver them too."""
    try:
        commands = await mgr.pending(device_id)
        if not commands:
            return 0
        sids = {sid} if sid else await asyncio.to_thread(queries.session_ids_of_device, device_id)
        data = jsonable_encoder([_for_device(c) for c in commands])
        return await conn_mgr.send_to_sessions(WSMessageType.DEVICE_COMMAND, sids, data)
    except Exception:
        logger.exception("device_command_delivery_failed")
        return 0


async def pending_for_device(device_id: str) -> list[DeviceCommand]:
    return [_for_device(c) for c in await mgr.pending(device_id)]


async def create(device_id: str, kind: str, admin: str, device_status: str) -> Command:
    if device_status == "revoked":
        raise DomainException(status_code=409, detail="Device is revoked", code="device_is_revoked")
    command, old = await mgr.put(device_id, kind, admin)
    if old is not None:
        logger.info(
            "device_command_replaced",
            extra={"event": "device.command.replaced", "device_id": device_id, "kind": kind},
        )
    logger.info(
        "device_command_created",
        extra={
            "event": "device.command.created",
            "device_id": device_id,
            "kind": kind,
            "admin": admin,
            "command_id": command.id,
        },
    )
    await device_audit.record(admin, "device.command", device_id, {"kind": kind})
    await deliver(device_id)
    return command


async def cancel(device_id: str, kind: str, admin: str) -> bool:
    dropped = await mgr.take(device_id, kind)
    if dropped is None:
        return False
    await mgr.set_last(dropped, "cancelled")
    await device_audit.record(admin, "device.command_cancel", device_id, {"kind": kind})
    return True


async def ack(body: DeviceAckRequest) -> tuple[DeviceAckResponse, bool]:
    """Returns the answer and whether something changed (the caller announces it)."""
    device = await asyncio.to_thread(queries.get_device, body.device_id)
    if device is None:
        raise DomainException(
            status_code=403, detail="Device not registered", code="device_not_registered"
        )
    await asyncio.to_thread(
        verify_signature,
        device.public_key,
        body.signature,
        f"oc-device:ack:{body.device_id}:{body.command_id}:{body.nonce}",
    )
    if abs(time.time() - int(body.nonce.split("-", 1)[0])) > store.NONCE_WINDOW_SECONDS:
        raise DomainException(status_code=400, detail="Nonce out of time", code="clock_off")
    if not await assignments.claim_nonce(device.id, body.nonce):
        raise DomainException(status_code=400, detail="Nonce already used", code="nonce_used")
    if device.status == "revoked":
        raise DomainException(status_code=403, detail="Device revoked", code="device_revoked")
    command = await mgr.take_by_id(device.id, body.command_id)
    if command is None:
        return DeviceAckResponse(acknowledged=False), False
    await mgr.set_last(command, body.result, body.detail)
    logger.info(
        "device_command_acknowledged",
        extra={
            "event": "device.command.acknowledged",
            "device_id": device.id,
            "kind": command.kind,
            "result": body.result,
            "detail": body.detail,
        },
    )
    await device_audit.record(
        f"device:{device.id}",
        "device.command_ack",
        device.id,
        {"kind": command.kind, "admin": command.admin},
        ok=body.result == "done",
        result=body.detail,
    )
    return DeviceAckResponse(acknowledged=True), True
