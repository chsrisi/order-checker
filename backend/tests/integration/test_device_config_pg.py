"""Per-device config (IMPLEMENTATION_PLAN T8.5, V2_DEVICE_CONTROL_DELTA DC8, P-73–P-75), with
PostgreSQL and an in-memory Redis."""

from __future__ import annotations

import hashlib
import json

import pytest
from sqlalchemy import select

from src import config
from src.models import Device, WSMessageType

from .test_device_assignments_pg import (  # noqa: F401  (fixtures)
    VERSION,
    client,
    device_row,
    env,
    redis,
    sockets,
)
from .test_device_tokens_pg import register, state

PROFILE = {"primary": "https://api.example.com", "fallback": "http://192.168.1.50:8000"}


@pytest.fixture
def token(client, env):
    return register(client, env).json()["device_token"]


def put(client, e, body, device_id="dev1"):
    return client.put(f"/admin/devices/{device_id}/config", headers=e.admin, json=body)


def fetch(client, token):
    headers = {**VERSION, **({"X-Device-Token": token} if token else {})}
    return client.get("/v2/device/config", headers=headers)


def stored(e, device_id="dev1"):
    with e.db() as db:
        return db.execute(select(Device.config).where(Device.id == device_id)).scalar_one()


# --- admin -----------------------------------------------------------------------------------


def test_nothing_pushed_by_default(client, env, token):
    body = fetch(client, token).json()
    assert body["server_profile"] is None and body["scan_input"] is None
    assert body["scan_suffix"] is None
    assert device_row(client, env)["config"] is None


def test_admin_sets_each_key_and_the_device_gets_it(client, env, token):
    r = put(client, env, {"server_profile": PROFILE, "scan_input": "wedge", "scan_suffix": "tab"})
    assert r.status_code == 200
    assert r.json()["config"] == {
        "server_profile": PROFILE,
        "scan_input": "wedge",
        "scan_suffix": "tab",
        "warehouse_map": None,
    }
    body = fetch(client, token).json()
    assert body["server_profile"]["primary"] == PROFILE["primary"]
    assert body["server_profile"]["fallback"] == PROFILE["fallback"]
    assert (body["scan_input"], body["scan_suffix"]) == ("wedge", "tab")


def test_camera_input_is_stored_and_pushed(client, env, token):
    """Step 23 (T23.1): a phone is set to camera input from the console."""
    r = put(client, env, {"scan_input": "camera"})
    assert r.status_code == 200 and r.json()["config"]["scan_input"] == "camera"
    assert stored(env) == {"scan_input": "camera"}
    assert fetch(client, token).json()["scan_input"] == "camera"


def test_null_keys_are_not_stored_and_an_empty_body_clears(client, env):
    put(client, env, {"scan_suffix": "enter", "server_profile": None})
    assert stored(env) == {"scan_suffix": "enter"}
    put(client, env, {})
    assert stored(env) is None


@pytest.mark.parametrize(
    "body",
    [
        {"scan_input": "bluetooth"},
        {"scan_suffix": "space"},
        {"server_profile": {"primary": "ftp://x"}},
        {"server_profile": {"primary": "https://a.example.com/path"}},
        {"server_profile": {"fallback": "http://192.168.1.50:8000"}},
        {"unknown": 1},
    ],
)
def test_invalid_settings_are_refused(client, env, body):
    assert put(client, env, body).status_code == 422
    assert stored(env) is None


def test_unknown_device_is_404(client, env):
    r = put(client, env, {"scan_suffix": "tab"}, device_id="nope")
    assert (r.status_code, r.json()["code"]) == (404, "device_not_found")


def test_operator_cannot_set_config(client, env):
    from .test_device_assignments_pg import logged_in

    _, tokens = logged_in("alice", "dev2")
    r = client.put(
        "/admin/devices/dev1/config",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={"scan_suffix": "tab"},
    )
    assert r.status_code == 403


def test_a_change_announces_the_device_list(client, env):
    put(client, env, {"scan_suffix": "tab"})
    assert any(c.args[0] == WSMessageType.DEVICES for c in env.frames.await_args_list)


