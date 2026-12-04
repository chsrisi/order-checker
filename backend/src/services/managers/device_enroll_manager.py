"""One-time enrollment codes in Redis (IMPLEMENTATION_PLAN T8.3, V2_DEVICE_CONTROL_DELTA DC3–DC5,
P-78).

* ``device_enroll:<code>``          the code's admin and time (JSON); used once (GETDEL).
* ``device_enroll_admin:<admin>``   that admin's live code: a new one replaces it.
* ``device_enroll_rate:<ip>``       enroll attempts in the current minute.
"""

from __future__ import annotations

import json
import secrets
import time
from typing import Optional

from ..redis_service import redis_mgr

TTL_SECONDS = 600
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60
# Crockford base32 without I, L, O, U: nothing to confuse when typed from the screen.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 8


def normalize(raw: str) -> str:
    """Typed codes: case, spaces and dashes don't matter; I/L read as 1 and O as 0."""
    code = raw.strip().upper().replace("-", "").replace(" ", "")
    return code.translate(str.maketrans({"I": "1", "L": "1", "O": "0"}))


class DeviceEnrollManager:
    async def create(self, admin: str) -> tuple[str, float]:
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        now = time.time()
        old = await redis_mgr.getset(f"device_enroll_admin:{admin}", code, ex=TTL_SECONDS)
        if old:
            await redis_mgr.delete(f"device_enroll:{old}")
        await redis_mgr.set(
            f"device_enroll:{code}",
            json.dumps({"admin": admin, "created_at": now}),
            ex=TTL_SECONDS,
        )
        return code, now + TTL_SECONDS

    async def peek(self, code: str) -> Optional[dict]:
        raw = await redis_mgr.get(f"device_enroll:{code}")
        return json.loads(raw) if raw else None

    async def consume(self, code: str) -> Optional[dict]:
        raw = await redis_mgr.getdel(f"device_enroll:{code}")
        if not raw:
            return None
        data = json.loads(raw)
        pointer = f"device_enroll_admin:{data['admin']}"
        if await redis_mgr.get(pointer) == code:  # not a newer code of the same admin
            await redis_mgr.delete(pointer)
        return data

    async def allow_attempt(self, ip: str) -> bool:
        count = await redis_mgr.incr_with_ttl(f"device_enroll_rate:{ip}", RATE_WINDOW_SECONDS)
        return count <= RATE_LIMIT


device_enroll_mgr = DeviceEnrollManager()
