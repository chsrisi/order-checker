"""The server's IP as Shopee last saw it (T11.1, DEV_SCOPE_DELTA rounds 1-2, P-44 to P-46).

Shopee Open API only accepts calls from declared IPs, and the server has no static IP. When the
IP changes, every call answers ``source_ip_undeclared`` with the new IP in the message. This
module remembers that IP, since when it has been refused, and tells the console on a change.
Any other parsed answer proves the IP passed and clears the warning (P-45).
"""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from ..models import WSMessageType
from .managers import conn_mgr
from .redis_service import redis_mgr

logger = logging.getLogger("backend.services.shopee_ip")

STATUS_KEY = "shopee:ip_status"
# Read by GET /admin/shopee-config (the unlocked token view) until T11.4.
LEGACY_IP_KEY = "shopee:current_ip"
UNDECLARED = "source_ip_undeclared"

_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6 = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}\b")


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def ip_from_message(message: str | None) -> str:
    """The IP Shopee names in a ``source_ip_undeclared`` message, or ``"unknown"``."""
    if not message:
        return "unknown"
    match = _IPV4.search(message) or _IPV6.search(message)
    return match.group(0) if match else "unknown"


def _empty() -> dict[str, Any]:
    return {"ip": None, "undeclared_since": None, "last_seen_at": None}


async def status() -> dict[str, Any]:
    """``{ip, undeclared_since, last_seen_at}``; all null when Shopee never refused an IP."""
    raw = await redis_mgr.get(STATUS_KEY)
    if not raw:
        legacy = await redis_mgr.get(LEGACY_IP_KEY)
        return {**_empty(), "ip": legacy} if legacy else _empty()
    try:
        return {**_empty(), **json.loads(raw)}
    except ValueError:
        return _empty()


async def _store(value: dict[str, Any]) -> None:
    await redis_mgr.set(STATUS_KEY, json.dumps(value))
    await conn_mgr.broadcast(WSMessageType.SHOPEE_IP, scope="admin", data=[value])


async def note_response(error: str | None, message: str | None) -> None:
    """Call with every parsed Shopee answer (P-45). Never raises: a Redis or socket failure
    is logged and the Shopee call carries on."""
    try:
        current = await status()
        if error == UNDECLARED:
            ip = ip_from_message(message)
            changed = current["undeclared_since"] is None or current["ip"] != ip
            value = {
                "ip": ip,
                "undeclared_since": current["undeclared_since"] or _now(),
                "last_seen_at": _now(),
            }
            await redis_mgr.set(LEGACY_IP_KEY, ip)
            if changed:
                logger.warning(
                    "shopee_ip_undeclared",
                    extra={"event": "shopee.ip.undeclared", "ip": ip},
                )
                await _store(value)
            else:
                await redis_mgr.set(STATUS_KEY, json.dumps(value))
        elif current["undeclared_since"] is not None:
            logger.info("shopee_ip_accepted", extra={"event": "shopee.ip.accepted"})
            await _store({**current, "undeclared_since": None})
    except Exception as e:
        logger.error(f"Shopee IP status not updated: {type(e).__name__}: {e}")
