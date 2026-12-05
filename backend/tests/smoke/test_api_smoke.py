"""API smoke test against a running backend (IMPLEMENTATION_PLAN T14.5, spec WS6).

Not part of the default run: marked ``smoke`` and deselected by ``addopts``. The CI job
``integration`` (manual, or the PR label ``run-integration``) starts PostgreSQL, Redis and
Uvicorn, then runs::

    SMOKE_BASE_URL=http://127.0.0.1:8000 SMOKE_ADMIN_USERNAME=admin SMOKE_ADMIN_PASSWORD=... \\
        uv run python -m pytest -m smoke --no-cov

It only reads: no Shopee call (``/shopee/orders`` would sync), no writes.
"""

from __future__ import annotations

import os

import httpx
import pytest

pytestmark = pytest.mark.smoke

BASE_URL = os.environ.get("SMOKE_BASE_URL", "")

# One read per main area of the console, as the admin.
ADMIN_READS = [
    "/admin/me",
    "/admin/users",
    "/admin/devices",
    "/admin/login-requests",
    "/admin/tasks",
    "/admin/order-tasks",
    "/admin/history/days",
    "/admin/stock-changes",
    "/admin/bom/headers",
]


@pytest.fixture(scope="module")
def client():
    if not BASE_URL:
        pytest.skip("SMOKE_BASE_URL not set: the smoke test needs a running backend")
    with httpx.Client(base_url=BASE_URL, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def admin_headers(client: httpx.Client) -> dict[str, str]:
    response = client.post(
        "/auth/admin",
        json={
            "username": os.environ["SMOKE_ADMIN_USERNAME"],
            "password": os.environ["SMOKE_ADMIN_PASSWORD"],
        },
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_meta_answers_without_login(client: httpx.Client):
    for path in ("/meta", "/v2/meta"):
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
    assert response.json()["client_contract"] == {"min": 1, "max": 2}


def test_jwks_publishes_a_signing_key(client: httpx.Client):
    keys = client.get("/.well-known/jwks.json").json()["keys"]
    assert keys and all(k["kty"] == "RSA" for k in keys)


def test_admin_routes_refuse_without_a_token(client: httpx.Client):
    assert client.get("/admin/users").status_code == 401


def test_a_wrong_password_is_refused(client: httpx.Client):
    response = client.post(
        "/auth/admin",
        json={"username": os.environ["SMOKE_ADMIN_USERNAME"], "password": "not-the-password"},
    )
    assert response.status_code == 401


@pytest.mark.parametrize("path", ADMIN_READS)
def test_admin_reads(client: httpx.Client, admin_headers: dict[str, str], path: str):
    response = client.get(path, headers=admin_headers)
    assert response.status_code == 200, (path, response.text)
