"""Device commands and the device audit (IMPLEMENTATION_PLAN T8.4b, V2_DEVICE_CONTROL_DELTA
DC6/DC7/DC11, P-77), with PostgreSQL and an in-memory Redis."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from src.models import AuditLog, WSMessageType
from src.routers import websocket as ws_router
from src.services import queries
from src.services.managers import conn_mgr, device_command_manager

from .test_device_assignments_pg import (  # noqa: F401  (fixtures)
    VERSION,
    client,
    device_row,
    env,
    logged_in,
    nonce,
    poll,
    redis,
    sockets,
)
from .test_devices_pg import sign


@pytest.fixture
def sent(monkeypatch):
    """Records device_command frames instead of sending them."""
    mock = AsyncMock(return_value=1)
    monkeypatch.setattr(conn_mgr, "send_to_sessions", mock)
    return mock


def command(client, e, kind="update_now", device_id="dev1"):
    return client.post(f"/admin/devices/{device_id}/commands", headers=e.admin, json={"kind": kind})


def ack(client, e, command_id, result="done", detail=None, device_id="dev1", key=None, n=None):
    n = n or nonce()
    key = key or e.keys[device_id]
    return client.post(
        "/v2/device/ack",
        headers=VERSION,
        json={
            "device_id": device_id,
            "command_id": command_id,
            "result": result,
            "detail": detail,
            "nonce": n,
            "signature": sign(key, f"oc-device:ack:{device_id}:{command_id}:{n}"),
        },
    )


def audit(e, action=None):
    with e.db() as db:
        q = select(AuditLog).order_by(AuditLog.id)
        if action:
            q = q.where(AuditLog.action == action)
        return list(db.execute(q).scalars())


# --- creating --------------------------------------------------------------------------------


def test_command_waits_and_shows_in_the_console(client, env, sent):
    r = command(client, env)
    assert r.status_code == 200
    (c,) = r.json()["commands"]
    assert (c["kind"], c["admin"]) == ("update_now", "boss")
    assert c["expires_at"] > c["created_at"]


def test_a_new_command_replaces_the_old_of_its_kind_and_kinds_coexist(client, env, sent):
    first = command(client, env).json()["commands"][0]["id"]
    command(client, env, "refresh_config")
    rows = command(client, env).json()["commands"]
    assert sorted(c["kind"] for c in rows) == ["refresh_config", "update_now"]
    assert first not in {c["id"] for c in rows}


def test_revoked_device_gets_no_command(client, env, sent):
    client.post("/admin/devices/dev1/revoke", headers=env.admin)
    r = command(client, env)
    assert (r.status_code, r.json()["code"]) == (409, "device_is_revoked")


def test_unknown_kind_is_422_and_unknown_device_404(client, env, sent):
    assert command(client, env, kind="reboot").status_code == 422
    assert command(client, env, device_id="nope").status_code == 404


def test_redis_down_is_503_and_nothing_is_sent(client, env, sent, monkeypatch):
    async def down(*a, **k):
        raise ConnectionError("redis down")

    monkeypatch.setattr(env.redis, "getset", down)
    r = command(client, env)
    assert (r.status_code, r.json()["code"]) == (503, "device_assignments_unavailable")
    sent.assert_not_awaited()


# --- delivery --------------------------------------------------------------------------------


def test_logged_in_device_gets_it_on_its_sockets(client, env, sent):
    sid, _ = logged_in("alice", "dev1")
    logged_in("eko", "dev2")  # another device's session gets nothing
    c = command(client, env).json()["commands"][0]
    message_type, sids, data = sent.await_args.args
    assert message_type == WSMessageType.DEVICE_COMMAND
    assert sids == {sid}
    assert data == [{"id": c["id"], "kind": "update_now"}]


def test_logged_out_device_gets_it_in_every_poll_until_acked(client, env, sent):
    c = command(client, env).json()["commands"][0]
    for _ in range(2):
        assert poll(client, env).json()["commands"] == [{"id": c["id"], "kind": "update_now"}]
    assert ack(client, env, c["id"]).json() == {"acknowledged": True}
    assert poll(client, env).json()["commands"] == []


def test_other_devices_polls_get_nothing(client, env, sent):
    command(client, env)
    assert poll(client, env, device_id="dev2").json()["commands"] == []


def test_a_socket_that_connects_later_gets_the_waiting_commands(client, env, sent):
    sid, _ = logged_in("alice", "dev1")
    command(client, env)
    sent.reset_mock()
    import asyncio

    asyncio.run(ws_router._deliver_device_commands(sid))
    assert sent.await_args.args[1] == {sid}
    sent.reset_mock()
    other, _ = logged_in("eko", "dev2")
    asyncio.run(ws_router._deliver_device_commands(other))
    sent.assert_not_awaited()


def test_commands_expire(client, env, sent):
    command(client, env)
    env.redis.advance(device_command_manager.TTL_SECONDS + 1)
    assert poll(client, env).json()["commands"] == []
    assert device_row(client, env)["commands"] == []


# --- ack -------------------------------------------------------------------------------------


def test_ack_records_the_outcome_for_the_console(client, env, sent):
    c = command(client, env).json()["commands"][0]
    ack(client, env, c["id"], result="failed", detail="profile_unreachable")
    row = device_row(client, env)
    assert row["commands"] == []
    last = row["last_command"]
    assert (last["id"], last["kind"], last["outcome"], last["detail"]) == (
        c["id"],
        "update_now",
        "failed",
        "profile_unreachable",
    )


def test_ack_of_a_gone_command_is_harmless(client, env, sent):
    assert ack(client, env, "deadbeef").json() == {"acknowledged": False}
    c = command(client, env).json()["commands"][0]
    ack(client, env, c["id"])
    assert ack(client, env, c["id"]).json() == {"acknowledged": False}


def test_ack_of_a_replaced_command_keeps_the_new_one(client, env, sent):
    old = command(client, env).json()["commands"][0]["id"]
    new = command(client, env).json()["commands"][0]["id"]
    assert ack(client, env, old).json() == {"acknowledged": False}
    assert [c["id"] for c in device_row(client, env)["commands"]] == [new]


def test_ack_checks_signature_nonce_and_key(client, env, sent):
    c = command(client, env).json()["commands"][0]["id"]
    assert ack(client, env, c, key=env.keys["dev2"]).status_code == 400  # another device's key
    n = nonce()
    assert ack(client, env, "x" * 8, n=n).status_code == 200
    r = ack(client, env, c, n=n)  # replayed nonce
    assert (r.status_code, r.json()["code"]) == (400, "nonce_used")
    r = ack(client, env, c, n=nonce(at=time.time() - 3600))
    assert (r.status_code, r.json()["code"]) == (400, "clock_off")
    assert [x["id"] for x in device_row(client, env)["commands"]] == [c]


def test_revoked_device_cannot_ack(client, env, sent):
    c = command(client, env).json()["commands"][0]["id"]
    client.post("/admin/devices/dev1/revoke", headers=env.admin)
    r = ack(client, env, c)
    assert (r.status_code, r.json()["code"]) == (403, "device_revoked")


# --- cancel ----------------------------------------------------------------------------------


def test_cancel_drops_it_and_is_idempotent(client, env, sent):
    command(client, env)
    r = client.delete("/admin/devices/dev1/commands/update_now", headers=env.admin)
    assert r.json()["commands"] == []
    assert r.json()["last_command"]["outcome"] == "cancelled"
    r = client.delete("/admin/devices/dev1/commands/update_now", headers=env.admin)
    assert r.status_code == 200
    assert poll(client, env).json()["commands"] == []


# --- audit (DC11) ----------------------------------------------------------------------------


def test_every_device_action_is_audited(client, env, sent):
    client.post("/admin/devices/devp/approve", headers=env.admin)
    client.patch("/admin/devices/dev1", headers=env.admin, json={"label": "MT67-2"})
    client.put("/admin/devices/dev1/config", headers=env.admin, json={"scan_suffix": "tab"})
    client.post(
        "/admin/devices/dev1/assign",
        headers=env.admin,
        json={"username": "eko", "mode": "preselect"},
    )
    client.delete("/admin/devices/dev1/assign", headers=env.admin)
    client.post("/admin/devices/dev1/logout", headers=env.admin)
    c = command(client, env).json()["commands"][0]["id"]
    ack(client, env, c, detail="up_to_date")
    command(client, env, "refresh_config")
    client.delete("/admin/devices/dev1/commands/refresh_config", headers=env.admin)
    client.post("/admin/devices/dev2/revoke", headers=env.admin)

    rows = [(r.actor, r.action, r.target) for r in audit(env)]
    assert rows == [
        ("boss", "device.approve", "devp"),
        ("boss", "device.rename", "dev1"),
        ("boss", "device.config", "dev1"),
        ("boss", "device.assign", "dev1"),
        ("boss", "device.assign_cancel", "dev1"),
        ("boss", "device.logout", "dev1"),
        ("boss", "device.command", "dev1"),
        ("device:dev1", "device.command_ack", "dev1"),
        ("boss", "device.command", "dev1"),
        ("boss", "device.command_cancel", "dev1"),
        ("boss", "device.revoke", "dev2"),
    ]
    (row,) = audit(env, "device.command_ack")
    assert (row.ok, row.result, row.inputs) == (
        True,
        "up_to_date",
        {"kind": "update_now", "admin": "boss"},
    )


def test_repeating_an_approve_is_not_audited_twice(client, env, sent):
    client.post("/admin/devices/dev1/approve", headers=env.admin)  # already active
    assert audit(env, "device.approve") == []


def test_a_failing_audit_never_fails_the_action(client, env, sent, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("db hiccup")

    monkeypatch.setattr(queries, "record_audit", broken)
    assert command(client, env).status_code == 200
