"""T24.1: sister-service keys on PostgreSQL (P-332, P-333)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from src.models import AuditLog, ServiceKey
from src.services import queries, service_key_service as svc

AUD = "routers.bakingholic:development"


def test_create_check_revoke(pg_session_factory):
    key_id, full = svc.create_key("routers", AUD, ["auth.introspect", "auth.handoff.redeem"])
    row = queries.get_service_key(key_id)
    assert row.scopes == ["auth.handoff.redeem", "auth.introspect"]  # text[] round trip
    assert row.audience == AUD and row.revoked_at is None and row.created_at is not None
    assert svc.check_key(full).scopes == {"auth.handoff.redeem", "auth.introspect"}
    assert queries.revoke_service_key(key_id) is True
    assert queries.revoke_service_key(key_id) is False
    assert svc.check_key(full) is None


def test_two_live_keys_may_share_a_name(pg_session_factory):
    first, a = svc.create_key("routers", AUD, ["auth.introspect"])
    second, b = svc.create_key("routers", AUD, ["auth.introspect"])
    assert first != second
    assert svc.check_key(a).key_id == first and svc.check_key(b).key_id == second
    assert [r.id for r in queries.list_service_keys()] == [first, second]


def test_touch_writes_at_most_once_a_minute(pg_session_factory):
    key_id, _ = svc.create_key("routers", AUD, ["auth.introspect"])
    t0 = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    queries.touch_service_key(key_id, now=t0)
    queries.touch_service_key(key_id, now=t0 + timedelta(seconds=30))
    assert queries.get_service_key(key_id).last_used_at == t0
    queries.touch_service_key(key_id, now=t0 + timedelta(seconds=61))
    assert queries.get_service_key(key_id).last_used_at == t0 + timedelta(seconds=61)


def test_cli_audits_create_and_revoke(pg_session_factory):
    from scripts import create_service_key as cli

    out = cli.main(["--name", "routers", "--scope", "auth.introspect", "--audience", AUD])
    full = out.splitlines()[-1]
    key_id = full[len("ocs_") :].split(".", 1)[0]
    cli.main(["--revoke", key_id])
    with pg_session_factory() as db:
        rows = db.execute(select(AuditLog).order_by(AuditLog.id)).scalars().all()
        stored = db.execute(select(ServiceKey)).scalars().one()
    assert [(r.actor, r.action, r.target, r.ok) for r in rows] == [
        ("cli", "service_key.create", key_id, True),
        ("cli", "service_key.revoke", key_id, True),
    ]
    secret = full.split(".", 1)[1]
    assert all(secret not in str(r.inputs) for r in rows)
    assert stored.secret_hash == svc.hash_secret(secret)
