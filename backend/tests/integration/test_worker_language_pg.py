"""T10.7: the worker's language on PostgreSQL: the column, its CHECK, and the ``lang`` claim on
every way a token pair is issued (V2_LOCALIZATION_DELTA LQ15, P-40)."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from src.permissions import Perm
from src.models import Device
from src.services import auth_service, device_service, queries

from .factories import add_user


def lang(tokens: dict) -> str:
    return auth_service.verify_access_token(tokens["access_token"])["lang"]


@pytest.fixture
def users(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "alice")
        add_user(db, "boss", scope="admin")
        db.commit()


def test_new_accounts_have_no_language_and_resolve_to_indonesian(users):
    assert queries.get_user_data("alice").language is None
    assert lang(auth_service.get_tokens(queries.get_user_data("alice"))) == "id"


def test_set_user_language_respects_client_only(users):
    assert queries.set_user_language("alice", "en", client_only=True).language == "en"
    assert queries.set_user_language("boss", "en", client_only=True) is None
    assert queries.get_user_data("boss").language is None
    assert queries.set_user_language("boss", "en", client_only=False).language == "en"
    assert queries.set_user_language("ghost", "en", client_only=False) is None


def test_check_constraint_refuses_other_values(users, pg_session_factory):
    with pg_session_factory() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE auth.users SET language = 'fr' WHERE username = 'alice'"))
            db.flush()


@pytest.mark.asyncio
async def test_password_logins_carry_the_language(users, monkeypatch):
    monkeypatch.setattr(auth_service, "verify_password", lambda plain, hashed: True)
    queries.set_user_language("alice", "en", client_only=True)
    queries.set_user_language("boss", "en", client_only=False)
    assert lang(await auth_service.login_throttled("alice", "pw")) == "en"
    assert (
        lang(await auth_service.login_throttled("boss", "pw", required_permission=Perm.CONSOLE))
        == "en"
    )


def test_refresh_picks_up_a_change(users):
    tokens = auth_service.get_tokens(queries.get_user_data("alice"))
    assert lang(tokens) == "id"
    queries.set_user_language("alice", "en", client_only=True)
    assert lang(auth_service.refresh_tokens(tokens["refresh_token"])) == "en"


def test_device_bound_sessions_carry_the_language(users, pg_session_factory):
    """An approved login request and an admin's direct switch both start here."""
    with pg_session_factory() as db:
        db.add(Device(id="dev1", public_key="k1", status="active"))
        db.commit()
    queries.set_user_language("alice", "en", client_only=True)
    tokens = device_service.start_bound_session(
        queries.get_user_data("alice"), "dev1", None, "scanner"
    )
    assert lang(tokens) == "en"


@pytest.mark.asyncio
async def test_admin_endpoint_end_to_end(users, monkeypatch):
    monkeypatch.setattr(auth_service.conn_mgr, "broadcast", AsyncMock())
    user = await auth_service.set_language("alice", "en", client_only=True)
    assert (user.username, user.language) == ("alice", "en")
    assert [u.language for u in queries.get_all_user_data()] == ["en"]
