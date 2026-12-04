"""T13.3 (P-81): GET /v2/items/{sku}/parts, an item's standard BOM down to parts (PostgreSQL)."""

import pytest
from fastapi.testclient import TestClient

from src.models import BOMDetail, BOMHeader, User
from src.services import auth_service

from .factories import add_item

V2 = {"X-Client-Version": "1"}


def _bom(s, sku, *children):
    header = BOMHeader(sku=sku, quantity_standard=1)
    s.add(header)
    s.flush()
    for child, qty in children:
        s.add(BOMDetail(bom_header_id=header.id, component_sku=child, quantity_standard=qty))


@pytest.fixture
def db(pg_session_factory):
    with pg_session_factory() as s:
        for sku, name in (
            ("FLOUR", "Flour"),
            ("SUGAR", "Sugar"),
            ("BOX", "Box"),
            ("KIT", "Cake kit"),
            ("GIFT", "Gift set"),
            ("EMPTY", "Header only"),
        ):
            add_item(s, sku, name=name)
        _bom(s, "KIT", ("FLOUR", 2), ("SUGAR", 1))
        _bom(s, "GIFT", ("KIT", 3), ("BOX", 1), ("SUGAR", 2))  # nested; SUGAR twice
        _bom(s, "EMPTY")
        s.commit()
    return pg_session_factory


@pytest.fixture
def client():
    from src.main import app

    def login(scope="client"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="someone", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def _parts(client, sku, scope="client"):
    return client(scope).get(f"/v2/items/{sku}/parts", headers=V2)


def test_a_plain_item_has_no_parts(db, client):
    for sku in ("FLOUR", "EMPTY"):  # a BOM without details is a plain item, like an order line
        r = _parts(client, sku)
        assert r.status_code == 200
        assert r.json() == {"sku": sku, "assembled": False, "parts": []}


def test_one_level_and_nested_boms_multiply_and_sum(db, client):
    assert _parts(client, "KIT").json() == {
        "sku": "KIT",
        "assembled": True,
        "parts": [
            {"sku": "FLOUR", "item_name": "Flour", "quantity": 2},
            {"sku": "SUGAR", "item_name": "Sugar", "quantity": 1},
        ],
    }
    parts = {p["sku"]: p["quantity"] for p in _parts(client, "GIFT").json()["parts"]}
    assert parts == {"FLOUR": 6, "SUGAR": 5, "BOX": 1}


def test_unknown_sku_is_404_and_case_must_match(db, client):
    for sku in ("NOPE", "kit"):
        r = _parts(client, sku)
        assert r.status_code == 404
        assert r.json()["code"] == "item_not_found"


def test_workers_and_admins_may_ask_and_the_version_gate_applies(db, client):
    assert _parts(client, "KIT", scope="admin").status_code == 200
    assert client().get("/v2/items/KIT/parts").status_code == 400  # no X-Client-Version
