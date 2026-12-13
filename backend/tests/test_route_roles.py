"""Who may call each route (T11.2, DEV_SCOPE_DELTA DQ1, P-47).

For every HTTP route of the app this records whether it needs a login and, per role, whether
the route's guard dependencies let that role through. The guards are evaluated directly with a
user of each role (no database, no handler), so the table shows exactly what the permission
checks decide. Checks inside handler bodies are covered by their own tests.

The committed snapshot ``tests/contracts/route_roles.json`` must only change on purpose; a new
route without an entry fails. Regenerate after a deliberate change::

    cd backend && PYTHONPATH=. uv run python tests/test_route_roles.py --write
"""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

from fastapi import HTTPException
from fastapi.routing import APIRoute

from src.models import User
from src.services import auth_service

SNAPSHOT_PATH = Path(__file__).parent / "contracts" / "route_roles.json"
ROLES = ("client", "admin", "dev")


def _dependencies(dependant):
    for dep in dependant.dependencies:
        yield dep
        yield from _dependencies(dep)


def _guards(route):
    """Dependencies that decide on the logged-in user alone: one parameter, ``current_user``."""
    found = []
    for dep in _dependencies(route.dependant):
        call = dep.call
        if call is None or call in (auth_service.get_current_user,):
            continue
        try:
            params = list(inspect.signature(call).parameters)
        except TypeError, ValueError:
            continue
        if params == ["current_user"] and call not in found:
            found.append(call)
    return found


def _needs_login(route) -> bool:
    return any(
        dep.call is auth_service.get_current_principal for dep in _dependencies(route.dependant)
    )


def _allowed(guards, role: str) -> bool:
    user = User(username="u", password_hash="x", scope=role)
    for guard in guards:
        try:
            guard(current_user=user)
        except HTTPException as exc:
            if exc.status_code == 403:
                return False
            raise
    return True


def _routes(routes):
    """Every HTTP route with its effective dependencies. FastAPI 0.139 keeps included routers
    as ``_IncludedRouter`` entries whose ``effective_candidates()`` give the merged routes."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "effective_candidates"):
            for candidate in route.effective_candidates():
                if hasattr(candidate, "effective_candidates"):
                    yield from _routes([candidate])
                elif hasattr(candidate, "dependant") and getattr(candidate, "methods", None):
                    yield candidate


def build_table() -> dict[str, dict[str, bool]]:
    from src.main import app

    table: dict[str, dict[str, bool]] = {}
    for route in _routes(app.routes):
        guards = _guards(route)
        login = _needs_login(route)
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            row = {"login": login}
            for role in ROLES:
                row[role] = login and _allowed(guards, role)
            table[f"{method} {route.path}"] = row
    return dict(sorted(table.items()))


def test_route_roles_match_the_snapshot():
    expected = json.loads(SNAPSHOT_PATH.read_text())
    actual = build_table()
    missing = sorted(set(actual) - set(expected))
    gone = sorted(set(expected) - set(actual))
    changed = sorted(k for k in set(actual) & set(expected) if actual[k] != expected[k])
    assert not (missing or gone or changed), (
        f"new routes without an entry: {missing}\nroutes gone: {gone}\n"
        f"changed: {[(k, expected[k], actual[k]) for k in changed]}\n"
        "Regenerate on purpose: PYTHONPATH=. uv run python tests/test_route_roles.py --write"
    )


def test_every_role_column_is_present():
    for key, row in json.loads(SNAPSHOT_PATH.read_text()).items():
        assert set(row) == {"login", *ROLES}, key


def test_an_unknown_role_gets_nothing():
    """P-47: fail closed. A role missing from ROLE_PERMISSIONS passes only routes with no guard."""
    from src.main import app
    from src.permissions import permissions_of

    assert permissions_of("nobody") == frozenset()
    assert permissions_of(None) == frozenset()
    for route in _routes(app.routes):
        guards = _guards(route)
        if guards:
            assert not _allowed(guards, "nobody"), route.path


def _dev_only(key: str) -> bool:
    """/admin/dev (T11.3), the Shopee tokens (T11.4, DQ5; the IP stays with admins) and the
    marketplace connections (Dev → Marketplaces)."""
    path = key.split(" ", 1)[1]
    return (
        path.startswith("/admin/dev/")
        or path.startswith("/admin/tiktok-connection")
        or path.startswith("/admin/shopee-connection")
        or (path.startswith("/admin/shopee-config") and path != "/admin/shopee-config/ip")
    )


def test_imports_are_for_admins_and_devs():
    """DQ19-DQ20: ``/admin/imports`` is neither dev-only nor for workers."""
    table = json.loads(SNAPSHOT_PATH.read_text())
    rows = {k: v for k, v in table.items() if k.split(" ", 1)[1].startswith("/admin/imports")}
    assert len(rows) == 2
    for key, row in rows.items():
        assert (row["client"], row["admin"], row["dev"]) == (False, True, True), key


def test_dev_is_admin_plus_the_dev_routes():
    """DQ4: a dev does everything an admin does, never orders; only a dev reaches the dev routes."""
    for key, row in build_table().items():
        if not row["login"]:
            continue
        if _dev_only(key):
            assert (row["client"], row["admin"], row["dev"]) == (False, False, True), key
        else:
            assert row["dev"] == row["admin"], key


if __name__ == "__main__":
    if "--write" in sys.argv:
        SNAPSHOT_PATH.write_text(json.dumps(build_table(), indent=2) + "\n")
        print(f"wrote {SNAPSHOT_PATH}")
