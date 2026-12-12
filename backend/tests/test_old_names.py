"""T18.3 / P-283: apps that only know the "shopee" names keep working beside the new ones."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models import WSMessageType
from src.services.managers.connection_manager import ConnectionManager

from test_client_contract_v1 import SNAPSHOT_PATH as V1_CONTRACT
from test_ws_contract_v1 import _client_with_ticket, _fake_queries

PAIRS = [
    ("/orders", "/shopee/orders"),
    ("/orders/acquire", "/shopee/orders/acquire"),
    ("/v2/orders", "/v2/shopee/orders"),
    ("/v2/orders/acquire", "/v2/shopee/orders/acquire"),
    ("/v2/orders/{order_sn}/picks", "/v2/shopee/orders/{order_sn}/picks"),
    ("/v2/orders/{order_sn}/picks/unassign", "/v2/shopee/orders/{order_sn}/picks/unassign"),
    ("/v2/orders/{order_sn}/takeover", "/v2/shopee/orders/{order_sn}/takeover"),
    ("/admin/orders/{order_sn}/release", "/admin/shopee/orders/{order_sn}/release"),
    ("/admin/orders/{order_sn}/reassign", "/admin/shopee/orders/{order_sn}/reassign"),
    ("/admin/history/orders", "/admin/history/shopee/orders"),
]
WORDING = {"summary", "description", "operationId", "deprecated", "tags"}


def _plain(node):
    """Without the titles FastAPI makes out of a route's name."""
    if isinstance(node, dict):
        return {k: _plain(v) for k, v in node.items() if k != "title"}
    return [_plain(v) for v in node] if isinstance(node, list) else node


def _operations(spec, path):
    return {
        method: _plain({k: v for k, v in op.items() if k not in WORDING})
        for method, op in spec["paths"][path].items()
    }


@pytest.mark.parametrize("new, old", PAIRS)
def test_both_names_take_and_answer_the_same(new, old):
    from src.main import app

    spec = app.openapi()
    assert _operations(spec, new) == _operations(spec, old)
    for method in spec["paths"][old]:
        assert spec["paths"][old][method].get("deprecated") is True
        assert not spec["paths"][new][method].get("deprecated")


def test_every_old_name_has_a_new_one():
    from src.main import app

    old = {p for p in app.openapi()["paths"] if "/shopee/orders" in p}
    assert old == {o for _, o in PAIRS}


def test_both_names_are_open_to_the_same_roles():
    roles = json.loads((V1_CONTRACT.parent / "route_roles.json").read_text())
    for new, old in PAIRS:
        keys = [m for m in ("GET", "POST") if f"{m} {old}" in roles]
        assert keys
        for method in keys:
            assert roles[f"{method} {new}"] == roles[f"{method} {old}"]


@pytest.mark.parametrize("command", ["get_orders", "get_shopee_orders"])
def test_either_command_gets_the_orders_under_both_names(monkeypatch, command):
    _fake_queries(monkeypatch)
    with _client_with_ticket(monkeypatch).websocket_connect("/ws?token=t") as ws:
        ws.send_json({"command": command})
        frames = [ws.receive_json() for _ in range(3)]
    assert [f["type"] for f in frames] == [
        "orders_update",
        "shopee_orders_update",
        "pick_item_entries_update",
    ]
    assert frames[0]["data"] == frames[1]["data"]


@pytest.mark.parametrize("contract", [1, 2])
async def test_a_live_update_goes_out_under_both_names_once_built(monkeypatch, contract):
    manager = ConnectionManager()
    ws = MagicMock(send_json=AsyncMock())
    await manager.connect(ws, "alice", "client", contract=contract, accept=False)
    built = []
    monkeypatch.setattr(manager, "_get_data", lambda *a: built.append(a) or [{"order_sn": "A"}])

    await manager.send_to_user(WSMessageType.ORDERS, "alice")
    await manager.send_to_user(WSMessageType.STOCKS, "alice")

    frames = [c.args[0] for c in ws.send_json.await_args_list]
    assert [f["type"] for f in frames] == [
        "orders_update",
        "shopee_orders_update",
        "stocks_update",
    ]
    assert len(built) == 2
    new, old = frames[:2]
    assert {k: v for k, v in new.items() if k != "type"} == {
        k: v for k, v in old.items() if k != "type"
    }
    assert ("ts" in new) is (contract == 2)
