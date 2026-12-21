"""T24.1: sister-service keys (UNIFIED_LOGIN_SPEC F3, P-332, P-333, P-336)."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fake_redis import FakeRedis
from src.exceptions import CodedHTTPException
from src.services import service_key_service as svc

AUD = "routers.bakingholic:development"


class Store:
    """In-memory stand-in for the service-key queries."""

    def __init__(self):
        self.rows: dict[str, SimpleNamespace] = {}
        self.touched: list[str] = []
        self.audit: list[dict] = []

    def add_service_key(self, key_id, name, secret_hash, audience, scopes):
        row = SimpleNamespace(
            id=key_id,
            name=name,
            secret_hash=secret_hash,
            audience=audience,
            scopes=list(scopes),
            created_at=datetime.now(UTC),
            last_used_at=None,
            revoked_at=None,
        )
        self.rows[key_id] = row
        return row

    def get_service_key(self, key_id):
        return self.rows.get(key_id)

    def list_service_keys(self):
        return list(self.rows.values())

    def revoke_service_key(self, key_id):
        row = self.rows.get(key_id)
        if row is None or row.revoked_at is not None:
            return False
        row.revoked_at = datetime.now(UTC)
        return True

    def touch_service_key(self, key_id, now=None):
        self.touched.append(key_id)

    def record_audit(self, actor, action, **kwargs):
        self.audit.append({"actor": actor, "action": action, **kwargs})


@pytest.fixture
def store(monkeypatch):
    s = Store()
    for name in (
        "add_service_key",
        "get_service_key",
        "list_service_keys",
        "revoke_service_key",
        "touch_service_key",
        "record_audit",
    ):
        monkeypatch.setattr(svc.queries, name, getattr(s, name))
    return s


@pytest.fixture
def redis(monkeypatch):
    r = FakeRedis()
    monkeypatch.setattr(svc, "redis_mgr", r)
    return r


def _key(scopes=(svc.SCOPE_INTROSPECT,)):
    return svc.create_key("routers", AUD, list(scopes))


# ------------------------------------------------------------------------------ format
def test_new_key_format_and_parse():
    key_id, secret, full = svc.new_key()
    assert full == f"ocs_{key_id}.{secret}"
    assert len(key_id) == svc.ID_LENGTH and set(key_id) <= set(svc._ID_ALPHABET)
    assert svc.parse_key(full) == (key_id, secret)


@pytest.mark.parametrize(
    "token",
    [
        "",
        "ocs_",
        "rt_abcdefghijkl.secret",
        "ocs_abcdefghijkl",
        "ocs_abcdefghijkl.",
        "ocs_short.secret",
        "ocs_ABCDEFGHIJKL.secret",
        "ocs_abcdefghijk1.secret",
    ],
)
def test_parse_refuses_malformed(token):
    assert svc.parse_key(token) is None


def test_only_the_hash_is_stored(store):
    key_id, full = _key()
    row = store.rows[key_id]
    secret = full.split(".", 1)[1]
    assert secret not in row.secret_hash
    assert row.secret_hash == svc.hash_secret(secret)
    assert row.audience == AUD and row.scopes == [svc.SCOPE_INTROSPECT]


def test_create_refuses_unknown_or_no_scope(store):
    with pytest.raises(ValueError, match="unknown scope"):
        svc.create_key("routers", AUD, ["console"])
    with pytest.raises(ValueError, match="at least one"):
        svc.create_key("routers", AUD, [])
    assert store.rows == {}


# ------------------------------------------------------------------------------ check
def test_check_key(store):
    key_id, full = _key()
    caller = svc.check_key(full)
    assert caller is not None
    assert (caller.key_id, caller.name, caller.audience) == (key_id, "routers", AUD)
    assert svc.check_key(full[:-1] + ("A" if full[-1] != "A" else "B")) is None
    assert svc.check_key("ocs_aaaaaaaaaaaa.whatever") is None
    store.revoke_service_key(key_id)
    assert svc.check_key(full) is None


# ------------------------------------------------------------------------------ authenticate
async def _auth(header, scope=svc.SCOPE_INTROSPECT, address="10.0.0.9"):
    return await svc.authenticate(header, scope, address)


@pytest.mark.asyncio
async def test_authenticate_accepts_and_touches(store, redis):
    key_id, full = _key()
    caller = await _auth(f"Bearer {full}")
    assert caller.key_id == key_id
    assert store.touched == [key_id]
    caller = await _auth(f"bearer {full}")  # scheme is case-insensitive
    assert caller.key_id == key_id


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["none", "basic", "garbage", "wrong_secret", "revoked", "scope"])
async def test_every_refusal_is_the_same_401(store, redis, case):
    key_id, full = _key()
    header = {
        "none": None,
        "basic": f"Basic {full}",
        "garbage": "Bearer nope",
        "wrong_secret": f"Bearer ocs_{key_id}.wrong",
        "revoked": f"Bearer {full}",
        "scope": f"Bearer {full}",
    }[case]
    if case == "revoked":
        store.revoke_service_key(key_id)
    scope = svc.SCOPE_HANDOFF_REDEEM if case == "scope" else svc.SCOPE_INTROSPECT
    with pytest.raises(CodedHTTPException) as exc:
        await _auth(header, scope)
    assert exc.value.status_code == 401
    assert exc.value.code == "invalid_service_key"
    assert exc.value.detail == "Invalid service key"
    assert store.touched == []


@pytest.mark.asyncio
async def test_lockout_after_limit_per_address(store, redis):
    _, full = _key()
    for _ in range(svc.AUTH_FAIL_LIMIT):
        with pytest.raises(CodedHTTPException) as exc:
            await _auth("Bearer ocs_aaaaaaaaaaaa.x")
        assert exc.value.status_code == 401
    with pytest.raises(CodedHTTPException) as exc:
        await _auth(f"Bearer {full}")  # even a good key, from the locked address
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == str(svc.AUTH_LOCK_SECONDS)
    assert (await _auth(f"Bearer {full}", address="10.0.0.10")).name == "routers"
    redis.advance(svc.AUTH_LOCK_SECONDS + 1)
    assert (await _auth(f"Bearer {full}")).name == "routers"


@pytest.mark.asyncio
async def test_redis_down_fails_closed(store, redis):
    _, full = _key()
    redis.broken = True
    with pytest.raises(CodedHTTPException) as exc:
        await _auth(f"Bearer {full}")
    assert exc.value.status_code == 503
    assert exc.value.code == "service_auth_unavailable"


# ------------------------------------------------------------------------------ CLI
def test_cli_create_list_revoke(store, capsys):
    from scripts import create_service_key as cli

    out = cli.main(
        ["--name", "routers", "--scope", "auth.introspect", "--scope", "auth.handoff.redeem"]
    )
    (key_id,) = store.rows
    full = out.splitlines()[-1]
    assert full.startswith(f"ocs_{key_id}.")
    assert store.audit[-1] == {
        "actor": "cli",
        "action": "service_key.create",
        "target": key_id,
        "inputs": {
            "name": "routers",
            "audience": cli.ROUTERS_AUDIENCE,
            "scopes": ["auth.handoff.redeem", "auth.introspect"],
        },
    }
    assert full not in str(store.audit)

    listed = cli.main(["--list"])
    assert key_id in listed and "live" in listed
    assert full.split(".", 1)[1] not in listed

    assert cli.main(["--revoke", key_id]) == f"service key {key_id} revoked"
    assert store.audit[-1]["action"] == "service_key.revoke"
    assert store.audit[-1]["ok"] is True
    with pytest.raises(SystemExit):
        cli.main(["--revoke", key_id])
    assert store.audit[-1]["ok"] is False


def test_cli_needs_a_known_scope(store):
    from scripts import create_service_key as cli

    with pytest.raises(SystemExit):
        cli.main(["--name", "routers"])
    with pytest.raises(SystemExit):
        cli.main(["--name", "routers", "--scope", "console"])  # argparse choices
    assert store.rows == {}
