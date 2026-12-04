"""Update tokens and the update endpoints (IMPLEMENTATION_PLAN T8.2, V2_DEVICE_CONTROL_DELTA
DC1/DC2, P-69–P-72), with PostgreSQL and an in-memory Redis."""

from __future__ import annotations

import logging

import pytest
from sqlalchemy import select

from scripts import publish_client_release as pub
from src import config
from src.models import Device
from src.routers import client_release
from src.services import queries

from .test_device_assignments_pg import (  # noqa: F401  (fixtures)
    VERSION,
    body,
    client,
    device_row,
    env,
    logged_in,
    redis,
    sockets,
)
from .test_devices_pg import sign


@pytest.fixture
def release(env, tmp_path, monkeypatch):
    target = tmp_path / "releases"
    monkeypatch.setattr(config, "CLIENT_RELEASES_DIR", str(target))
    apk = tmp_path / "build.apk"
    apk.write_bytes(b"PK\x03\x04release")
    pub.publish(apk, 9, "2.5.0", target, confirm=True)
    client_release._unknown_token_logged.clear()
    return target


def register(client, e, device_id="dev1", username="alice", needs_token=True):
    sid, tokens = logged_in(username, device_id)
    with e.db() as db:
        pub_key = db.get(Device, device_id).public_key
    return client.post(
        "/v2/device/register",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={
            "public_key": pub_key,
            "model": "MT67",
            "android_version": "11",
            "app_version_code": 8,
            "signature": sign(e.keys[device_id], sid),
            "needs_token": needs_token,
        },
    )


def state(client, e, device_id="dev1", needs_token=True):
    e.redis.advance(3)
    return client.post(
        "/v2/device/state",
        headers=VERSION,
        json={**body(e, device_id), "needs_token": needs_token},
    )


def token_hash(e, device_id="dev1"):
    with e.db() as db:
        return db.execute(select(Device.token_hash).where(Device.id == device_id)).scalar_one()


def fetch(client, token=None, version_code=9):
    headers = {"X-Device-Token": token} if token else {}
    latest = client.get("/v2/client/latest", headers=headers)
    apk = client.get(f"/v2/client/apk/{version_code}", headers=headers)
    return latest.status_code, apk.status_code


# --- issuing ---------------------------------------------------------------------------------


def test_register_issues_a_token_to_an_active_device_that_asks(client, env):
    r = register(client, env)
    assert r.status_code == 200
    token = r.json()["device_token"]
    assert token and len(token) >= 40
    assert token_hash(env) == queries.hash_device_token(token)
    assert token not in token_hash(env)


def test_register_without_needs_token_issues_nothing(client, env):
    r = register(client, env, needs_token=False)
    assert r.json()["device_token"] is None
    assert token_hash(env) is None


def test_pending_device_gets_no_token(client, env):
    assert register(client, env, device_id="devp").json()["device_token"] is None
    assert state(client, env, device_id="devp").json()["device_token"] is None
    assert token_hash(env, "devp") is None


def test_state_poll_issues_a_token_and_a_second_issue_replaces_the_first(client, env):
    first = state(client, env).json()["device_token"]
    second = state(client, env).json()["device_token"]
    assert first and second and first != second
    assert token_hash(env) == queries.hash_device_token(second)
    assert queries.get_device_by_token(first) is None
    assert queries.get_device_by_token(second).id == "dev1"


def test_state_poll_without_needs_token_issues_nothing(client, env):
    assert state(client, env, needs_token=False).json()["device_token"] is None


def test_approving_a_pending_device_lets_it_collect_a_token(client, env):
    assert client.post("/admin/devices/devp/approve", headers=env.admin).status_code == 200
    assert state(client, env, device_id="devp").json()["device_token"]


def test_revoke_clears_the_token(client, env):
    token = register(client, env).json()["device_token"]
    assert client.post("/admin/devices/dev1/revoke", headers=env.admin).status_code == 200
    assert token_hash(env) is None
    assert queries.get_device_by_token(token) is None


def test_token_is_never_logged(client, env, caplog):
    caplog.set_level(logging.DEBUG)
    token = register(client, env).json()["device_token"]
    token2 = state(client, env).json()["device_token"]
    for t in (token, token2):
        assert t not in caplog.text
    assert "device_token_issued" in caplog.text


def test_admin_list_shows_whether_a_device_has_a_token(client, env):
    assert device_row(client, env)["has_update_token"] is False
    register(client, env)
    assert device_row(client, env)["has_update_token"] is True
    assert device_row(client, env, "dev2")["has_update_token"] is False


# --- the update endpoints --------------------------------------------------------------------


def test_setting_off_serves_with_no_wrong_or_right_token(client, env, release, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN", False)
    token = register(client, env).json()["device_token"]
    assert fetch(client) == (200, 200)
    assert fetch(client, "not-a-token") == (200, 200)
    assert fetch(client, token) == (200, 200)


def test_setting_on_needs_a_valid_token(client, env, release, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN", True)
    token = register(client, env).json()["device_token"]
    assert fetch(client) == (401, 401)
    assert fetch(client, "not-a-token") == (401, 401)
    assert fetch(client, token) == (200, 200)
    r = client.get("/v2/client/latest")
    assert r.json()["code"] == "device_token_required"


def test_setting_on_refuses_a_revoked_device(client, env, release, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN", True)
    token = register(client, env).json()["device_token"]
    client.post("/admin/devices/dev1/revoke", headers=env.admin)
    assert fetch(client, token) == (401, 401)


def test_setting_on_still_gives_404_for_a_missing_apk(client, env, release, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN", True)
    token = register(client, env).json()["device_token"]
    assert client.get("/v2/client/apk/77", headers={"X-Device-Token": token}).status_code == 404


def test_unknown_token_is_logged_once_while_access_is_public(client, env, release, caplog):
    caplog.set_level(logging.WARNING)
    for _ in range(3):
        client.get("/v2/client/latest", headers={"X-Device-Token": "stale-token"})
    assert caplog.text.count("client_update_unknown_token") == 1
    assert "stale-token" not in caplog.text


def test_download_logs_the_device(client, env, release, caplog):
    caplog.set_level(logging.INFO)
    token = register(client, env).json()["device_token"]
    client.get("/v2/client/apk/9", headers={"X-Device-Token": token})
    (record,) = [r for r in caplog.records if r.getMessage() == "client_apk_download"]
    assert record.device_id == "dev1"
    assert token not in caplog.text


def test_update_endpoints_work_with_redis_down(client, env, release, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN", True)
    token = register(client, env).json()["device_token"]

    def down(*a, **k):
        raise ConnectionError("redis down")

    for name in ("get", "set", "delete", "exists"):
        if hasattr(env.redis, name):
            monkeypatch.setattr(env.redis, name, down)
    assert fetch(client, token) == (200, 200)
