"""QR enrollment (IMPLEMENTATION_PLAN T8.3, V2_DEVICE_CONTROL_DELTA DC3–DC5, P-78), with
PostgreSQL and an in-memory Redis."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from src import config
from src.models import AuditLog, Device
from src.services import auth_service, queries
from src.services.managers import device_enroll_manager

from .factories import add_user
from .test_device_assignments_pg import (  # noqa: F401  (fixtures)
    VERSION,
    client,
    device_row,
    env,
    redis,
    sockets,
)
from .test_devices_pg import keypair, sign

ADDRESS = "http://192.168.1.50:8000"


@pytest.fixture(autouse=True)
def address(monkeypatch):
    monkeypatch.setattr(config, "DEVICE_ENROLL_ADDRESS", ADDRESS)


def new_code(client, e, headers=None):
    return client.post("/admin/devices/enrollment-code", headers=headers or e.admin)


def enroll(client, code, key=None, pub=None, model="MT67", sent_code=None):
    if key is None:
        key, pub = keypair()
    sent = sent_code or code
    return client.post(
        "/v2/device/enroll",
        headers=VERSION,
        json={
            "code": sent,
            "public_key": pub,
            "model": model,
            "android_version": "11",
            "app_version_code": 9,
            "signature": sign(key, f"oc-device:enroll:{sent}"),
        },
    )


def stored_device(e, public_key):
    with e.db() as db:
        return db.execute(select(Device).where(Device.public_key == public_key)).scalar_one()


# --- the code --------------------------------------------------------------------------------


def test_code_and_qr_text(client, env):
    r = new_code(client, env)
    assert r.status_code == 200
    body = r.json()
    code = body["code"]
    assert len(code) == 8 and set(code) <= set(device_enroll_manager.ALPHABET)
    assert body["qr_text"] == f"oc-enroll:1:{ADDRESS}:{code}"
    assert body["address"] == ADDRESS


def test_no_address_configured_is_409(client, env, monkeypatch):
    monkeypatch.setattr(config, "DEVICE_ENROLL_ADDRESS", None)
    r = new_code(client, env)
    assert (r.status_code, r.json()["code"]) == (409, "enrollment_not_configured")


def test_one_live_code_per_admin(client, env):
    first = new_code(client, env).json()["code"]
    second = new_code(client, env).json()["code"]
    assert enroll(client, first).json()["code"] == "enrollment_code_invalid"
    assert enroll(client, second).status_code == 200


def test_operator_cannot_create_codes(client, env):
    tokens = auth_service.get_tokens(queries.get_user_data("alice"))
    r = new_code(client, env, {"Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 403


# --- enrolling -------------------------------------------------------------------------------


def test_a_new_device_is_active_with_token_and_config(client, env):
    code = new_code(client, env).json()["code"]
    key, pub = keypair()
    r = enroll(client, code, key, pub)
    assert r.status_code == 200
    body = r.json()
    assert body["device"]["status"] == "active"
    assert queries.get_device_by_token(body["device_token"]).id == body["device"]["id"]
    assert body["config"]["version"]
    device = stored_device(env, pub)
    assert (device.status, device.model, device.app_version_code) == ("active", "MT67", 9)
    assert device.current_username is None


def test_code_works_once_and_expires(client, env):
    code = new_code(client, env).json()["code"]
    assert enroll(client, code).status_code == 200
    r = enroll(client, code)
    assert (r.status_code, r.json()["code"]) == (404, "enrollment_code_invalid")
    late = new_code(client, env).json()["code"]
    env.redis.advance(device_enroll_manager.TTL_SECONDS + 1)
    assert enroll(client, late).status_code == 404


def test_typed_code_ignores_case_dashes_and_lookalikes(client, env):
    code = new_code(client, env).json()["code"]
    typed = (code[:4] + "-" + code[4:]).lower().replace("1", "l").replace("0", "o")
    assert enroll(client, code, sent_code=typed).status_code == 200


def test_pending_device_becomes_active(client, env):
    with env.db() as db:
        pub = db.get(Device, "devp").public_key
    code = new_code(client, env).json()["code"]
    r = enroll(client, code, env.keys["devp"], pub)
    assert r.json()["device"]["id"] == "devp"
    assert stored_device(env, pub).status == "active"


def test_active_device_stays_and_gets_a_new_token(client, env):
    with env.db() as db:
        pub = db.get(Device, "dev1").public_key
    first = enroll(client, new_code(client, env).json()["code"], env.keys["dev1"], pub)
    second = enroll(client, new_code(client, env).json()["code"], env.keys["dev1"], pub)
    assert first.json()["device"]["id"] == second.json()["device"]["id"] == "dev1"
    assert queries.get_device_by_token(first.json()["device_token"]) is None
    assert queries.get_device_by_token(second.json()["device_token"]).id == "dev1"


def test_revoked_key_is_refused_and_the_code_survives(client, env):
    client.post("/admin/devices/dev2/revoke", headers=env.admin)
    with env.db() as db:
        pub = db.get(Device, "dev2").public_key
    code = new_code(client, env).json()["code"]
    r = enroll(client, code, env.keys["dev2"], pub)
    assert (r.status_code, r.json()["code"]) == (403, "device_revoked")
    assert stored_device(env, pub).status == "revoked"
    assert enroll(client, code).status_code == 200  # a fresh install can still use it


def test_bad_signature_is_400_and_keeps_the_code(client, env):
    code = new_code(client, env).json()["code"]
    key, pub = keypair()
    other, _ = keypair()
    assert enroll(client, code, other, pub).status_code == 400
    assert enroll(client, code, key, pub).status_code == 200


def test_too_many_attempts_is_429(client, env):
    for _ in range(device_enroll_manager.RATE_LIMIT):
        assert enroll(client, "ZZZZZZZZ").status_code == 404
    r = enroll(client, "ZZZZZZZZ")
    assert (r.status_code, r.json()["code"]) == (429, "too_many_enrollments")


def test_redis_down_is_503(client, env, monkeypatch):
    async def down(*a, **k):
        raise ConnectionError("redis down")

    monkeypatch.setattr(env.redis, "getset", down)
    r = new_code(client, env)
    assert (r.status_code, r.json()["code"]) == (503, "device_assignments_unavailable")


def test_enrollment_is_audited_under_the_admin_and_announced(client, env):
    code = new_code(client, env).json()["code"]
    device_id = enroll(client, code, model="Newland MT67").json()["device"]["id"]
    with env.db() as db:
        (row,) = db.execute(select(AuditLog).where(AuditLog.action == "device.enroll")).scalars()
    assert (row.actor, row.target, row.inputs) == (
        "boss",
        device_id,
        {"model": "Newland MT67", "was": None},
    )
    assert device_row(client, env, device_id)["has_update_token"] is True


def test_enrolled_device_can_log_in_and_register(client, env, pg_session_factory):
    code = new_code(client, env).json()["code"]
    key, pub = keypair()
    device_id = enroll(client, code, key, pub).json()["device"]["id"]
    with pg_session_factory() as db:
        add_user(db, "dina")
        db.commit()
    tokens = auth_service.get_tokens(queries.get_user_data("dina"))
    sid = auth_service.verify_access_token(tokens["access_token"])["sid"]
    r = client.post(
        "/v2/device/register",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={
            "public_key": pub,
            "model": "MT67",
            "android_version": "11",
            "app_version_code": 9,
            "signature": sign(key, sid),
        },
    )
    assert r.json()["id"] == device_id and r.json()["status"] == "active"
