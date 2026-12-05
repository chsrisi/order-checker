"""QR enrollment (IMPLEMENTATION_PLAN T8.3, V2_DEVICE_CONTROL_DELTA DC3–DC5, DC12, P-78).

An admin creates a one-time code; the console shows it as a QR (``oc-enroll:1:<address>:<code>``)
and as text to type. The device sends the code with its public key, signed over
``oc-device:enroll:<code>``; the server consumes the code and makes the device ``active`` (an
admin started it, DC4), and answers the device, its update token and its config. The QR carries
no secret but the code; the service token comes with the config (DC3).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from .. import config
from ..exceptions import DomainException
from ..models import (
    AdminEnrollmentCode,
    DeviceEnrollRequest,
    DeviceEnrollResponse,
    DeviceResponse,
)
from . import device_audit, device_config_service, queries
from .device_service import verify_signature
from .managers.device_enroll_manager import device_enroll_mgr as mgr, normalize

logger = logging.getLogger("backend.services.device_enroll_service")


def qr_text(address: str, code: str) -> str:
    return f"oc-enroll:1:{address.rstrip('/')}:{code}"


async def create_code(admin: str) -> AdminEnrollmentCode:
    address = (config.DEVICE_ENROLL_ADDRESS or "").strip()
    if not address:
        raise DomainException(
            status_code=409,
            detail="DEVICE_ENROLL_ADDRESS is not set on the server",
            code="enrollment_not_configured",
        )
    code, expires_at = await mgr.create(admin)
    logger.info(
        "device_enroll_code_created",
        extra={"event": "device.enroll.code", "admin": admin},
    )
    return AdminEnrollmentCode(
        code=code,
        qr_text=qr_text(address, code),
        address=address.rstrip("/"),
        expires_at=datetime.fromtimestamp(expires_at, UTC),
    )


def _invalid() -> DomainException:
    return DomainException(
        status_code=404, detail="Enrollment code unknown or expired", code="enrollment_code_invalid"
    )


async def enroll(body: DeviceEnrollRequest, ip: str | None) -> tuple[DeviceEnrollResponse, str]:
    """Returns the answer and the admin who created the code."""
    if not await mgr.allow_attempt(ip or "unknown"):
        raise DomainException(
            status_code=429, detail="Too many enrollment attempts", code="too_many_enrollments"
        )
    # The key is proven over the code as sent; the code is then read normalized.
    await asyncio.to_thread(
        verify_signature, body.public_key, body.signature, f"oc-device:enroll:{body.code}"
    )
    code = normalize(body.code)
    if await mgr.peek(code) is None:
        raise _invalid()
    existing = await asyncio.to_thread(queries.get_device_by_public_key, body.public_key)
    if existing is not None and existing.status == "revoked":
        # W7: final. The code stays usable for a fresh install.
        raise DomainException(status_code=403, detail="Device revoked", code="device_revoked")
    data = await mgr.consume(code)
    if data is None:  # used by a racing request
        raise _invalid()
    try:
        device = await asyncio.to_thread(
            queries.enroll_device,
            public_key=body.public_key,
            model=body.model,
            android_version=body.android_version,
            app_version_code=body.app_version_code,
        )
    except queries.DeviceRevoked:
        raise DomainException(status_code=403, detail="Device revoked", code="device_revoked")
    token = await asyncio.to_thread(queries.issue_device_token, device.id)
    device = await asyncio.to_thread(queries.get_device, device.id)
    assert device is not None and token is not None
    admin = data["admin"]
    logger.info(
        "device_enrolled",
        extra={
            "event": "device.enrolled",
            "admin": admin,
            "device_id": device.id,
            "was": existing.status if existing else None,
        },
    )
    await device_audit.record(
        admin,
        "device.enroll",
        device.id,
        {"model": body.model, "was": existing.status if existing else None},
    )
    return (
        DeviceEnrollResponse(
            device=DeviceResponse.model_validate(device),
            device_token=token,
            config=device_config_service.answer(device),
        ),
        admin,
    )
