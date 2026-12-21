"""T11.2: roles with fixed permissions (DEV_SCOPE_DELTA DQ1, P-47, P-49)."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.exceptions import CodedHTTPException
from src.models import User
from src.permissions import ROLE_PERMISSIONS, Perm, has, permissions_of, roles_with
from src.services import auth_service
from src.services.managers.connection_manager import _reaches


def user(scope):
    return User(username="u", password_hash="x", scope=scope)


def test_the_role_table():
    admin = {
        Perm.CONSOLE,
        Perm.SHOPEE_IP,
        Perm.WAREHOUSE_IMPORT,
        Perm.LABELS_PRINT,
        Perm.ROUTERS_ADMIN,  # T24.1: admins edit routes in routers (UNIFIED_LOGIN_DELTA U1)
    }
    assert ROLE_PERMISSIONS == {
        "client": {Perm.ORDERS_WORK},
        "admin": admin,
        "dev": admin
        | {
            Perm.SHOPEE_CREDENTIALS,
            Perm.ADMINS_MANAGE,
            Perm.AUDIT_READ,
            Perm.LOGS_READ,
            Perm.MARKETPLACE_ALERTS,  # T18.8: technical warnings stay with devs (LQ1)
        },
    }


def test_has_takes_a_user_a_role_name_or_nothing():
    assert has(user("admin"), Perm.CONSOLE)
    assert has("client", Perm.ORDERS_WORK)
    assert has(SimpleNamespace(scope="admin"), Perm.SHOPEE_IP)
    assert not has(user("admin"), Perm.ORDERS_WORK)
    assert not has(None, Perm.CONSOLE)
    assert has("dev", Perm.CONSOLE) and not has("dev", Perm.ORDERS_WORK)
    assert not has("nobody", Perm.CONSOLE)


def test_roles_with():
    assert roles_with(Perm.ORDERS_WORK) == ["client"]
    assert roles_with(Perm.CONSOLE) == ["admin", "dev"]


@pytest.mark.parametrize(
    "perm, role, code",
    [
        (Perm.CONSOLE, "client", "account_not_allowed"),
        (Perm.ORDERS_WORK, "admin", "admin_cannot_work_orders"),
        (Perm.SHOPEE_IP, "client", "account_not_allowed"),
        (Perm.CONSOLE, "nobody", "account_not_allowed"),
    ],
)
def test_require_refuses_with_the_old_codes(perm, role, code):
    with pytest.raises(CodedHTTPException) as exc:
        auth_service.require(perm)(current_user=user(role))
    assert exc.value.status_code == 403
    assert exc.value.code == code


def test_require_lets_the_role_through_and_is_named_for_its_permission():
    guard = auth_service.require(Perm.SHOPEE_CREDENTIALS)
    assert guard(current_user=user("dev")).scope == "dev"
    assert guard.__name__ == "require_shopee_credentials"
    assert auth_service.require_admin.__name__ == "require_console"
    assert auth_service.require_operator.__name__ == "require_orders_work"


def test_admin_broadcasts_reach_every_console_role_and_only_them():
    assert _reaches("admin", "admin")
    assert _reaches("dev", "admin")
    assert not _reaches("client", "admin")
    assert not _reaches(None, "admin")
    assert not _reaches("nobody", "admin")
    assert _reaches("client", "client")  # any other audience still names one role


def test_console_login_needs_the_console_permission(monkeypatch):
    monkeypatch.setattr(auth_service.queries, "get_user_data", lambda name: user("client"))
    with pytest.raises(CodedHTTPException) as exc:
        auth_service.login_user("u", "pw", required_permission=Perm.CONSOLE)
    assert exc.value.status_code == 401  # same answer as a wrong password


@pytest.fixture
def as_role():
    from src.main import app

    def login(scope, language=None):
        account = user(scope)
        account.language = language
        app.dependency_overrides[auth_service.get_current_user] = lambda: account
        return TestClient(app)

    yield login
    from src.main import app

    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_admin_me_lists_the_permissions(as_role):
    response = as_role("admin", "en").get("/admin/me")
    assert response.status_code == 200
    assert response.json() == {
        "username": "u",
        "scope": "admin",
        "language": "en",
        "permissions": [
            "console",
            "labels.print",
            "routers.admin",
            "shopee.ip",
            "warehouse.import",
        ],
    }


def test_admin_me_is_console_only(as_role):
    assert as_role("client").get("/admin/me").status_code == 403


def test_permissions_of_is_sorted_by_the_endpoint():
    assert sorted(permissions_of("dev")) == [
        "admins.manage",
        "audit.read",
        "console",
        "labels.print",
        "logs.read",
        "marketplace.alerts",
        "routers.admin",
        "shopee.credentials",
        "shopee.ip",
        "warehouse.import",
    ]


def test_routers_permissions_and_role():
    """T24.1, P-331: admin and dev get routers.admin; routers.view exists with no role (Q-R1)."""
    from src.permissions import routers_role

    assert roles_with(Perm.ROUTERS_ADMIN) == ["admin", "dev"]
    assert roles_with(Perm.ROUTERS_VIEW) == []
    assert routers_role("admin") == routers_role("dev") == "admin"
    assert routers_role("client") is None and routers_role(None) is None


def test_routers_role_view_and_admin_wins(monkeypatch):
    from src import permissions

    monkeypatch.setitem(permissions.ROLE_PERMISSIONS, "viewer", frozenset({Perm.ROUTERS_VIEW}))
    monkeypatch.setitem(
        permissions.ROLE_PERMISSIONS, "both", frozenset({Perm.ROUTERS_VIEW, Perm.ROUTERS_ADMIN})
    )
    assert permissions.routers_role("viewer") == "view"
    assert permissions.routers_role("both") == "admin"
