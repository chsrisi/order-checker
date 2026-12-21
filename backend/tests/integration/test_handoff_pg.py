"""T24.3: the read-only session check behind introspect and redeem (P-337, spec F2)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from src.models import AuthSession
from src.services import handoff_service, queries

from .factories import add_user

LATER = timedelta(hours=1)


def _login(username, sid, jti):
    queries.create_session(username, jti, datetime.now(UTC) + LATER, sid)


def test_session_status_is_read_only(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "boss", scope="admin")
        db.commit()
    _login("boss", "sid-1", "j1")
    old = datetime.now(UTC) - timedelta(hours=2)  # stale: get_user_for_session would update it
    with pg_session_factory() as db:
        db.execute(update(AuthSession).values(last_seen_at=old))
        db.commit()
    state = handoff_service.session_status("boss", "sid-1")
    assert (state.username, state.sid, state.routers_role) == ("boss", "sid-1", "admin")
    with pg_session_factory() as db:
        seen = db.execute(select(AuthSession.last_seen_at)).scalar_one()
    assert seen == old


def test_session_status_negative_cases(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "boss", scope="admin")
        add_user(db, "op", scope="client")
        db.commit()
    _login("boss", "sid-1", "j1")
    _login("op", "sid-2", "j2")
    assert handoff_service.session_status("boss", "nope") is None
    assert handoff_service.session_status("op", "sid-1") is None  # sid of another user
    assert handoff_service.session_status("op", "sid-2").routers_role is None
    queries.revoke_session("sid-1")
    assert handoff_service.session_status("boss", "sid-1") is None


def test_an_expired_session_is_not_live(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "boss", scope="dev")
        db.commit()
    _login("boss", "sid-1", "j1")
    with pg_session_factory() as db:
        db.execute(update(AuthSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()
    assert handoff_service.session_status("boss", "sid-1") is None


def test_a_removed_user_is_not_live(pg_session_factory):
    with pg_session_factory() as db:
        add_user(db, "boss", scope="admin")
        db.commit()
    _login("boss", "sid-1", "j1")
    queries.delete_user_by_username("boss", admin_account=True)
    assert handoff_service.session_status("boss", "sid-1") is None
