"""v2 device registration (IMPLEMENTATION_PLAN T6.6, V2_SPEC §4A)."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Iterable, List, Optional

from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError

from ...models import AuthSession, Device, RefreshToken
from .engine import get_db

logger = logging.getLogger("backend.services.queries.devices")


class DeviceRevoked(Exception):
    """The public key belongs to a revoked device; it must not register again."""


class DeviceNotFound(Exception):
    """No device with this id."""


class DeviceStatusConflict(Exception):
    """The status change is not allowed from the device's current status (P-24)."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


# P-24: approve pending -> active, revoke pending/active -> revoked (final, W7). Repeating a
# change is idempotent; any other change conflicts.
_ALLOWED_FROM = {"active": {"pending", "active"}, "revoked": {"pending", "active", "revoked"}}


def register_device(
    *,
    public_key: str,
    model: str,
    android_version: str,
    app_version_code: int,
    username: str,
    sid: str,
) -> Device:
    """Upsert the device by ``public_key`` and bind session ``sid`` to it. A new device is
    ``pending``; a known one keeps its status (``revoked`` raises ``DeviceRevoked``).
    Idempotent: registering again only refreshes the reported fields."""
    for attempt in (1, 2):
        with get_db() as db:
            now = datetime.now(UTC)
            device = (
                db.execute(select(Device).where(Device.public_key == public_key).with_for_update())
                .scalars()
                .first()
            )
            if device is not None and device.status == "revoked":
                raise DeviceRevoked()
            if device is None:
                device = Device(
                    id=uuid.uuid4().hex,
                    public_key=public_key,
                    status="pending",
                    enrolled_at=now,
                )
                db.add(device)
            device.model = model
            device.android_version = android_version
            device.app_version_code = app_version_code
            device.current_username = username
            device.last_seen_at = now
            try:
                db.flush()
            except IntegrityError:
                # Two first registrations of one key raced; the second one updates.
                db.rollback()
                if attempt == 2:
                    raise
                continue
            db.execute(
                update(AuthSession)
                .where(AuthSession.id == sid, AuthSession.revoked_at.is_(None))
                .values(device_id=device.id)
            )
            db.commit()
            db.refresh(device)
            db.expunge(device)
            return device
    raise RuntimeError("unreachable")


