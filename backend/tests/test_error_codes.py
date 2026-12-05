"""Error codes on /v2 and the admin API (IMPLEMENTATION_PLAN T10.3, V2_LOCALIZATION_DELTA LQ4, P-38).

An error the operator or admin sees carries a stable ``code`` (and ``params``) beside the English
``detail``; v1 root routes answer exactly as before (KNOWN_LIMITATIONS #8).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.exceptions import (
    CodedHTTPException,
    DomainException,
    add_error_body,
    coded_paths,
    error_code,
    with_code,
)
from src.models import User
from src.services import (
    auth_service,
    outbound_service,
    pick_item_service,
    queries,
    stock_service,
)

SRC = Path(__file__).resolve().parent.parent / "src"
HEADERS = {"X-Client-Version": "1"}
CODE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")


# ------------------------------------------------------------------------------ plumbing
def test_with_code_tags_any_exception_and_from_error_keeps_it():
    exc = with_code(LookupError("Item 'X' not found"), "item_not_found", sku="X")
    assert isinstance(exc, LookupError)
    assert error_code(exc) == ("item_not_found", {"sku": "X"})
    domain = DomainException.from_error(404, exc)
    assert (domain.status_code, domain.detail, domain.code, domain.params) == (
        404,
        "Item 'X' not found",
        "item_not_found",
        {"sku": "X"},
    )
    plain = DomainException.from_error(400, ValueError("bad"))
    assert (plain.code, plain.params) == (None, None)
    assert error_code(with_code(ValueError("x"), "c")) == ("c", None)


@pytest.mark.parametrize(
    "path, coded",
    [
        ("/v2/stocks/update", True),
        ("/admin/users", True),
        ("/auth/admin", True),
        ("/stocks/update", False),
        ("/auth/login", False),
        ("/v2", False),
        ("/administrator", False),
    ],
)
def test_only_v2_admin_and_the_console_login_are_coded(path, coded):
    assert coded_paths(path) is coded


def test_openapi_documents_error_body_on_coded_paths_only():
    from src.main import app

    spec = app.openapi()
    ref = {"$ref": "#/components/schemas/ErrorBody"}
    body = spec["components"]["schemas"]["ErrorBody"]
    assert body["required"] == ["detail"]
    assert set(body["properties"]) == {"detail", "code", "params"}
    acquire = spec["paths"]["/v2/shopee/orders/acquire"]["post"]["responses"]
    assert acquire["409"]["content"]["application/json"]["schema"] == ref
    v1 = spec["paths"]["/outbound"]["post"]["responses"]["409"]
    assert "content" not in v1
    assert add_error_body(spec) is spec  # idempotent


# ------------------------------------------------------------------------- over HTTP
@pytest.fixture
def client(monkeypatch):
    from src.main import app

    for name in ("send_to_user", "broadcast"):
        for service in (pick_item_service, stock_service, outbound_service):
            monkeypatch.setattr(service.conn_mgr, name, AsyncMock())

    def login(scope="client"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="op", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_a_coded_query_error_reaches_v2_with_code_and_v1_unchanged(client, monkeypatch):
    def unknown(*_args, sku_in, **_kwargs):
        raise with_code(
            LookupError(f"Item with SKU or barcode '{sku_in}' not found"),
            "item_not_found",
            sku=sku_in,
        )

    monkeypatch.setattr(queries, "update_or_move_stock", unknown)
    body = {"sku": "A01_404", "location": "R1", "stock": 3, "mode": "set"}
    detail = "Item with SKU or barcode 'A01_404' not found"

    v2 = client().post("/v2/stocks/update", json=body, headers=HEADERS)
    v1 = client().post("/stocks/update", json=body)
    assert v2.status_code == v1.status_code == 404
    assert v2.json() == {"detail": detail, "code": "item_not_found", "params": {"sku": "A01_404"}}
    assert v1.json() == {"detail": detail}


def test_a_claim_conflict_names_the_holder_on_v2_only(client, monkeypatch):
    """T12.3 / P-63: v2 says who holds the order; v1's body is unchanged."""

    def held(*_args, **_kwargs):
        raise with_code(
            ValueError("Order is already assigned to another operator"),
            "order_claimed_by_other",
            owner="bob",
        )

    monkeypatch.setattr(queries, "acquire_order", held)
    detail = "Order is already assigned to another operator"
    v2 = client().post("/v2/shopee/orders/acquire?order_sn=260101HELD", headers=HEADERS)
    v1 = client().post("/shopee/orders/acquire?order_sn=260101HELD")
    assert v2.status_code == v1.status_code == 409
    assert v2.json() == {
        "detail": detail,
        "code": "order_claimed_by_other",
        "params": {"owner": "bob"},
    }
    assert v1.json() == {"detail": detail}


