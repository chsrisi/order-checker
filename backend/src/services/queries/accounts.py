"""Console accounts and the audit log (T11.3, DEV_SCOPE_DELTA DQ2-DQ4, DQ13; P-50, P-51)."""

from datetime import datetime
from typing import Any

from sqlalchemy import select

from ...models import AuditLog, User
from ...permissions import Perm, roles_with
from .engine import get_db


def list_console_accounts() -> list[User]:
    """Every account that can log in to the console (admins and devs), by name."""
    with get_db() as db:
        return list(
            db.execute(
                select(User)
                .filter(User.scope.in_(roles_with(Perm.CONSOLE)))
                .order_by(User.username)
            )
            .scalars()
            .all()
        )


def record_audit(
    actor: str,
    action: str,
    *,
    target: str | None = None,
    inputs: dict[str, Any] | None = None,
    ok: bool = True,
    result: str | None = None,
) -> AuditLog:
    """One row; the caller keeps secrets out of ``inputs`` and ``result``."""
    with get_db() as db:
        row = AuditLog(
            actor=actor, action=action, target=target, inputs=inputs, ok=ok, result=result
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row


def list_audit(before_id: int | None = None, limit: int = 50) -> list[AuditLog]:
    """Newest first; ``before_id`` pages back (the smallest id of the previous page)."""
    with get_db() as db:
        query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
        if before_id is not None:
            query = query.filter(AuditLog.id < before_id)
        return list(db.execute(query).scalars().all())


def audit_since(at: datetime) -> list[AuditLog]:
    with get_db() as db:
        return list(
            db.execute(select(AuditLog).filter(AuditLog.at >= at).order_by(AuditLog.id))
            .scalars()
            .all()
        )