def _revoke_device_sessions(db, device_id: str) -> list[str]:
    """Revoke every live session bound to the device and delete its refresh tokens (no
    commit). Sessions of the same workers on other devices are untouched."""
    sids = list(
        db.execute(
            update(AuthSession)
            .where(AuthSession.device_id == device_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
            .returning(AuthSession.id)
        ).scalars()
    )
    if sids:
        db.execute(delete(RefreshToken).where(RefreshToken.session_id.in_(sids)))
    return sids


def revoke_device_sessions(device_id: str) -> list[str]:
    """End every live session on the device ("Log out this device", a worker switch)."""
    with get_db() as db:
        sids = _revoke_device_sessions(db, device_id)
        db.commit()
        return sids


def touch_device(device_id: str, interval: timedelta) -> None:
    """Set ``last_seen_at`` to now unless it was set within ``interval`` (state polls, P-27)."""
    now = datetime.now(UTC)
    with get_db() as db:
        db.execute(
            update(Device)
            .where(
                Device.id == device_id,
                or_(Device.last_seen_at.is_(None), Device.last_seen_at < now - interval),
            )
            .values(last_seen_at=now)
        )
        db.commit()


def set_device_status(device_id: str, status: str) -> tuple[Device, bool, list[str]]:
    """Approve (``active``) or revoke (``revoked``) a device (T8.1, P-24). Returns the device,
    whether its status changed, and the sessions revoked with it (revoking ends every session
    bound to the device, in the same transaction). Raises ``DeviceNotFound`` or
    ``DeviceStatusConflict``."""
    with get_db() as db:
        device = (
            db.execute(select(Device).where(Device.id == device_id).with_for_update())
            .scalars()
            .first()
        )
        if device is None:
            raise DeviceNotFound()
        if device.status not in _ALLOWED_FROM[status]:
            raise DeviceStatusConflict(device.status)
        changed = device.status != status
        device.status = status
        sids = []
        if status == "revoked":
            sids = _revoke_device_sessions(db, device_id)
            device.token_hash = None  # T8.2: a revoked device can no longer fetch updates
        db.commit()
        db.refresh(device)
        db.expunge(device)
        return device, changed, sids


def set_device_label(device_id: str, label: Optional[str]) -> Optional[Device]:
    """Name a device for the console (T8.6). None when the device is unknown."""
    with get_db() as db:
        device = db.get(Device, device_id)
        if device is None:
            return None
        device.label = label
        db.commit()
        db.refresh(device)
        db.expunge(device)
        return device


def enroll_device(
    *, public_key: str, model: str, android_version: str, app_version_code: int
) -> Device:
    """Create or approve the device of ``public_key`` (T8.3): new or ``pending`` → ``active``,
    ``active`` stays. ``revoked`` raises ``DeviceRevoked`` (W7: final). No session is bound."""
    for attempt in (1, 2):
        with get_db() as db:
            now = datetime.now(UTC)
            device = (
                db.execute(select(Device).where(Device.public_key == public_key).with_for_update())
                .scalars()
                .first()
            )
            if device is not None and device.status == "revoked":
                raise DeviceRevoked()
            if device is None:
                device = Device(id=uuid.uuid4().hex, public_key=public_key, enrolled_at=now)
                db.add(device)
            device.status = "active"
            device.model = model
            device.android_version = android_version
            device.app_version_code = app_version_code
            device.last_seen_at = now
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                if attempt == 2:
                    raise
                continue
            db.refresh(device)
            db.expunge(device)
            return device
    raise RuntimeError("unreachable")


def hash_device_token(token: str) -> str:
    """SHA-256 hex of an update token; the server keeps only this (T8.2, P-69)."""
    return hashlib.sha256(token.encode()).hexdigest()


def issue_device_token(device_id: str) -> Optional[str]:
    """A new update token for an ``active`` device, replacing any earlier one (P-69). None for
    a device that is not ``active`` or unknown. The token itself is never stored."""
    with get_db() as db:
        device = (
            db.execute(select(Device).where(Device.id == device_id).with_for_update())
            .scalars()
            .first()
        )
        if device is None or device.status != "active":
            return None
        token = secrets.token_urlsafe(32)
        device.token_hash = hash_device_token(token)
        db.commit()
        return token


def get_device_by_token(token: str) -> Optional[Device]:
    """The ``active`` device holding this update token, or None."""
    with get_db() as db:
        device = (
            db.execute(
                select(Device).where(
                    Device.token_hash == hash_device_token(token), Device.status == "active"
                )
            )
            .scalars()
            .first()
        )
        if device is not None:
            db.expunge(device)
        return device


def set_device_config(device_id: str, config: Optional[dict]) -> Optional[Device]:
    """Replace the device's pushed settings (T8.5). None when the device is unknown."""
    with get_db() as db:
        device = db.get(Device, device_id)
        if device is None:
            return None
        device.config = config
        db.commit()
        db.refresh(device)
        db.expunge(device)
        return device


def list_devices() -> List[Device]:
    with get_db() as db:
        devices = (
            db.execute(select(Device).order_by(Device.last_seen_at.desc().nulls_last()))
            .scalars()
            .all()
        )
        for device in devices:
            db.expunge(device)
        return list(devices)


def device_ids_for_sessions(sids: Iterable[str]) -> set[str]:
    """Devices bound to any of these live (not revoked) sessions."""
    sids = list(sids)
    if not sids:
        return set()
    with get_db() as db:
        rows = db.execute(
            select(AuthSession.device_id).where(
                AuthSession.id.in_(sids),
                AuthSession.revoked_at.is_(None),
                AuthSession.device_id.is_not(None),
            )
        )
        # The query already excludes NULL; the check narrows the type for ty.
        return {device_id for (device_id,) in rows if device_id is not None}


def session_ids_of_device(device_id: str) -> set[str]:
    """Live (not revoked) sessions bound to the device (T8.4b: where commands go)."""
    with get_db() as db:
        rows = db.execute(
            select(AuthSession.id).where(
                AuthSession.device_id == device_id, AuthSession.revoked_at.is_(None)
            )
        )
        return {row[0] for row in rows}


def device_id_of_session(sid: str) -> Optional[str]:
    with get_db() as db:
        return db.execute(
            select(AuthSession.device_id).where(
                AuthSession.id == sid, AuthSession.revoked_at.is_(None)
            )
        ).scalar_one_or_none()


def get_device(device_id: str) -> Optional[Device]:
    with get_db() as db:
        device = db.get(Device, device_id)
        if device is not None:
            db.expunge(device)
        return device


def get_device_by_public_key(public_key: str) -> Optional[Device]:
    with get_db() as db:
        device = db.execute(select(Device).where(Device.public_key == public_key)).scalars().first()
        if device is not None:
            db.expunge(device)
        return device


def bind_session_to_device(sid: str, device_id: str, username: str) -> bool:
    """Bind a fresh session to its device. False when the device was revoked meanwhile."""
    with get_db() as db:
        device = (
            db.execute(select(Device).where(Device.id == device_id).with_for_update())
            .scalars()
            .first()
        )
        if device is None or device.status == "revoked":
            return False
        device.current_username = username
        device.last_seen_at = datetime.now(UTC)
        db.execute(update(AuthSession).where(AuthSession.id == sid).values(device_id=device_id))
        db.commit()
        return True