def test_params_are_sent_as_text(client, monkeypatch):
    def short(*_args, **_kwargs):
        raise with_code(
            queries.PickQuantityError("Only 1 of A picked, 3 requested"),
            "pick_quantity_exceeded",
            sku="A",
            picked=1,
            requested=3,
        )

    monkeypatch.setattr(queries, "unassign_from_order", short)
    response = client().post(
        "/v2/shopee/orders/260101ORDER1/picks/unassign",
        json={"sku": "A", "qty": 3},
        headers=HEADERS,
    )
    assert response.json()["params"] == {"sku": "A", "picked": "1", "requested": "3"}


def test_a_code_without_params_sends_no_params(client, monkeypatch):
    def duplicate(*_args, **_kwargs):
        raise with_code(ValueError("Duplicate scan detected"), "duplicate_scan")

    monkeypatch.setattr(queries, "create_outbound_item", duplicate)
    response = client().post("/v2/outbound", json={"content": "260101AAA"}, headers=HEADERS)
    assert response.status_code == 409
    assert response.json() == {"detail": "Duplicate scan detected", "code": "duplicate_scan"}


def test_an_uncoded_error_keeps_the_old_body_on_v2(client, monkeypatch):
    def fail(*_args, **_kwargs):
        raise ValueError("Something else")

    monkeypatch.setattr(queries, "create_outbound_item", fail)
    response = client().post("/v2/outbound", json={"content": "260101AAA"}, headers=HEADERS)
    assert response.json() == {"detail": "Something else"}


def test_http_exception_codes_reach_v2_only(client):
    admin = client(scope="admin")
    v2 = admin.post("/v2/shopee/orders/acquire", json={"order_sn": "X"}, headers=HEADERS)
    assert v2.status_code == 403
    assert v2.json() == {
        "detail": "Admin accounts cannot work on orders",
        "code": "admin_cannot_work_orders",
    }


def test_the_version_gate_is_coded():
    from src.main import app

    response = TestClient(app).get("/v2/items/find?query=x")
    assert response.json()["code"] == "client_version_required"


def test_coded_http_exception_keeps_its_headers():
    exc = CodedHTTPException(
        429, "Too many", code="too_many_attempts", headers={"Retry-After": "9"}
    )
    assert (exc.status_code, exc.detail, exc.code, exc.headers) == (
        429,
        "Too many",
        "too_many_attempts",
        {"Retry-After": "9"},
    )


# ------------------------------------------------------------------- every site coded
# Errors these modules raise reach the operator as ``detail=str(e)``; each one needs its code.
QUERY_MODULES = ["pick_items", "tasks", "stocks", "outbound", "orders"]
QUERY_ERRORS = {
    "LookupError",
    "ValueError",
    "OrderClosedError",
    "PickQuantityError",
    "InsufficientStockError",
    "TaskStateError",
    "TaskScanError",
}


def uncoded_raises(source: str) -> list[int]:
    """Lines raising one of [QUERY_ERRORS] directly instead of through ``with_code``."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            func = node.exc.func
            if isinstance(func, ast.Name) and func.id in QUERY_ERRORS and node.exc.args:
                found.append(node.lineno)
    return found


@pytest.mark.parametrize("module", QUERY_MODULES)
def test_every_operator_facing_query_error_has_a_code(module):
    source = (SRC / "services" / "queries" / f"{module}.py").read_text()
    assert uncoded_raises(source) == [], f"queries/{module}.py raises without with_code"


def test_the_scan_catches_a_planted_uncoded_raise():
    planted = 'def f():\n    raise LookupError("x")\n\ndef g():\n    raise with_code(ValueError("y"), "y")\n'
    assert uncoded_raises(planted) == [2]


def all_codes() -> set[str]:
    """Every code in src: ``with_code(exc, "code")`` and ``code="…"`` keyword arguments."""
    codes = {"client_update_required"}  # built in the 426 handler
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id == "with_code":
                codes.add(node.args[1].value)
            for kw in node.keywords:
                if kw.arg == "code" and isinstance(kw.value, ast.Constant):
                    codes.add(kw.value.value)
    return codes


def test_codes_are_snake_case_and_listed_in_api_md():
    codes = all_codes()
    assert len(codes) > 40
    assert all(CODE.match(c) for c in codes), sorted(c for c in codes if not CODE.match(c))
    api = (SRC.parent.parent / "docs" / "API.md").read_text()
    missing = sorted(c for c in codes if f"`{c}`" not in api)
    assert not missing, f"codes missing from docs/API.md: {missing}"