# --- the service token (P-74) ----------------------------------------------------------------


def test_service_token_only_with_a_profile_and_never_stored(client, env, token, monkeypatch):
    monkeypatch.setattr(config, "DEVICE_ACCESS_CLIENT_ID", "cf-id.access")
    monkeypatch.setattr(config, "DEVICE_ACCESS_CLIENT_SECRET", "cf-secret")
    put(client, env, {"scan_suffix": "tab"})
    assert fetch(client, token).json()["server_profile"] is None
    put(client, env, {"server_profile": PROFILE})
    profile = fetch(client, token).json()["server_profile"]
    assert profile["access_client_id"] == "cf-id.access"
    assert profile["access_client_secret"] == "cf-secret"
    assert "cf-secret" not in str(stored(env))
    assert "cf-secret" not in str(device_row(client, env))


def test_no_service_token_configured_leaves_it_null(client, env, token, monkeypatch):
    monkeypatch.setattr(config, "DEVICE_ACCESS_CLIENT_ID", None)
    monkeypatch.setattr(config, "DEVICE_ACCESS_CLIENT_SECRET", "")
    put(client, env, {"server_profile": PROFILE})
    profile = fetch(client, token).json()["server_profile"]
    assert profile["access_client_id"] is None and profile["access_client_secret"] is None


def test_the_map_switch_is_pushed_both_ways(client, env, token):
    assert fetch(client, token).json()["warehouse_map"] is None
    put(client, env, {"warehouse_map": False})
    assert stored(env) == {"warehouse_map": False}
    assert fetch(client, token).json()["warehouse_map"] is False
    put(client, env, {"warehouse_map": True})
    assert fetch(client, token).json()["warehouse_map"] is True


# --- version (P-75) --------------------------------------------------------------------------


def test_version_changes_with_content_only(client, env, token):
    v0 = fetch(client, token).json()["version"]
    assert fetch(client, token).json()["version"] == v0
    put(client, env, {"scan_suffix": "tab"})
    v1 = fetch(client, token).json()["version"]
    assert v1 != v0
    put(client, env, {"scan_suffix": "tab"})
    assert fetch(client, token).json()["version"] == v1
    client.patch("/admin/devices/dev1", headers=env.admin, json={"label": "MT67-2"})
    assert fetch(client, token).json()["version"] != v1  # the label is part of it


def test_register_and_state_carry_the_version(client, env, token):
    put(client, env, {"scan_suffix": "tab"})
    version = fetch(client, token).json()["version"]
    assert register(client, env, needs_token=False).json()["config_version"] == version
    assert state(client, env, needs_token=False).json()["config_version"] == version


# --- access ----------------------------------------------------------------------------------


def test_config_needs_the_token_even_while_updates_are_public(client, env, monkeypatch):
    monkeypatch.setattr(config, "CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN", False)
    for token in (None, "not-a-token"):
        r = fetch(client, token)
        assert (r.status_code, r.json()["code"]) == (401, "device_token_required")


def test_revoked_device_gets_no_config(client, env, token):
    client.post("/admin/devices/dev1/revoke", headers=env.admin)
    assert fetch(client, token).status_code == 401


def test_config_is_gated_by_client_version(client, env, token):
    r = client.get("/v2/device/config", headers={"X-Device-Token": token})
    assert r.status_code == 400


def _t85_version(label, **keys):
    """The version as T8.5 computed it, before the map key existed."""
    body = {"label": label, "server_profile": None, "scan_input": None, "scan_suffix": None, **keys}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


def test_an_unset_later_key_leaves_the_version_as_before(client, env, token):
    """The map key (T13.8) joins the version only once set, so no device's version moves
    when the server learns the key."""
    label = device_row(client, env)["label"]
    put(client, env, {"scan_suffix": "tab"})
    assert fetch(client, token).json()["version"] == _t85_version(label, scan_suffix="tab")
    put(client, env, {"scan_suffix": "tab", "warehouse_map": True})
    assert fetch(client, token).json()["version"] != _t85_version(label, scan_suffix="tab")
