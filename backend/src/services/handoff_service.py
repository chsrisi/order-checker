"""The login handoff to sister services (IMPLEMENTATION_PLAN T24.2/T24.3, UNIFIED_LOGIN_SPEC
F4–F6, UNIFIED_LOGIN_DELTA U4–U6, P-334, P-336, P-337).

1. A console user with a routers permission asks for a code (``POST /auth/handoff``). The code is
   32 random bytes; Redis keeps ``{username, sid, aud, issued_at}`` under
   ``sso_code:<sha256(code)>`` for ``HANDOFF_CODE_TTL_SECONDS`` (60). The answer carries the
   configured ``ROUTERS_CONSOLE_URL`` + ``/sso``; the console adds ``#code=…`` itself, so a code
   only ever goes to that configured site.
2. Routers' backend redeems it once, through the internal app, with its service key. Redeem takes
   the value with ``GETDEL`` and re-checks everything at that moment: the key's audience, the
   session still live, the routers permission still held. Every failure is the same
   ``invalid_code``.
3. Routers then checks the session with ``introspect`` (read only, never touches
   ``last_seen_at``).

No import of ``services.managers`` here: the internal app uses this module and must not build the
key manager (which creates signing keys on disk) or any other singleton.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
import time
from dataclasses import dataclass

from fastapi import status

from ..config import ROUTERS_AUDIENCE, get_config_int, get_config_value
from ..exceptions import CodedHTTPException
from ..models import resolved_language
from ..permissions import routers_role
from . import queries
from .redis_service import redis_mgr

logger = logging.getLogger("backend.services.handoff_service")

HANDOFF_CODE_TTL_SECONDS = get_config_int("HANDOFF_CODE_TTL_SECONDS", 60)
HANDOFF_RATE_LIMIT = 5  # per user and minute (U6)
REDEEM_FAIL_LIMIT = 30  # per service key and minute (U6)
_WINDOW = 60


def routers_console_url() -> str | None:
    """``ROUTERS_CONSOLE_URL`` without a trailing slash, or ``None`` when unset or not http(s)."""
    raw = (get_config_value("ROUTERS_CONSOLE_URL") or "").strip().rstrip("/")
    if not raw:
        return None
    if not raw.startswith(("https://", "http://")):
        logger.warning("routers_console_url_ignored", extra={"event": "handoff.config.invalid_url"})
        return None
    return raw


def _code_key(code: str) -> str:
    return "sso_code:" + hashlib.sha256(code.encode("utf-8")).hexdigest()


def _unavailable(detail: str = "Opening routers is unavailable") -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail, code="handoff_unavailable"
    )


# ---------------------------------------------------------------------------- console side
def available(user) -> bool:
    return routers_role(user) is not None and routers_console_url() is not None


async def issue(user, sid: str) -> dict:
    """A one-time code for ``user``'s session ``sid``; 403 without a routers permission, 503 when
    routers isn't configured or Redis is down, 429 past the per-user rate."""
    if routers_role(user) is None:
        raise CodedHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account may not open routers",
            code="routers_not_allowed",
        )
    url = routers_console_url()
    if url is None:
        raise _unavailable("Routers is not configured")
    try:
        count = await redis_mgr.incr_with_ttl(f"handoff_rate:{user.username}", _WINDOW)
    except Exception as exc:
        raise _unavailable() from exc
    if count > HANDOFF_RATE_LIMIT:
        raise CodedHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests to open routers. Try again in a minute.",
            code="handoff_rate_limited",
            headers={"Retry-After": str(_WINDOW)},
        )
    code = secrets.token_urlsafe(32)
    value = json.dumps(
        {
            "username": user.username,
            "sid": sid,
            "aud": ROUTERS_AUDIENCE,
            "issued_at": int(time.time()),
        }
    )
    try:
        await redis_mgr.set(_code_key(code), value, ex=HANDOFF_CODE_TTL_SECONDS)
    except Exception as exc:
        raise _unavailable() from exc
    logger.info(
        "handoff_issued",
        extra={"event": "handoff.issued", "username": user.username, "aud": ROUTERS_AUDIENCE},
    )
    return {"code": code, "expires_in": HANDOFF_CODE_TTL_SECONDS, "url": f"{url}/sso"}


# ---------------------------------------------------------------------------- internal side
@dataclass(frozen=True)
class SessionStatus:
    username: str
    sid: str
    language: str | None
    routers_role: str | None


def _invalid_code() -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid or expired code",
        code="invalid_code",
    )


def _redis_down() -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Service authentication is unavailable",
        code="service_auth_unavailable",
    )


async def _redeem_locked(key_id: str) -> bool:
    try:
        value = await redis_mgr.get(f"svc_redeem_fail:{key_id}")
    except Exception as exc:
        raise _redis_down() from exc
    return value is not None and int(value) >= REDEEM_FAIL_LIMIT


async def _redeem_failed(key_id: str) -> CodedHTTPException:
    try:
        await redis_mgr.incr_with_ttl(f"svc_redeem_fail:{key_id}", _WINDOW)
    except Exception as exc:
        raise _redis_down() from exc
    logger.warning("handoff_redeem_refused", extra={"event": "handoff.redeem.refused"})
    return _invalid_code()


async def redeem(code: str, caller) -> dict:
    """``{sub, sid, lang, routers_role}`` for a live code made for ``caller``'s audience whose
    session and permission still hold; 400 ``invalid_code`` for anything else."""
    if await _redeem_locked(caller.key_id):
        raise CodedHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed redeem attempts. Try again in a minute.",
            code="too_many_attempts",
            headers={"Retry-After": str(_WINDOW)},
        )
    try:
        raw = await redis_mgr.getdel(_code_key(code)) if code else None
    except Exception as exc:
        raise _redis_down() from exc
    try:
        value = json.loads(raw) if raw else None
    except ValueError:
        value = None
    if not isinstance(value, dict) or value.get("aud") != caller.audience:
        raise await _redeem_failed(caller.key_id)
    state = await asyncio.to_thread(
        session_status, str(value.get("username")), str(value.get("sid"))
    )
    if state is None or state.routers_role is None:
        raise await _redeem_failed(caller.key_id)
    logger.info(
        "handoff_redeemed",
        extra={"event": "handoff.redeemed", "username": state.username, "service": caller.name},
    )
    return {
        "sub": state.username,
        "sid": state.sid,
        "lang": resolved_language(state.language),
        "routers_role": state.routers_role,
    }


def session_status(username: str, sid: str) -> SessionStatus | None:
    """The live session ``sid`` of ``username`` and the routers role, read only (P-337)."""
    user = queries.session_user(username, sid)
    if user is None:
        return None
    return SessionStatus(
        username=user.username,
        sid=sid,
        language=user.language,
        routers_role=routers_role(user),
    )


async def introspect(sid: str, sub: str) -> dict:
    """``{active, routers_role}``; every negative case is ``{active: false, routers_role: null}``."""
    state = await asyncio.to_thread(session_status, sub, sid)
    if state is None or state.routers_role is None:
        return {"active": False, "routers_role": None}
    return {"active": True, "routers_role": state.routers_role}
