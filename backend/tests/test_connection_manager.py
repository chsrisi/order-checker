from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from src.models import WSMessageType
from src.services.managers import connection_manager
from src.services.managers.connection_manager import ConnectionManager
from src.services import order_payload


class FakeWebSocket:
    def __init__(self, fail=False):
        self.accepted = False
        self.fail = fail
        self.messages = []

    async def accept(self):
        self.accepted = True

    async def send_json(self, message):
        if self.fail:
            raise ConnectionError("gone")
        self.messages.append(message)


def outbound_record():
    return SimpleNamespace(
        id=1,
        content="label",
        tags=[],
        created_at=datetime.now(UTC),
        owner_user="operator",
        closed=False,
        closed_at=None,
    )


def pick_record():
    return SimpleNamespace(
        id=1,
        sku="SKU",
        qty=2,
        order_sn=None,
        timestamp=datetime.now(UTC),
        owner_user="operator",
    )


@pytest.mark.asyncio
async def test_connect_and_disconnect_tracks_sessions():
    manager = ConnectionManager()
    ws = FakeWebSocket()
    await manager.connect(ws, "operator", "client")
    assert ws.accepted
    assert manager.active_connections["operator"] == [ws]
    manager.disconnect(ws, "operator")
    assert manager.active_connections == {}
    assert manager.user_scopes == {}


def test_get_data_scopes_outbounds(monkeypatch):
    manager = ConnectionManager()
    monkeypatch.setattr(
        connection_manager.queries,
        "get_user_data",
        lambda name: SimpleNamespace(scope="admin" if name == "admin" else "client"),
    )
    monkeypatch.setattr(
        connection_manager.queries,
        "get_all_outbound_data",
        lambda: [outbound_record(), outbound_record()],
    )
    monkeypatch.setattr(
        connection_manager.queries, "get_outbounds_data", lambda _: [outbound_record()]
    )
    assert len(manager._get_data(WSMessageType.OUTBOUNDS, "admin")) == 2
    assert len(manager._get_data(WSMessageType.OUTBOUNDS, "operator")) == 1


def test_get_data_builds_user_pick_and_stock_payloads(monkeypatch):
    manager = ConnectionManager()
    monkeypatch.setattr(
        connection_manager.queries, "get_user_data", lambda _: SimpleNamespace(scope="admin")
    )
    monkeypatch.setattr(
        connection_manager.queries,
        "get_all_user_data",
        lambda: [{"username": "operator", "scope": "client"}],
    )
    monkeypatch.setattr(
        connection_manager.queries, "get_pie_data", lambda username=None: [pick_record()]
    )
    # The frame's rows are built by order_payload.pick_entry_responses, which names the items.
    monkeypatch.setattr(order_payload, "item_names_for", lambda skus: {s: "Cake" for s in skus})
    stock = SimpleNamespace(
        _mapping={"id": 1, "sku": "SKU", "stock": 2, "location": "A", "item_name": "Cake"}
    )
    monkeypatch.setattr(connection_manager.queries, "get_stocks_data", lambda **_: [stock])
    assert manager._get_data(WSMessageType.USERS, "admin")[0]["username"] == "operator"
    assert manager._get_data(WSMessageType.PICK_ITEM_ENTRIES, "admin")[0]["item_name"] == "Cake"
    assert manager._get_data(WSMessageType.STOCKS, "admin")[0]["stock"] == 2


def test_get_data_rejects_deleted_user(monkeypatch):
    monkeypatch.setattr(connection_manager.queries, "get_user_data", lambda _: None)
    with pytest.raises(ValueError, match="not found"):
        ConnectionManager()._get_data(WSMessageType.USERS, "deleted")


@pytest.mark.asyncio
async def test_send_to_session_builds_payload(monkeypatch):
    manager = ConnectionManager()
    ws = FakeWebSocket()
    monkeypatch.setattr(manager, "_get_data", lambda *_: [{"id": 1}])
    await manager.send_to_session(WSMessageType.OUTBOUNDS, ws, "operator")
    assert ws.messages == [{"type": "outbound_update", "data": [{"id": 1}]}]


@pytest.mark.asyncio
async def test_failed_send_removes_socket():
    manager = ConnectionManager()
    ws = FakeWebSocket(fail=True)
    await manager.connect(ws, "operator", "client")
    await manager._send_raw(WSMessageType.ERROR, "failure", ws, "operator")
    assert "operator" not in manager.active_connections


@pytest.mark.asyncio
async def test_send_to_user_fans_out_to_all_sessions(monkeypatch):
    manager = ConnectionManager()
    one, two = FakeWebSocket(), FakeWebSocket()
    await manager.connect(one, "operator", "client")
    await manager.connect(two, "operator", "client")
    monkeypatch.setattr(manager, "_get_data", lambda *_: [1])
    await manager.send_to_user(WSMessageType.OUTBOUNDS, "operator")
    assert one.messages == two.messages


