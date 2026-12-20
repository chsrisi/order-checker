"""T21.5 (P-302): the old "shopee" order names (T18.3, P-283) are gone. Every scanner runs 3.0.0
or later, which only calls the new names."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from src.models import WSMessageType
from src.services.managers.connection_manager import ConnectionManager

from test_ws_console import _client_with_ticket, _fake_queries

OLD = [
    ("GET", "/v2/shopee/orders"),
    ("POST", "/v2/shopee/orders/acquire"),
    ("POST", "/v2/shopee/orders/260101ORDER1/picks"),
    ("POST", "/v2/shopee/orders/260101ORDER1/picks/unassign"),
    ("POST", "/v2/shopee/orders/260101ORDER1/takeover"),
    ("POST", "/admin/shopee/orders/260101ORDER1/release"),
    ("POST", "/admin/shopee/orders/260101ORDER1/reassign"),
    ("GET", "/admin/history/shopee/orders"),
]


def test_no_old_name_is_documented():
    from src.main import app

    assert not [p for p in app.openapi()["paths"] if "/shopee/orders" in p]


@pytest.mark.parametrize("method, path", OLD)
def test_old_paths_answer_404(method, path):
    from src.main import app

    assert TestClient(app).request(method, path).status_code == 404


def test_the_old_command_is_unknown_and_no_old_frame_is_sent(monkeypatch):
    _fake_queries(monkeypatch)
    with _client_with_ticket(monkeypatch).websocket_connect("/ws?token=t") as ws:
        ws.send_json({"command": "get_shopee_orders"})
        ws.send_json({"command": "get_orders"})
        frames = [ws.receive_json() for _ in range(3)]
    assert [f["type"] for f in frames] == ["error", "orders_update", "pick_item_entries_update"]


@pytest.mark.parametrize("contract", [1, 2])
async def test_a_live_update_goes_out_once_under_the_new_name(contract):
    manager = ConnectionManager()
    ws = MagicMock(send_json=AsyncMock())
    await manager.connect(ws, "alice", "client", contract=contract, accept=False)
    manager._get_data = lambda *a: [{"order_sn": "A"}]

    await manager.send_to_user(WSMessageType.ORDERS, "alice")

    assert [c.args[0]["type"] for c in ws.send_json.await_args_list] == ["orders_update"]
