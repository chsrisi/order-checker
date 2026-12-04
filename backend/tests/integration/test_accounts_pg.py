"""T11.3 on PostgreSQL: the dev role, admin accounts, the audit log and the scope CHECK
(DEV_SCOPE_DELTA DQ2-DQ4, DQ13; P-48, P-50, P-51, P-55)."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from scripts import create_account as cli
from src.models import User
from src.services import account_service, auth_service, queries
from src.services.auth_service import verify_password

from .factories import add_user

PW = "a-long-enough-password"


@pytest.fixture
def accounts(pg_session_factory, monkeypatch):
    monkeypatch.setattr(account_service.conn_mgr, "disconnect_user", AsyncMock(return_value=0))
    monkeypatch.setattr(account_service, "seeded_admin", lambda: "admin")
    with pg_session_factory() as db:
        add_user(db, "admin", scope="admin")
        add_user(db, "boss", scope="admin")
        add_user(db, "maint", scope="dev")
        add_user(db, "ana")
        db.commit()


def _session(username, sid):
    queries.create_session(username, f"jti-{sid}", datetime.now(UTC) + timedelta(days=1), sid)
    return sid


def test_scope_check_refuses_other_roles(accounts, pg_session_factory):
    with pg_session_factory() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE auth.users SET scope = 'root' WHERE username = 'ana'"))
            db.flush()


# --- scripts.create_account (P-55) ---


def prompts(*answers):
    it = iter(answers)
    return lambda _prompt: next(it)


def test_cli_creates_a_dev_and_audits_it(accounts):
    assert "created" in cli.main(["chris", "--role", "dev"], prompt=prompts(PW, PW))
    user = queries.get_user_data("chris")
    assert user.scope == "dev" and verify_password(PW, user.password_hash)
    row = queries.list_audit()[0]
    assert (row.actor, row.action, row.target, row.ok) == (
        "cli",
        "account.create.dev",
        "chris",
        True,
    )
    assert row.inputs is None  # never the password


def test_cli_refuses_an_existing_account_and_mismatched_passwords(accounts):
    with pytest.raises(SystemExit, match="exists"):
        cli.main(["boss", "--role", "admin"], prompt=prompts(PW, PW))
    with pytest.raises(SystemExit, match="differ"):
        cli.main(["newbie", "--role", "admin"], prompt=prompts(PW, PW + "x"))
    with pytest.raises(SystemExit, match="12"):
        cli.main(["newbie", "--role", "admin"], prompt=prompts("short", "short"))
    assert queries.get_user_data("newbie") is None


def test_cli_reset_needs_the_same_role_and_ends_sessions(accounts):
    _session("maint", "m-1")
    with pytest.raises(SystemExit, match="is 'dev'"):
        cli.main(["maint", "--role", "admin", "--reset"], prompt=prompts(PW, PW))
    with pytest.raises(SystemExit, match="No account"):
        cli.main(["ghost", "--role", "dev", "--reset"], prompt=prompts(PW, PW))
    assert "reset" in cli.main(["maint", "--role", "dev", "--reset"], prompt=prompts(PW, PW))
    assert verify_password(PW, queries.get_user_data("maint").password_hash)
    assert queries.get_user_for_session("maint", "m-1") is None


# --- the console, as a dev ---


@pytest.fixture
def as_user(accounts):
    from src.main import app

    def login(username):
        user = queries.get_user_data(username)
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username=user.username, password_hash="x", scope=user.scope
        )
        return TestClient(app)

    yield login
    from src.main import app

    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_dev_lists_console_accounts_only(as_user):
    response = as_user("maint").get("/admin/dev/accounts")
    assert response.status_code == 200
    assert [u["username"] for u in response.json()] == ["admin", "boss", "maint"]


def test_dev_creates_resets_and_removes_an_admin(as_user):
    client = as_user("maint")
    assert (
        client.post("/admin/dev/accounts", json={"username": "cara", "password": PW}).status_code
        == 201
    )
    assert queries.get_user_data("cara").scope == "admin"
    assert (
        client.post("/admin/dev/accounts", json={"username": "cara", "password": PW}).json()["code"]
        == "username_taken"
    )

    _session("cara", "c-1")
    assert (
        client.post("/admin/dev/accounts/cara/password", json={"password": PW + "2"}).status_code
        == 204
    )
    assert queries.get_user_for_session("cara", "c-1") is None

    assert client.delete("/admin/dev/accounts/cara").status_code == 204
    assert queries.get_user_data("cara") is None

    actions = [(r.action, r.target, r.ok) for r in reversed(queries.list_audit())]
    assert actions == [
        ("account.create.admin", "cara", True),
        ("account.create.admin", "cara", False),
        ("account.reset.admin", "cara", True),
        ("account.remove.admin", "cara", True),
    ]
    assert all(r.actor == "maint" for r in queries.list_audit())


def test_console_never_creates_or_touches_a_dev(as_user):
    client = as_user("maint")
    assert (
        client.post("/admin/dev/accounts/maint/password", json={"password": PW}).json()["code"]
        == "account_not_found"
    )
    assert client.delete("/admin/dev/accounts/maint").json()["code"] == "account_is_you"
    assert (
        client.delete("/admin/dev/accounts/ana").json()["code"] == "account_not_found"
    )  # a worker
    assert queries.get_user_data("ana") is not None


def test_the_seeded_admin_can_be_reset_not_removed(as_user):
    client = as_user("maint")
    assert client.delete("/admin/dev/accounts/admin").json()["code"] == "account_seeded"
    assert (
        client.post("/admin/dev/accounts/admin/password", json={"password": PW}).status_code == 204
    )


def test_weak_passwords_and_bad_names_are_refused(as_user):
    client = as_user("maint")
    assert (
        client.post("/admin/dev/accounts", json={"username": "x y", "password": PW}).json()["code"]
        == "invalid_username"
    )
    response = client.post("/admin/dev/accounts", json={"username": "xy", "password": "short"})
    assert (response.status_code, response.json()["code"]) == (422, "password_too_short")


def test_audit_pages_back(as_user):
    for n in range(3):
        queries.record_audit("cli", "test", target=str(n))
    client = as_user("maint")
    first = client.get("/admin/dev/audit?limit=2").json()
    assert [r["target"] for r in first] == ["2", "1"]
    rest = client.get(f"/admin/dev/audit?limit=2&before={first[-1]['id']}").json()
    assert [r["target"] for r in rest] == ["0"]


def test_admins_reach_none_of_it(as_user):
    client = as_user("boss")
    assert client.get("/admin/dev/accounts").status_code == 403
    assert client.get("/admin/dev/audit").status_code == 403
    assert (
        client.post("/admin/dev/accounts", json={"username": "z", "password": PW}).status_code
        == 403
    )


# --- P-50: an admin never sees or touches a dev ---


@pytest.mark.asyncio
async def test_admin_worker_actions_skip_the_dev(accounts, monkeypatch):
    monkeypatch.setattr(auth_service.conn_mgr, "broadcast", AsyncMock())
    monkeypatch.setattr(auth_service.conn_mgr, "disconnect_user", AsyncMock(return_value=0))
    assert [u.username for u in queries.get_all_user_data()] == ["ana"]
    for call in (
        auth_service.delete_user("maint"),
        auth_service.admin_reset_password("maint", PW),
        auth_service.admin_logout_user("maint"),
        auth_service.set_language("maint", "en", client_only=True),
    ):
        with pytest.raises(Exception) as exc:
            await call
        assert getattr(exc.value, "status_code", None) == 404
    assert queries.get_user_data("maint") is not None


@pytest.mark.asyncio
async def test_a_dev_logs_in_to_the_console(accounts, monkeypatch):
    monkeypatch.setattr(auth_service, "verify_password", lambda plain, hashed: True)
    from src.permissions import Perm

    tokens = await auth_service.login_throttled("maint", "pw", required_permission=Perm.CONSOLE)
    assert auth_service.verify_access_token(tokens["access_token"])["sub"] == "maint"