@pytest.mark.asyncio
async def test_broadcast_honors_scope_and_reuses_admin_payload(monkeypatch):
    manager = ConnectionManager()
    admin_one, admin_two, client = FakeWebSocket(), FakeWebSocket(), FakeWebSocket()
    await manager.connect(admin_one, "admin", "admin")
    await manager.connect(admin_two, "admin", "admin")
    await manager.connect(client, "operator", "client")
    calls = []
    monkeypatch.setattr(
        manager,
        "_get_data",
        lambda _, username, scope=None: calls.append(username) or [username],
    )
    await manager.broadcast(WSMessageType.STOCKS, scope="admin")
    assert len(admin_one.messages) == len(admin_two.messages) == 1
    assert client.messages == []
    assert calls == ["admin"]


@pytest.mark.asyncio
async def test_disconnect_is_idempotent_for_multi_session_user():
    """T1.7 / F-M10: send failure + WebSocketDisconnect must not raise."""
    manager = ConnectionManager()
    ws1, ws2 = FakeWebSocket(), FakeWebSocket()
    await manager.connect(ws1, "operator", "client")
    await manager.connect(ws2, "operator", "client")
    manager.disconnect(ws1, "operator")
    manager.disconnect(ws1, "operator")  # second call for the same socket
    assert manager.active_connections["operator"] == [ws2]
    manager.disconnect(ws2, "operator")
    manager.disconnect(ws2, "operator")
    assert manager.active_connections == {}
    assert manager.user_scopes == {}


@pytest.mark.asyncio
async def test_disconnect_user_closes_and_forgets_all_sessions():
    """T2.7 / F-M9: deleted or reset users lose every live socket."""

    class ClosableSocket(FakeWebSocket):
        def __init__(self):
            super().__init__()
            self.closed_with = None

        async def close(self, code=1000):
            self.closed_with = code

    manager = ConnectionManager()
    a, b, other = ClosableSocket(), ClosableSocket(), ClosableSocket()
    await manager.connect(a, "operator", "client")
    await manager.connect(b, "operator", "client")
    await manager.connect(other, "someone", "client")
    assert await manager.disconnect_user("operator") == 2
    assert a.closed_with == b.closed_with == 1008
    assert "operator" not in manager.active_connections
    assert a not in manager.user_scopes and b not in manager.user_scopes
    assert manager.active_connections["someone"] == [other]
    assert await manager.disconnect_user("operator") == 0


@pytest.mark.asyncio
async def test_broadcast_builds_one_payload_per_audience_without_user_lookups(monkeypatch):
    """T4.5: scope comes from the socket; stocks are built once for everybody."""
    manager = ConnectionManager()
    sockets = [FakeWebSocket() for _ in range(4)]
    await manager.connect(sockets[0], "admin", "admin")
    await manager.connect(sockets[1], "op1", "client")
    await manager.connect(sockets[2], "op1", "client")
    await manager.connect(sockets[3], "op2", "client")
    monkeypatch.setattr(
        connection_manager.queries,
        "get_user_data",
        lambda _u: (_ for _ in ()).throw(AssertionError("no per-recipient user lookup")),
    )
    calls = []
    monkeypatch.setattr(
        manager,
        "_get_data",
        lambda message_type, username, scope=None: calls.append((username, scope)) or [{}],
    )
    await manager.broadcast(WSMessageType.STOCKS)
    assert len(calls) == 1 and all(len(ws.messages) == 1 for ws in sockets)

    calls.clear()
    await manager.broadcast(WSMessageType.ORDERS)
    assert sorted(calls) == [("admin", "admin"), ("op1", "client"), ("op2", "client")]


class ClosableWebSocket(FakeWebSocket):
    def __init__(self):
        super().__init__()
        self.closed_with = None

    async def close(self, code=1000):
        self.closed_with = code


@pytest.mark.asyncio
async def test_disconnect_session_closes_only_that_sessions_sockets():
    """T6.2: revoking one session closes its sockets; the user's other session stays."""
    manager = ConnectionManager()
    phone, scanner, other_user = ClosableWebSocket(), ClosableWebSocket(), ClosableWebSocket()
    await manager.connect(phone, "operator", "client", sid="s-phone")
    await manager.connect(scanner, "operator", "client", sid="s-scanner")
    await manager.connect(other_user, "bob", "client", sid="s-bob")

    assert await manager.disconnect_session("s-phone") == 1
    assert phone.closed_with == 1008
    assert scanner.closed_with is None and other_user.closed_with is None
    assert manager.active_connections["operator"] == [scanner]
    assert phone not in manager.socket_sessions and phone not in manager.user_scopes
    assert await manager.disconnect_session("unknown") == 0


@pytest.mark.asyncio
async def test_disconnect_user_forgets_socket_sessions():
    manager = ConnectionManager()
    ws = ClosableWebSocket()
    await manager.connect(ws, "operator", "client", sid="s1")
    await manager.disconnect_user("operator")
    assert manager.socket_sessions == {}
