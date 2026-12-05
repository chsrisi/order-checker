"""Console accounts: the dev role and admin accounts (T11.3, DEV_SCOPE_DELTA DQ2-DQ4, DQ13;
P-50, P-51, P-55).

One set of functions for the console (``/admin/dev/accounts``) and the server script
(``scripts.create_account``): both leave the same audit rows, with actor ``cli`` for the script.
A dev account is only ever created by the script (DQ2). Through the console a dev creates,
resets and removes **admin** accounts; devs are never targets there.
"""

import asyncio
import logging
import re

from sqlalchemy.exc import IntegrityError

from ..config import get_config_value
from ..exceptions import DomainException
from ..models import User
from . import queries
from .auth_service import get_password_hash
from .managers import conn_mgr

logger = logging.getLogger("backend.services.accounts")

CLI_ACTOR = "cli"
USERNAME = re.compile(r"^[a-zA-Z0-9_]{1,64}$")
MIN_PASSWORD = 12
CREATABLE_ROLES = ("admin", "dev")


def seeded_admin() -> str:
    """The startup seed's admin (``ADMIN_USERNAME``): it can be reset, not removed."""
    return get_config_value("ADMIN_USERNAME", "admin") or "admin"


def check_new_credentials(username: str, password: str) -> None:
    if not USERNAME.match(username):
        raise DomainException(
            status_code=422,
            detail="Username can only contain letters, digits and underscores (1-64)",
            code="invalid_username",
        )
    check_password(password)


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD or len(password) > 256:
        raise DomainException(
            status_code=422,
            detail=f"Console passwords need at least {MIN_PASSWORD} characters",
            code="password_too_short",
            params={"min": str(MIN_PASSWORD)},
        )


def _audit(actor: str, action: str, target: str, ok: bool, result: str | None = None) -> None:
    try:
        queries.record_audit(actor, action, target=target, ok=ok, result=result)
    except Exception:  # never hide the action's own outcome behind an audit failure
        logger.exception("audit_write_failed")


def create_account_sync(username: str, password: str, role: str, actor: str) -> User:
    """Create an ``admin`` or ``dev`` account. Raises 409 when the name is taken."""
    if role not in CREATABLE_ROLES:
        raise ValueError(f"role must be one of {CREATABLE_ROLES}")
    check_new_credentials(username, password)
    if queries.get_user_data(username) is not None:
        _audit(actor, f"account.create.{role}", username, False, "exists")
        raise DomainException(
            status_code=409, detail="Username already exists", code="username_taken"
        )
    try:
        user = queries.create_user(
            username=username, password_hash=get_password_hash(password), scope=role
        )
    except IntegrityError as exc:
        _audit(actor, f"account.create.{role}", username, False, "exists")
        raise DomainException(
            status_code=409, detail="Username already exists", code="username_taken"
        ) from exc
    logger.warning(
        "console_account_created",
        extra={"event": "account.created", "username": username, "role": role, "actor": actor},
    )
    _audit(actor, f"account.create.{role}", username, True)
    return user


def reset_password_sync(username: str, password: str, actor: str, *, role: str = "admin") -> None:
    """New password, every session revoked. The console only reaches admins; the script may
    name its own role (``--reset`` of a dev)."""
    check_password(password)
    user = queries.get_user_data(username)
    if user is None or user.scope != role:
        _audit(actor, f"account.reset.{role}", username, False, "not found")
        raise DomainException(status_code=404, detail="Account not found", code="account_not_found")
    password_hash = get_password_hash(password)
    if role == "admin":
        done = queries.set_password_and_revoke_sessions(username, password_hash, admin_account=True)
    else:
        done = _reset_any(username, password_hash)
    if not done:
        raise DomainException(status_code=404, detail="Account not found", code="account_not_found")
    _audit(actor, f"account.reset.{role}", username, True)


def _reset_any(username: str, password_hash: str) -> bool:
    from .queries.engine import get_db
    from .queries.users import _revoke_user_sessions

    with get_db() as db:
        user = db.get(User, username)
        if user is None:
            return False
        user.password_hash = password_hash
        _revoke_user_sessions(db, username)
        db.commit()
        return True


# --- async wrappers for the API ---


async def list_accounts() -> list[User]:
    return await asyncio.to_thread(queries.list_console_accounts)


async def create_admin(username: str, password: str, actor: str) -> User:
    return await asyncio.to_thread(create_account_sync, username, password, "admin", actor)


async def reset_admin_password(username: str, password: str, actor: str) -> None:
    await asyncio.to_thread(reset_password_sync, username, password, actor)
    await conn_mgr.disconnect_user(username)


async def remove_admin(username: str, actor: str) -> None:
    if username == actor:
        raise DomainException(
            status_code=409, detail="You can't remove your own account", code="account_is_you"
        )
    if username == seeded_admin():
        await asyncio.to_thread(_audit, actor, "account.remove.admin", username, False, "seeded")
        raise DomainException(
            status_code=409,
            detail="The seeded admin (ADMIN_USERNAME) can be reset but not removed",
            code="account_seeded",
        )
    done = await asyncio.to_thread(
        queries.delete_user_by_username, username, actor, admin_account=True
    )
    if not done:
        await asyncio.to_thread(_audit, actor, "account.remove.admin", username, False, "not found")
        raise DomainException(status_code=404, detail="Account not found", code="account_not_found")
    await asyncio.to_thread(_audit, actor, "account.remove.admin", username, True)
    await conn_mgr.disconnect_user(username)
