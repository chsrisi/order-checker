"""T10.7: the worker's language (V2_LOCALIZATION_DELTA rounds 4-5, P-39, P-40, P-43)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.exceptions import DomainException
from src.models import User, UserResponse, resolved_language
from src.services import auth_service, queries

V2_HEADERS = {"X-Client-Version": "1"}


def test_access_token_carries_the_language():
    token = auth_service.create_access_token("op", "sid-1", language="en")
    assert auth_service.verify_access_token(token)["lang"] == "en"


def test_access_token_language_defaults_to_indonesian():
    token = auth_service.create_access_token("op", "sid-1")
    assert auth_service.verify_access_token(token)["lang"] == "id"


@pytest.mark.parametrize(
    "stored, expected", [("en", "en"), ("id", "id"), (None, "id"), ("fr", "id")]
)
def test_get_tokens_puts_the_resolved_language_in_the_claim(monkeypatch, stored, expected):
    """Every token path goes through get_tokens, so this covers them all (P-40)."""
    expires = datetime.now(UTC) + timedelta(hours=1)
    monkeypatch.setattr(
        auth_service, "create_refresh_token", lambda u, sid: ("refresh", "jti", expires)
    )
    monkeypatch.setattr(auth_service.queries, "create_session", lambda **_: None)
    user = SimpleNamespace(username="op", scope="client", language=stored)
    tokens = auth_service.get_tokens(user)
    assert auth_service.verify_access_token(tokens["access_token"])["lang"] == expected


def test_resolved_language_and_user_response():
    assert resolved_language(None) == "id"
    assert resolved_language("en") == "en"
    assert (
        UserResponse.model_validate(
            SimpleNamespace(username="a", scope="client", language=None)
        ).language
        == "id"
    )


@pytest.fixture
def no_ws(monkeypatch):
    monkeypatch.setattr(auth_service.conn_mgr, "broadcast", AsyncMock())


@pytest.mark.asyncio
async def test_set_language_stores_and_tells_admins(monkeypatch, no_ws):
    calls = []

    def fake(username, language, *, client_only):
        calls.append((username, language, client_only))
        return SimpleNamespace(username=username, scope="client", language=language)

    monkeypatch.setattr(auth_service.queries, "set_user_language", fake)
    user = await auth_service.set_language("op", "en", client_only=True)
    assert user.language == "en"
    assert calls == [("op", "en", True)]
    auth_service.conn_mgr.broadcast.assert_awaited()


@pytest.mark.asyncio
async def test_set_language_unknown_account_is_404_with_code(monkeypatch, no_ws):
    monkeypatch.setattr(auth_service.queries, "set_user_language", lambda *a, **k: None)
    with pytest.raises(DomainException) as exc:
        await auth_service.set_language("ghost", "en", client_only=True)
    assert exc.value.status_code == 404
    assert exc.value.code == "worker_not_found"
    assert exc.value.params == {"username": "ghost"}


@pytest.fixture
def as_user(monkeypatch, no_ws):
    """Log in as a user of the given scope; ``set_user_language`` records its calls."""
    from src.main import app

    calls = []

    def fake(username, language, *, client_only):
        calls.append((username, language, client_only))
        if username == "ghost":
            return None
        return SimpleNamespace(username=username, scope="client", language=language)

    monkeypatch.setattr(queries, "set_user_language", fake)

    def login(username="op", scope="client"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username=username, password_hash="x", scope=scope
        )
        return TestClient(app), calls

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_v2_worker_sets_their_own_language(as_user):
    client, calls = as_user("op")
    response = client.put("/v2/me/language", json={"language": "en"}, headers=V2_HEADERS)
    assert response.status_code == 200
    assert response.json() == {"username": "op", "scope": "client", "language": "en"}
    assert calls == [("op", "en", False)]


def test_v2_own_language_needs_the_client_version(as_user):
    client, calls = as_user("op")
    assert client.put("/v2/me/language", json={"language": "en"}).status_code == 400
    assert calls == []


@pytest.mark.parametrize("body", [{"language": "fr"}, {"language": None}, {}])
def test_v2_own_language_rejects_other_values(as_user, body):
    client, calls = as_user("op")
    assert client.put("/v2/me/language", json=body, headers=V2_HEADERS).status_code == 422
    assert calls == []


def test_v2_own_language_needs_a_login():
    from src.main import app

    response = TestClient(app).put("/v2/me/language", json={"language": "en"}, headers=V2_HEADERS)
    assert response.status_code == 401


def test_admin_sets_a_workers_language(as_user):
    client, calls = as_user("boss", "admin")
    response = client.put("/admin/users/op/language", json={"language": "en"})
    assert response.status_code == 200
    assert response.json()["language"] == "en"
    assert calls == [("op", "en", True)]


def test_admin_set_language_of_unknown_worker_is_404(as_user):
    client, _ = as_user("boss", "admin")
    response = client.put("/admin/users/ghost/language", json={"language": "en"})
    assert response.status_code == 404
    assert response.json()["code"] == "worker_not_found"


def test_operator_cannot_set_anyone_elses_language(as_user):
    client, calls = as_user("op")
    assert client.put("/admin/users/other/language", json={"language": "en"}).status_code == 403
    assert client.put("/admin/me/language", json={"language": "en"}).status_code == 403
    assert calls == []


def test_admin_sets_their_own_language(as_user):
    client, calls = as_user("boss", "admin")
    response = client.put("/admin/me/language", json={"language": "en"})
    assert response.status_code == 200
    assert calls == [("boss", "en", False)]


@pytest.mark.parametrize("path", ["/meta", "/v2/meta"])
def test_meta_announces_worker_language(path):
    from src.main import app

    assert TestClient(app).get(path).json()["features"]["worker_language"] is True
