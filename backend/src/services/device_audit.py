"""Device actions in ``auth.audit_log`` (IMPLEMENTATION_PLAN T8.4b, V2_DEVICE_CONTROL_DELTA DC11).

Every admin action on a device, and every command a device acknowledges, gets one row next to
its log event. Writing the row never fails the action. Login requests stay log-only.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from . import queries

logger = logging.getLogger("backend.services.device_audit")


async def record(
    actor: str,
    action: str,
    device_id: str,
    inputs: dict[str, Any] | None = None,
    *,
    ok: bool = True,
    result: str | None = None,
) -> None:
    """``action`` is ``device.<verb>``; ``actor`` the admin, or ``device:<id>`` for an ack.
    Callers keep tokens and secrets out of ``inputs``."""
    try:
        await asyncio.to_thread(
            queries.record_audit,
            actor,
            action,
            target=device_id,
            inputs=inputs or None,
            ok=ok,
            result=result,
        )
    except Exception:
        logger.exception("device_audit_failed", extra={"event": "device.audit.failed"})
