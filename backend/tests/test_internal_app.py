"""T24.3: the internal app, redeem and introspect (UNIFIED_LOGIN_SPEC F1, F2, F4, F6, §5)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from fake_redis import FakeRedis
from src.permissions import Perm
from src.services import handoff_service, service_key_service as svc

AUD = handoff_service.ROUTERS_AUDIENCE
BACKEND = Path(__file__).resolve().parents[1]


class Sessions:
    """Users and live sessions, standing in for ``queries.session_user``."""

    def __init__(self):
        self.live: dict[tuple[str, str], SimpleNamespace] = {}

    def add(self, username, sid, scope="admin", language=None):
        self.live[(username, sid)] = SimpleNamespace(
            username=username, scope=scope, language=language
        )

    def session_user(self, username, sid):
        return self.live.get((username, sid))


@pytest.fixture
def env(monkeypatch):
    redis = FakeRedis()
    monkeypatch.setattr(handoff_service, "redis_mgr", redis)
    monkeypatch.setattr(svc, "redis_mgr", redis)
    sessions = Sessions()
    monkeypatch.setattr(handoff_service.queries, "session_user", sessions.session_user)
    keys = {}

    def check_key(token):
        return keys.get(token)

    monkeypatch.setattr(svc, "check_key", check_key)
    monkeypatch.setattr(svc.queries, "touch_service_key", lambda key_id, now=None: None)

    def add_key(token, scopes, audience=AUD, key_id="aaaaaaaaaaaa"):
        keys[token] = svc.ServiceCaller(
            key_id=key_id, name="routers", audience=audience, scopes=frozenset(scopes)
        )
        return {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr(
        handoff_service,
        "get_config_value",
        lambda key, default=None: (
            "https://routers.example" if key == "ROUTERS_CONSOLE_URL" else default
        ),
    )
    from src.internal_app import app

    return SimpleNamespace(client=TestClient(app), redis=redis, sessions=sessions, add_key=add_key)


ALL = (svc.SCOPE_HANDOFF_REDEEM, svc.SCOPE_INTROSPECT)


async def _issue(username="boss", sid="sid-1", scope="admin"):
    user = SimpleNamespace(username=username, scope=scope)
    return (await handoff_service.issue(user, sid))["code"]


def _code(env, **kw):
    import asyncio

    return asyncio.run(_issue(**kw))


# ------------------------------------------------------------------------------ redeem
def test_redeem_once(env):
    env.sessions.add("boss", "sid-1", language="en")
    headers = env.add_key("good", ALL)
    code = _code(env)
    response = env.client.post(
        "/internal/auth/handoff/redeem", json={"code": code}, headers=headers
    )
    assert response.status_code == 200
    assert response.json() == {"sub": "boss", "sid": "sid-1", "lang": "en", "routers_role": "admin"}
    again = env.client.post("/internal/auth/handoff/redeem", json={"code": code}, headers=headers)
    assert again.status_code == 400
    assert again.json() == {"detail": "Invalid or expired code", "code": "invalid_code"}


def test_redeem_language_defaults_to_indonesian(env):
    env.sessions.add("boss", "sid-1", language=None)
    headers = env.add_key("good", ALL)
    body = env.client.post(
        "/internal/auth/handoff/redeem", json={"code": _code(env)}, headers=headers
    ).json()
    assert body["lang"] == "id"


@pytest.mark.parametrize("case", ["expired", "unknown", "audience", "logged_out", "permission"])
def test_redeem_refusals_are_all_invalid_code(env, monkeypatch, case):
    env.sessions.add("boss", "sid-1")
    audience = "routers.bakingholic:production" if case == "audience" else AUD
    headers = env.add_key("good", ALL, audience=audience)
    code = _code(env)
    if case == "expired":
        env.redis.advance(61)
    elif case == "unknown":
        code = "not-a-code"
    elif case == "logged_out":
        env.sessions.live.clear()
    elif case == "permission":
        env.sessions.live[("boss", "sid-1")].scope = "client"
    response = env.client.post(
        "/internal/auth/handoff/redeem", json={"code": code}, headers=headers
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_code"


def test_a_wrong_audience_still_uses_the_code_up(env):
    env.sessions.add("boss", "sid-1")
    other = env.add_key("other", ALL, audience="something-else", key_id="bbbbbbbbbbbb")
    good = env.add_key("good", ALL)
    code = _code(env)
    assert (
        env.client.post(
            "/internal/auth/handoff/redeem", json={"code": code}, headers=other
        ).status_code
        == 400
    )
    assert (
        env.client.post(
            "/internal/auth/handoff/redeem", json={"code": code}, headers=good
        ).status_code
        == 400
    )


def test_redeem_lockout_per_key(env):
    headers = env.add_key("good", ALL)
    for _ in range(handoff_service.REDEEM_FAIL_LIMIT):
        assert (
            env.client.post(
                "/internal/auth/handoff/redeem", json={"code": "x"}, headers=headers
            ).status_code
            == 400
        )
    response = env.client.post("/internal/auth/handoff/redeem", json={"code": "x"}, headers=headers)
    assert response.status_code == 429


def test_redeem_needs_its_scope(env):
    env.sessions.add("boss", "sid-1")
    headers = env.add_key("introspect-only", (svc.SCOPE_INTROSPECT,))
    response = env.client.post(
        "/internal/auth/handoff/redeem", json={"code": _code(env)}, headers=headers
    )
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_service_key"


def test_redis_down_is_503(env):
    headers = env.add_key("good", ALL)
    env.redis.broken = True
    response = env.client.post("/internal/auth/handoff/redeem", json={"code": "x"}, headers=headers)
    assert response.status_code == 503
    assert response.json()["code"] == "service_auth_unavailable"


# ------------------------------------------------------------------------------ introspect
def test_introspect_active(env):
    env.sessions.add("boss", "sid-1", scope="dev")
    headers = env.add_key("good", ALL)
    response = env.client.post(
        "/internal/auth/introspect", json={"sid": "sid-1", "sub": "boss"}, headers=headers
    )
    assert response.json() == {"active": True, "routers_role": "admin"}


def test_introspect_view_role(env, monkeypatch):
    from src import permissions

    monkeypatch.setitem(permissions.ROLE_PERMISSIONS, "viewer", frozenset({Perm.ROUTERS_VIEW}))
    env.sessions.add("eve", "sid-9", scope="viewer")
    headers = env.add_key("good", ALL)
    response = env.client.post(
        "/internal/auth/introspect", json={"sid": "sid-9", "sub": "eve"}, headers=headers
    )
    assert response.json() == {"active": True, "routers_role": "view"}


@pytest.mark.parametrize("case", ["unknown_sid", "other_sub", "client"])
def test_introspect_negative_is_always_the_same(env, case):
    env.sessions.add("boss", "sid-1", scope="client" if case == "client" else "admin")
    headers = env.add_key("good", ALL)
    body = {"sid": "nope" if case == "unknown_sid" else "sid-1", "sub": "boss"}
    if case == "other_sub":
        body["sub"] = "someone"
    response = env.client.post("/internal/auth/introspect", json=body, headers=headers)
    assert response.status_code == 200
    assert response.json() == {"active": False, "routers_role": None}


def test_introspect_needs_its_scope(env):
    headers = env.add_key("redeem-only", (svc.SCOPE_HANDOFF_REDEEM,))
    response = env.client.post(
        "/internal/auth/introspect", json={"sid": "s", "sub": "u"}, headers=headers
    )
    assert response.status_code == 401


# ------------------------------------------------------------------------------ the two apps
def test_the_main_app_has_no_internal_route():
    from src.main import app

    assert not [p for p in app.openapi()["paths"] if p.startswith("/internal")]
    client = TestClient(app)
    assert (
        client.post("/internal/auth/introspect", json={"sid": "s", "sub": "u"}).status_code == 404
    )


def test_the_internal_app_has_only_internal_routes_and_no_docs():
    from src.internal_app import app

    assert sorted(app.openapi()["paths"]) == [
        "/internal/auth/handoff/redeem",
        "/internal/auth/introspect",
    ]
    client = TestClient(app)
    assert client.get("/healthz").json() == {"status": "ok"}
    for path in ("/docs", "/redoc", "/openapi.json", "/auth/admin", "/meta"):
        assert client.get(path).status_code == 404, path


def test_the_internal_app_builds_no_singletons_and_no_background_task():
    """Importing it must not build the key manager (signing keys on disk) or other singletons,
    and its lifespan starts nothing (spec F1, P-335)."""
    code = (
        "import sys, asyncio\n"
        "import src.internal_app as m\n"
        "bad = [k for k in sys.modules if k.startswith('src.services.managers') or k == 'src.main']\n"
        "assert not bad, bad\n"
        "m.enforce_internal_startup_rules = lambda: None\n"
        "async def run():\n"
        "    before = asyncio.all_tasks()\n"
        "    async with m.lifespan(m.app):\n"
        "        assert asyncio.all_tasks() == before\n"
        "asyncio.run(run())\n"
        "print('ok')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith("ok")


def test_the_internal_guard_skips_only_the_admin_password():
    from dataclasses import replace

    from src.settings_guard import GuardInputs, collect_violations

    prod = GuardInputs(
        app_env="production",
        admin_password=None,
        cors_origins=None,
        cors_origin_regex=None,
        mock_order_bypass=False,
        database_url="sqlite:///x.db",
        redis_url="redis://redis:6379/0",
        retention_days=30,
    )
    main = collect_violations(prod)
    internal = collect_violations(replace(prod, check_admin_password=False))
    assert any("ADMIN_PASSWORD" in p for p in main)
    assert not any("ADMIN_PASSWORD" in p for p in internal)
    assert any("DATABASE_URL" in p for p in internal)
    assert any("REDIS_URL" in p for p in internal)
