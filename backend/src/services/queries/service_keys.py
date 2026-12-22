"""Sister-service keys (T24.1, UNIFIED_LOGIN_SPEC F3, P-332). Hashing and parsing live in
``services/service_key_service.py``; these functions only store and read rows."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update

from ...models import ServiceKey
from .engine import get_db

# P-332: ``last_used_at`` is written at most once a minute per key.
LAST_USED_INTERVAL = timedelta(seconds=60)


def add_service_key(
    key_id: str, name: str, secret_hash: str, audience: str, scopes: list[str]
) -> ServiceKey:
    with get_db() as db:
        row = ServiceKey(
            id=key_id,
            name=name,
            secret_hash=secret_hash,
            audience=audience,
            scopes=list(scopes),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row


def get_service_key(key_id: str) -> ServiceKey | None:
    with get_db() as db:
        return db.get(ServiceKey, key_id)


def list_service_keys() -> list[ServiceKey]:
    with get_db() as db:
        return list(
            db.execute(select(ServiceKey).order_by(ServiceKey.name, ServiceKey.created_at))
            .scalars()
            .all()
        )


def revoke_service_key(key_id: str) -> bool:
    """``True`` if a live key was revoked now; ``False`` if unknown or already revoked."""
    with get_db() as db:
        result = db.execute(
            update(ServiceKey)
            .where(ServiceKey.id == key_id, ServiceKey.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        db.commit()
        return (getattr(result, "rowcount", 0) or 0) > 0


def touch_service_key(key_id: str, now: datetime | None = None) -> None:
    """Record a use, at most once per ``LAST_USED_INTERVAL`` (one conditional UPDATE)."""
    now = now or datetime.now(UTC)
    with get_db() as db:
        db.execute(
            update(ServiceKey)
            .where(
                ServiceKey.id == key_id,
                or_(
                    ServiceKey.last_used_at.is_(None),
                    ServiceKey.last_used_at < now - LAST_USED_INTERVAL,
                ),
            )
            .values(last_used_at=now)
        )
        db.commit()
