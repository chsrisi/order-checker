"""Device commands in Redis (IMPLEMENTATION_PLAN T8.4b, V2_DEVICE_CONTROL_DELTA DC6, P-77).

Keys (all expire by themselves):

* ``device_cmd:<dev>:<kind>``   the waiting command of that kind (JSON); a new one replaces it.
* ``device_cmd_last:<dev>``     how the last command ended (JSON, for the console, 1 h).

A command stays until the device acknowledges it (or it expires), so every state poll and every
socket (re)connect can deliver it again; the device ignores ids it already handled.
"""

from __future__ import annotations

import json
import secrets
import time
from dataclasses import asdict, dataclass
from typing import Optional

from ...config import get_config_int
from ..redis_service import redis_mgr

COMMAND_KINDS = ("update_now", "refresh_config")
TTL_SECONDS = get_config_int("DEVICE_COMMAND_TTL_SECONDS", 24 * 3600)
LAST_OUTCOME_SECONDS = 3600


@dataclass(frozen=True)
class Command:
    id: str
    device_id: str
    kind: str
    admin: str
    created_at: float
    expires_at: float


def _key(device_id: str, kind: str) -> str:
    return f"device_cmd:{device_id}:{kind}"


class DeviceCommandManager:
    async def put(self, device_id: str, kind: str, admin: str) -> tuple[Command, Optional[Command]]:
        now = time.time()
        command = Command(
            id=secrets.token_hex(16),
            device_id=device_id,
            kind=kind,
            admin=admin,
            created_at=now,
            expires_at=now + TTL_SECONDS,
        )
        raw = await redis_mgr.getset(
            _key(device_id, kind), json.dumps(asdict(command)), ex=TTL_SECONDS
        )
        return command, Command(**json.loads(raw)) if raw else None

    async def pending(self, device_id: str) -> list[Command]:
        commands = []
        for kind in COMMAND_KINDS:
            raw = await redis_mgr.get(_key(device_id, kind))
            if raw:
                commands.append(Command(**json.loads(raw)))
        return commands

    async def take(self, device_id: str, kind: str) -> Optional[Command]:
        raw = await redis_mgr.getdel(_key(device_id, kind))
        return Command(**json.loads(raw)) if raw else None

    async def take_by_id(self, device_id: str, command_id: str) -> Optional[Command]:
        """Remove the waiting command with this id (an ack); None when it is gone or replaced."""
        for command in await self.pending(device_id):
            if command.id == command_id:
                taken = await self.take(device_id, command.kind)
                # A newer command of the same kind may have replaced it in between: put it back.
                if taken is not None and taken.id != command_id:
                    await redis_mgr.set(
                        _key(device_id, taken.kind),
                        json.dumps(asdict(taken)),
                        ex=max(1, int(taken.expires_at - time.time())),
                    )
                    return None
                return taken
        return None

    async def set_last(self, command: Command, outcome: str, detail: Optional[str] = None) -> None:
        value = {
            "id": command.id,
            "kind": command.kind,
            "admin": command.admin,
            "outcome": outcome,
            "detail": detail,
            "at": time.time(),
        }
        await redis_mgr.set(
            f"device_cmd_last:{command.device_id}", json.dumps(value), ex=LAST_OUTCOME_SECONDS
        )

    async def get_last(self, device_id: str) -> Optional[dict]:
        raw = await redis_mgr.get(f"device_cmd_last:{device_id}")
        return json.loads(raw) if raw else None


device_command_mgr = DeviceCommandManager()
