"""Sister-service keys (IMPLEMENTATION_PLAN T24.1, UNIFIED_LOGIN_SPEC F3, P-332, P-336).

A key is ``ocs_<id>.<secret>``: ``id`` is public and finds the row, ``secret`` is 32 random
bytes of which only the SHA-256 is stored (a high-entropy value needs no slow hash). It is
sent as ``Authorization: Bearer`` to the internal app only (``src/internal_app.py``).

Every refusal answers the same 401 ``invalid_service_key`` (a malformed header, an unknown id,
a wrong secret, a revoked key, a missing scope), so the answer says nothing about which part
failed: the shapes agreed with routers have no 403. Failures are counted per source address;
the tenth within a minute locks that address out for five minutes (429). Unlike the login
throttle this **fails closed**: with Redis down every service-key request answers 503, and
routers falls back to its own login (UNIFIED_LOGIN_DELTA U6).
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass

from fastapi import Request, status

from ..config import get_config_int
from ..exceptions import CodedHTTPException
from . import queries
from .redis_service import redis_mgr

logger = logging.getLogger("backend.services.service_key_service")

KEY_PREFIX = "ocs_"
SCOPE_HANDOFF_REDEEM = "auth.handoff.redeem"
SCOPE_INTROSPECT = "auth.introspect"
SCOPE_ROUTES_READ = "routes.read"  # reserved for GET /internal/routes (UNIFIED_LOGIN_DELTA U7)
SCOPES = (SCOPE_HANDOFF_REDEEM, SCOPE_INTROSPECT, SCOPE_ROUTES_READ)

_ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"  # base32, lower case
ID_LENGTH = 12

AUTH_FAIL_LIMIT = get_config_int("SERVICE_AUTH_FAIL_LIMIT", 10)
AUTH_FAIL_WINDOW_SECONDS = 60
AUTH_LOCK_SECONDS = get_config_int("SERVICE_AUTH_LOCK_SECONDS", 300)


@dataclass(frozen=True)
class ServiceCaller:
    """The authenticated sister service."""

    key_id: str
    name: str
    audience: str
    scopes: frozenset[str]


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def new_key() -> tuple[str, str, str]:
    """``(key_id, secret, full_key)``; the full key is shown once and never stored."""
    key_id = "".join(secrets.choice(_ID_ALPHABET) for _ in range(ID_LENGTH))
    secret = secrets.token_urlsafe(32)
    return key_id, secret, f"{KEY_PREFIX}{key_id}.{secret}"


def parse_key(token: str) -> tuple[str, str] | None:
    """``(key_id, secret)`` from ``ocs_<id>.<secret>``, or ``None`` if it isn't one."""
    if not token.startswith(KEY_PREFIX):
        return None
    key_id, dot, secret = token[len(KEY_PREFIX) :].partition(".")
    if not dot or len(key_id) != ID_LENGTH or not secret:
        return None
    if any(c not in _ID_ALPHABET for c in key_id):
        return None
    return key_id, secret


def create_key(name: str, audience: str, scopes: list[str]) -> tuple[str, str]:
    """Store a new key; ``(key_id, full_key)``. The caller audits it."""
    unknown = sorted(set(scopes) - set(SCOPES))
    if unknown:
        raise ValueError(f"unknown scope(s): {', '.join(unknown)}")
    if not scopes:
        raise ValueError("a key needs at least one scope")
    key_id, secret, full_key = new_key()
    queries.add_service_key(key_id, name, hash_secret(secret), audience, sorted(set(scopes)))
    return key_id, full_key


def check_key(token: str) -> ServiceCaller | None:
    """The caller this key belongs to, or ``None`` (unknown, wrong secret, revoked)."""
    parsed = parse_key(token)
    if parsed is None:
        return None
    key_id, secret = parsed
    row = queries.get_service_key(key_id)
    # Compare even when the row is missing, so timing doesn't reveal which ids exist.
    expected = row.secret_hash if row is not None else hash_secret(KEY_PREFIX)
    if not hmac.compare_digest(expected, hash_secret(secret)):
        return None
    if row is None or row.revoked_at is not None:
        return None
    return ServiceCaller(
        key_id=row.id, name=row.name, audience=row.audience, scopes=frozenset(row.scopes or ())
    )


def _invalid() -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid service key",
        code="invalid_service_key",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _unavailable() -> CodedHTTPException:
    return CodedHTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Service authentication is unavailable",
        code="service_auth_unavailable",
    )


def _lock_key(address: str) -> str:
    return f"svc_auth_lock:{address}"


def _fail_key(address: str) -> str:
    return f"svc_auth_fail:{address}"


async def _check_not_locked(address: str) -> None:
    try:
        locked = await redis_mgr.exists(_lock_key(address))
    except Exception as exc:
        logger.warning(
            "service_auth_redis_down",
            extra={"event": "service_auth.unavailable", "error": type(exc).__name__},
        )
        raise _unavailable() from exc
    if locked:
        raise CodedHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed service-key attempts. Try again later.",
            code="too_many_attempts",
            headers={"Retry-After": str(AUTH_LOCK_SECONDS)},
        )


async def _record_failure(address: str) -> None:
    try:
        count = await redis_mgr.incr_with_ttl(_fail_key(address), AUTH_FAIL_WINDOW_SECONDS)
        if count >= AUTH_FAIL_LIMIT:
            await redis_mgr.set(_lock_key(address), "1", ex=AUTH_LOCK_SECONDS)
            logger.warning(
                "service_auth_locked",
                extra={"event": "service_auth.locked", "address": address},
            )
    except Exception as exc:
        raise _unavailable() from exc


async def authenticate(authorization: str | None, scope: str, address: str) -> ServiceCaller:
    """The caller of ``Authorization: Bearer ocs_…`` if its key holds ``scope``; otherwise
    401 (counted), 429 when the address is locked, 503 when Redis is down."""
    await _check_not_locked(address)
    scheme, _, token = (authorization or "").partition(" ")
    caller = None
    if scheme.lower() == "bearer" and token:
        caller = await asyncio.to_thread(check_key, token.strip())
    if caller is None or scope not in caller.scopes:
        await _record_failure(address)
        logger.warning(
            "service_auth_refused",
            extra={"event": "service_auth.refused", "address": address, "scope": scope},
        )
        raise _invalid()
    await asyncio.to_thread(queries.touch_service_key, caller.key_id)
    return caller


def require_service_scope(scope: str):
    """A dependency that lets only service keys holding ``scope`` through."""

    async def guard(request: Request) -> ServiceCaller:
        address = request.client.host if request.client else "unknown"
        return await authenticate(request.headers.get("authorization"), scope, address)

    guard.__name__ = guard.__qualname__ = f"require_service_{scope.replace('.', '_')}"
    return guard
