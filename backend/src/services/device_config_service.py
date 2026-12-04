"""Per-device config (IMPLEMENTATION_PLAN T8.5, V2_DEVICE_CONTROL_DELTA DC8, P-73–P-75).

The console sets a few keys per device; the app fetches them with its update token and applies
them. Only keys that are set are pushed; the app keeps its own value for the rest. The Cloudflare
service token is never stored per device: it comes from the server's settings and is added to a
pushed server profile at answer time (P-74).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging

from .. import config
from ..exceptions import DomainException
from ..models import (
    Device,
    DeviceConfigResponse,
    DeviceConfigSettings,
    DeviceServerProfile,
)
from . import queries

logger = logging.getLogger("backend.services.device_config_service")


def settings_of(device: Device) -> DeviceConfigSettings:
    return DeviceConfigSettings.model_validate(device.config or {})


def answer(device: Device) -> DeviceConfigResponse:
    """The device's config as the app receives it, with its version (P-75)."""
    settings = settings_of(device)
    profile = None
    if settings.server_profile is not None:
        profile = DeviceServerProfile(
            **settings.server_profile.model_dump(),
            access_client_id=config.DEVICE_ACCESS_CLIENT_ID or None,
            access_client_secret=config.DEVICE_ACCESS_CLIENT_SECRET or None,
        )
    body = {
        "label": device.label,
        "server_profile": profile.model_dump() if profile else None,
        "scan_input": settings.scan_input,
        "scan_suffix": settings.scan_suffix,
    }
    # Keys added after T8.5 join the hash only once set, so adding one doesn't change every
    # device's version at once (P-75).
    if settings.warehouse_map is not None:
        body["warehouse_map"] = settings.warehouse_map
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return DeviceConfigResponse(version=hashlib.sha256(canonical.encode()).hexdigest()[:12], **body)


def version(device: Device) -> str:
    return answer(device).version


async def for_token(token: str | None) -> DeviceConfigResponse:
    """``GET /v2/device/config``: the config of the active device holding ``token``. Always
    needs the token, whatever ``CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN`` says (it may carry the
    service token)."""
    device = await asyncio.to_thread(queries.get_device_by_token, token) if token else None
    if device is None:
        raise DomainException(
            status_code=401, detail="Device update token required", code="device_token_required"
        )
    return answer(device)


async def set_settings(device_id: str, settings: DeviceConfigSettings, admin: str) -> Device:
    stored = settings.model_dump(exclude_none=True) or None
    device = await asyncio.to_thread(queries.set_device_config, device_id, stored)
    if device is None:
        raise DomainException(status_code=404, detail="Device not found", code="device_not_found")
    logger.info(
        "device_config_set",
        extra={
            "event": "device.config.set",
            "admin": admin,
            "device_id": device_id,
            "keys": sorted((stored or {}).keys()),
        },
    )
    return device
