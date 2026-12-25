"""T22.4 on PostgreSQL (P-312; LABEL_PRINTING_DELTA D16, D20, D21, D23): editing an item's
label fields, the import keeping the fields the console owns, and handing them back."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.models import AuditLog, User, WarehouseItem
from src.services import auth_service, import_service, item_edit_service
from src.services.import_service import run

from .test_import_pg import workbook

pytestmark = pytest.mark.integration

ITEMS = ["IDBrng", "NmBrng", "DescLabel", "UoM", "QtyPerPack", "QtyPerDus"]


@pytest.fixture
def db(pg_session_factory, monkeypatch, tmp_path):
    from fake_redis import FakeRedis

    monkeypatch.setattr(import_service, "redis_mgr", FakeRedis())
    monkeypatch.setenv("IMPORTS_DIR", str(tmp_path / "imports"))
    monkeypatch.setattr(import_service.config, "PRODUCTION_RULES", False)
    with pg_session_factory() as s:
        s.add(
            WarehouseItem(
                sku="A01_009",
                item_name="CH41",
                desc_label="CH41+TUTUP",
                uom="Pcs",
                qty_per_pack=25.0,
                qty_per_box="1000",
            )
        )
        s.commit()
    return pg_session_factory


def item(factory, sku="A01_009") -> WarehouseItem:
    with factory() as s:
        return s.execute(select(WarehouseItem).where(WarehouseItem.sku == sku)).scalar_one()


def audits(factory):
    with factory() as s:
        return s.execute(
            select(AuditLog.action, AuditLog.target, AuditLog.inputs).order_by(AuditLog.id)
        ).all()


@pytest.fixture
def client(db):
    from src.main import app

    def login(scope="admin"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="admin1", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield login
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def test_new_items_own_nothing(db):
    assert item(db).console_fields == []


def test_edit_owns_the_fields_and_is_audited(db):
    detail = item_edit_service.edit(
        "a01_009", {"desc_label": "CH41 tutup", "qty_per_pack": 30.0}, "admin1"
    )
    assert detail["sku"] == "A01_009" and detail["console_fields"] == ["desc_label", "qty_per_pack"]
    got = item(db)
    assert (got.desc_label, got.qty_per_pack, got.uom) == ("CH41 tutup", 30.0, "Pcs")
    assert audits(db) == [
        (
            "item.edit",
            "A01_009",
            {
                "before": {"desc_label": "CH41+TUTUP", "qty_per_pack": 25.0},
                "after": {"desc_label": "CH41 tutup", "qty_per_pack": 30.0},
            },
        )
    ]


def _import(apply: bool):
    data = workbook(MsBarang=[ITEMS, ["A01_009", "CH41 new", "CH41+TUTUP", "PCS", 20, "500"]])
    return run(data, "items", "update", apply=apply, actor="maint")


def test_the_import_keeps_owned_fields_and_reports_them(db):
    item_edit_service.edit("A01_009", {"desc_label": "CH41 tutup", "qty_per_pack": 30.0}, "admin1")

    dry = _import(apply=False)
    kept = [w for w in dry["warnings"] if w["code"] == "console_owned_kept"]
    assert kept == [
        {
            "code": "console_owned_kept",
            "part": "items",
            "count": 2,
            "values": [
                "A01_009 desc_label: kept 'CH41 tutup', workbook 'CH41+TUTUP'",
                "A01_009 qty_per_pack: kept 30, workbook 20",
            ],
        }
    ]
    assert item(db).item_name == "CH41"  # dry run

    done = _import(apply=True)
    assert [w for w in done["warnings"] if w["code"] == "console_owned_kept"] == kept
    got = item(db)
    # Owned: kept. Not owned: the workbook's.
    assert (got.desc_label, got.qty_per_pack) == ("CH41 tutup", 30.0)
    assert (got.item_name, got.uom, got.qty_per_box) == ("CH41 new", "PCS", "500")
    assert got.console_fields == ["desc_label", "qty_per_pack"]


def test_an_owned_field_equal_to_the_workbook_is_not_reported(db):
    item_edit_service.edit("A01_009", {"uom": "PCS"}, "admin1")
    assert not [w for w in _import(apply=True)["warnings"] if w["code"] == "console_owned_kept"]


def test_hand_back_lets_the_next_import_overwrite(db):
    item_edit_service.edit("A01_009", {"desc_label": "CH41 tutup", "qty_per_pack": 30.0}, "admin1")
    detail = item_edit_service.release("A01_009", "desc_label", "admin1")
    assert detail["console_fields"] == ["qty_per_pack"]
    assert item(db).desc_label == "CH41 tutup"  # the value stays until the import
    _import(apply=True)
    got = item(db)
    assert (got.desc_label, got.qty_per_pack) == ("CH41+TUTUP", 30.0)
    # Idempotent: releasing a field that isn't owned writes no audit row.
    item_edit_service.release("A01_009", "desc_label", "admin1")
    actions = [a for a, *_ in audits(db) if a.startswith("item.")]
    assert actions == ["item.edit", "item.console_field.release"]


def test_routes(client, db):
    c = client("admin")
    assert c.get("/admin/items/a01_009").json()["console_fields"] == []
    r = c.patch("/admin/items/A01_009", json={"category": " OPP ", "whole_deno": None})
    assert r.status_code == 200, r.text
    assert r.json()["category"] == "OPP" and r.json()["console_fields"] == [
        "category",
        "whole_deno",
    ]
    r = c.delete("/admin/items/A01_009/console-fields/category")
    assert r.json()["console_fields"] == ["whole_deno"]


@pytest.mark.parametrize(
    ("method", "path", "body", "status", "code"),
    [
        ("get", "/admin/items/NOPE", None, 404, "item_not_found"),
        ("patch", "/admin/items/NOPE", {"uom": "Pcs"}, 404, "item_not_found"),
        ("patch", "/admin/items/A01_009", {"note": "x"}, 422, None),
        ("patch", "/admin/items/A01_009", {"qty_per_pack": "lots"}, 422, None),
        ("patch", "/admin/items/A01_009", {"qty_per_pack": -1}, 422, None),
        ("delete", "/admin/items/A01_009/console-fields/note", None, 422, None),
    ],
)
def test_route_errors(client, db, method, path, body, status, code):
    r = getattr(client("admin"), method)(path, **({"json": body} if body is not None else {}))
    assert r.status_code == status, r.text
    if code:
        assert r.json()["code"] == code


def test_workers_cannot_edit(client, db):
    assert client("client").patch("/admin/items/A01_009", json={"uom": "x"}).status_code == 403


def test_service_refuses_other_fields(db):
    with pytest.raises(Exception) as exc:
        item_edit_service.edit("A01_009", {"note": "x"}, "admin1")
    assert getattr(exc.value, "code", None) == "item_field_not_editable"


def test_the_label_note_is_saved_and_survives_the_import(client, db):
    """D41: a column of its own; the workbook can't touch it, so the console doesn't "own" it."""
    c = client("admin")
    r = c.patch("/admin/items/A01_009", json={"label_note": " +tutup  hitam "})
    assert r.status_code == 200, r.text
    assert r.json()["label_note"] == "+tutup hitam" and r.json()["console_fields"] == []
    _import(apply=True)
    got = item(db)
    assert (got.label_note, got.note, got.item_name) == ("+tutup hitam", None, "CH41 new")
    assert c.delete("/admin/items/A01_009/console-fields/label_note").status_code == 422
    assert c.patch("/admin/items/A01_009", json={"label_note": None}).json()["label_note"] is None
