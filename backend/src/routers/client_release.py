"""OTA update endpoints for the v2 operator app (IMPLEMENTATION_PLAN T6.5, V2_DELTA Q5, D1).

No user login on purpose: the updater must keep working without one (a release with broken
login must still be replaceable over the air, V2_SPEC §11.2). Since T8.2 an approved device sends
its update token (``X-Device-Token``); ``CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN`` decides whether a
request without a valid one is still served (P-70). The token is checked in PostgreSQL only, so
Redis being down never blocks an update. Not gated by ``X-Client-Version``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Path
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import config
from ..exceptions import DomainException
from ..models import Device
from ..services import client_releases, queries

logger = logging.getLogger("backend.routers.client_release")

# An unknown token while access is still public is logged at most once an hour per token, so a
# device with a stale token does not fill the log every 15 minutes.
_UNKNOWN_TOKEN_LOG_SECONDS = 3600
_unknown_token_logged: dict[str, float] = {}


async def update_access(
    x_device_token: Optional[str] = Header(
        None,
        alias="X-Device-Token",
        max_length=256,
        description=(
            "The device's update token (from `/v2/device/register` or `/v2/device/state`). "
            "Required when the server sets `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN`."
        ),
    ),
) -> Optional[Device]:
    """The device behind ``X-Device-Token``, or None. Refuses only when the setting is on."""
    device = None
    if x_device_token:
        device = await asyncio.to_thread(queries.get_device_by_token, x_device_token)
    if device is None and config.CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN:
        raise DomainException(
            status_code=401, detail="Device update token required", code="device_token_required"
        )
    if device is None and x_device_token:
        key = queries.hash_device_token(x_device_token)[:16]
        now = time.monotonic()
        if now - _unknown_token_logged.get(key, -_UNKNOWN_TOKEN_LOG_SECONDS) >= (
            _UNKNOWN_TOKEN_LOG_SECONDS
        ):
            _unknown_token_logged[key] = now
            logger.warning(
                "client_update_unknown_token",
                extra={"event": "client_update.unknown_token", "token_hash_prefix": key[:8]},
            )
    return device


router = APIRouter(prefix="/v2/client", tags=["v2 · client release"])

TOKEN_RESPONSES = {
    401: {
        "description": "`device_token_required`: no valid `X-Device-Token` while the server "
        "requires one"
    }
}

APK_MEDIA_TYPE = "application/vnd.android.package-archive"


class ClientReleaseResponse(BaseModel):
    version_code: int = Field(description="Android versionCode of the newest published APK.")
    version_name: str
    apk_url: str = Field(
        description="Path of the APK on this server; resolve it against the address used."
    )
    sha256: str = Field(description="Hex SHA-256 of the APK; verify before installing.")
    size_bytes: Optional[int] = None
    min_supported_version_code: Optional[int] = Field(
        None, description="Older apps get 426 on every gated /v2 call and must update."
    )
    notes: Optional[str] = None
    published_at: Optional[str] = None


@router.get(
    "/latest",
    response_model=ClientReleaseResponse,
    summary="Newest operator-app release",
    description=(
        "No user login. Metadata of the newest published APK, written by "
        "`scripts.publish_client_release`. 404 while nothing is published. Send "
        "`X-Device-Token` when the device has one (T8.2)."
    ),
    responses={404: {"description": "No release published"}, **TOKEN_RESPONSES},
)
def latest_release(_device: Optional[Device] = Depends(update_access)) -> ClientReleaseResponse:
    release = client_releases.latest()
    if not release:
        raise HTTPException(status_code=404, detail="No client release published")
    return ClientReleaseResponse(
        version_code=release["version_code"],
        version_name=str(release.get("version_name", "")),
        apk_url=f"/v2/client/apk/{release['version_code']}",
        sha256=str(release.get("sha256", "")),
        size_bytes=release.get("size_bytes"),
        min_supported_version_code=release.get("min_supported_version_code"),
        notes=release.get("notes"),
        published_at=release.get("published_at"),
    )


@router.get(
    "/apk/{version_code}",
    summary="Download an operator-app APK",
    description="No user login. The published APK with this versionCode. Send "
    "`X-Device-Token` when the device has one (T8.2).",
    response_class=FileResponse,
    responses={
        200: {"content": {APK_MEDIA_TYPE: {}}, "description": "The APK file"},
        404: {"description": "No APK with this versionCode"},
        **TOKEN_RESPONSES,
    },
)
def download_apk(
    version_code: int = Path(..., ge=1),
    device: Optional[Device] = Depends(update_access),
):
    # An int path parameter cannot traverse directories.
    path = client_releases.releases_dir() / client_releases.apk_name(version_code)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="APK not found")
    logger.info(
        "client_apk_download",
        extra={
            "event": "client_update.download",
            "version_code": version_code,
            "device_id": device.id if device else None,
        },
    )
    return FileResponse(path, media_type=APK_MEDIA_TYPE, filename=path.name)
