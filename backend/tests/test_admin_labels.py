"""T22.3 (P-305, P-311; LABEL_PRINTING_DELTA D2, D12-D14, D19): the labels API."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src import config as config_module
from src.domain.labels import config
from src.models import User
from src.services import auth_service, label_print, label_service

ITEMS = {
    "A01_009": {
        "sku": "A01_009",
        "item_name": "CH41",
        "desc_label": "CH41+TUTUP",
        "uom": "Pcs",
        "category": "OPP",
        "qty_per_box": "1000",
        "qty_per_pack": 25.0,
        "whole_uom": None,
        "whole_deno": None,
        "location": "203",
    },
    "BAD*1": {
        "sku": "BAD*1",
        "item_name": "Starred",
        "desc_label": None,
        "uom": "Pcs",
        "category": None,
        "qty_per_box": None,
        "qty_per_pack": None,
        "whole_uom": None,
        "whole_deno": None,
        "location": None,
    },
}


@pytest.fixture
def env(monkeypatch, tmp_path):
    from src.main import app

    settings = {"LABEL_DRY_RUN_DIR": str(tmp_path)}
    monkeypatch.setattr(label_print, "get_config_value", lambda k, d=None: settings.get(k, d))
    monkeypatch.setattr(
        label_service.queries,
        "label_items",
        lambda skus: {s: ITEMS[s] for s in skus if s in ITEMS},
    )
    monkeypatch.setattr(label_service.queries, "stock_locations", lambda: [("101", 1), ("203", 4)])
    monkeypatch.setattr(
        label_service.layout_service,
        "label_lookup",
        lambda: lambda loc: {"203": "L2 Cluster 1", "2G": "Area Lift Lt. 2"}.get(loc),
    )
    monkeypatch.setattr(label_service.layout_service, "map_locations", lambda: ["203", "2G"])
    monkeypatch.setattr(config_module, "WAREHOUSE_DATA_DIR", str(tmp_path / "warehouse"))

    def login(scope="admin"):
        app.dependency_overrides[auth_service.get_current_user] = lambda: User(
            username="admin1", password_hash="x", scope=scope
        )
        return TestClient(app)

    yield SimpleNamespace(login=login, settings=settings, dir=tmp_path)
    app.dependency_overrides.pop(auth_service.get_current_user, None)


def _item_job(**kw):
    job = {"kind": "item", "layout": "item_small", "items": [{"sku": "A01_009", "count": 3}]}
    job.update(kw)
    return job


def test_workers_cannot_use_labels(env):
    client = env.login("client")
    assert client.get("/admin/labels/config").status_code == 403
    assert client.post("/admin/labels/preview", json=_item_job()).status_code == 403
    assert client.post("/admin/labels/print", json=_item_job()).status_code == 403


@pytest.mark.parametrize("scope", ["admin", "dev"])
def test_config(env, scope):
    body = env.login(scope).get("/admin/labels/config").json()
    assert {t["kind"] for t in body["types"]} == {"item", "carton", "location"}
    assert "item_small" in {lay["id"] for lay in body["layouts"]}
    assert {s["id"] for s in body["stocks"]} >= {"small", "big"}
    assert "desc" in body["fields"]["item"]
    assert body["printing"] == "off"


def test_locations_with_cluster_labels(env):
    assert env.login().get("/admin/labels/locations").json() == [
        {"location": "101", "cluster": None, "skus": 1},
        {"location": "203", "cluster": "L2 Cluster 1", "skus": 4},
        # On the map, no stock yet: its label can be printed before the stock moves in (D38).
        {"location": "2G", "cluster": "Area Lift Lt. 2", "skus": 0},
    ]


def test_preview_item_two_across(env):
    body = env.login().post("/admin/labels/preview", json=_item_job()).json()
    assert body["ok"] and body["labels"] == 3 and len(body["rows"]) == 2
    assert body["row_w"] == 103 and body["columns"] == 2
    assert body["payload"] == "{sku}"
    assert body["rows"][0].startswith("<svg") and "CH41+TUTUP" in body["rows"][0]
    assert body["results"] == [
        {"subject": "A01_009", "warnings": [], "errors": [], "saved_note": None}
    ]


def test_preview_values_override_the_item(env):
    job = _item_job(items=[{"sku": "A01_009", "values": {"desc": "CH41 tutup", "qty": "30"}}])
    row = env.login().post("/admin/labels/preview", json=job).json()["rows"][0]
    assert "CH41 tutup" in row and ">30 Pcs<" in row and "QTY" not in row


def test_preview_unknown_sku_and_bad_code_are_entry_errors(env):
    job = _item_job(items=[{"sku": "NOPE"}, {"sku": "BAD*1"}, {"sku": "A01_009"}])
    body = env.login().post("/admin/labels/preview", json=job).json()
    assert not body["ok"]
    assert body["results"][0] == {
        "subject": "NOPE",
        "warnings": [],
        "errors": ["unknown SKU"],
        "saved_note": None,
    }
    assert "can't carry" in body["results"][1]["errors"][0]
    assert body["results"][2]["errors"] == []


def test_preview_access_preset_and_custom_payload(env):
    client = env.login()
    assert client.post("/admin/labels/preview", json=_item_job(payload="access")).json()[
        "payload"
    ] == ("{sku}*{qty}*{uom}***")
    assert client.post("/admin/labels/preview", json=_item_job(payload="{sku}-{qty}")).json()[
        "payload"
    ] == ("{sku}-{qty}")
    bad = client.post("/admin/labels/preview", json=_item_job(payload="{price}"))
    assert bad.status_code == 400 and bad.json()["code"] == "labels_bad_request"


def test_location_labels(env):
    job = {
        "kind": "location",
        "layout": "location_small",
        "locations": [{"location": "203"}, {"location": "101"}],
    }
    body = env.login().post("/admin/labels/preview", json=job).json()
    assert body["ok"] and len(body["rows"]) == 1
    assert "L2 Cluster 1" in body["rows"][0]


@pytest.mark.parametrize(
    "job",
    [
        _item_job(layout="nope"),
        _item_job(layout="location_small"),  # a location layout for item labels
        _item_job(items=[]),
        _item_job(items=[{"sku": "A01_009", "values": {"price": "1"}}]),
        _item_job(
            items=[
                {"sku": "A01_009", "count": 500},
                {"sku": "A01_009", "count": 500},
                {"sku": "A01_009"},
            ]
        ),
    ],
)
def test_bad_jobs(env, job):
    r = env.login().post("/admin/labels/preview", json=job)
    assert r.status_code == 400 and r.json()["code"] == "labels_bad_request"


def test_edited_layout_and_stock_apply_to_the_preview(env):
    cfg = config.load()
    layout = cfg.layout("item_small").model_dump()
    layout["elements"] = [e for e in layout["elements"] if e["id"] != "qr"]
    stock = cfg.stock("small").model_dump() | {"left_offset": 1, "queue": "elsewhere"}
    body = (
        env.login()
        .post("/admin/labels/preview", json=_item_job(layout_override=layout, stock_override=stock))
        .json()
    )
    assert body["left_offset"] == 1 and "<path" not in body["rows"][0].split("CH41")[0]
    # The stock's id can't change, and the layout must still fit it.
    stock_other = stock | {"id": "big"}
    r = env.login().post("/admin/labels/preview", json=_item_job(stock_override=stock_other))
    assert r.status_code == 400
    layout["elements"][0]["x"] = 45
    r = env.login().post("/admin/labels/preview", json=_item_job(layout_override=layout))
    assert r.status_code == 400 and "outside" in r.json()["detail"]


def test_render_pdf_and_zpl(env):
    client = env.login()
    r = client.post("/admin/labels/render", json=_item_job(format="pdf"))
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == 'attachment; filename="labels-item-item_small.pdf"'
    r = client.post("/admin/labels/render", json=_item_job(format="zpl"))
    assert r.text.startswith("^XA") and "^MTT" in r.text


def test_render_refuses_a_job_with_errors(env):
    r = env.login().post(
        "/admin/labels/render", json=_item_job(items=[{"sku": "NOPE"}], format="pdf")
    )
    assert r.status_code == 422 and r.json()["code"] == "labels_invalid"


def test_print_off_dry_run_and_cups(env, monkeypatch):
    client = env.login()
    r = client.post("/admin/labels/print", json=_item_job())
    assert r.status_code == 409 and r.json()["code"] == "printing_off"

    env.settings["LABEL_PRINT"] = "dry_run"
    r = client.post("/admin/labels/print", json=_item_job(copies=2))
    assert r.status_code == 200 and r.json()["mode"] == "dry_run" and r.json()["labels"] == 6
    assert len(list(env.dir.glob("*.zpl"))) == 1

    env.settings["LABEL_PRINT"] = "cups"
    sent = []

    async def fake_run(args, stdin=None):
        sent.append((args, stdin))
        return 0, "request id is labels_small-7 (1 file(s))", ""

    monkeypatch.setattr(label_print, "_run", fake_run)
    # An edited stock's queue is ignored: the configured queue prints.
    stock = config.load().stock("small").model_dump() | {"queue": "elsewhere"}
    r = client.post("/admin/labels/print", json=_item_job(stock_override=stock))
    assert r.json() == {"mode": "cups", "job_id": "labels_small-7", "labels": 3}
    assert sent[0][0][sent[0][0].index("-d") + 1] == "labels_small"


def test_print_failure_is_502(env, monkeypatch):
    env.settings["LABEL_PRINT"] = "cups"

    async def fake_run(args, stdin=None):
        return 1, "", "lp: Unable to connect to server\n"

    monkeypatch.setattr(label_print, "_run", fake_run)
    r = env.login().post("/admin/labels/print", json=_item_job())
    assert r.status_code == 502 and r.json()["code"] == "print_failed"


def test_print_refuses_a_job_with_errors(env):
    env.settings["LABEL_PRINT"] = "dry_run"
    r = env.login().post("/admin/labels/print", json=_item_job(items=[{"sku": "BAD*1"}]))
    assert r.status_code == 422


def test_queues(env):
    body = env.login().get("/admin/labels/queues").json()
    assert {q["queue"] for q in body} >= {"labels_small", "labels_big", "epson"}
    assert all(q["state"] == "unknown" for q in body)


def test_carton_shows_location_name_and_print_date(env, monkeypatch):
    """Delta round 6: `Lokasi: name · code` from the warehouse map; `Dicetak` today, in
    Indonesian; a location typed on the page takes that location's name."""
    import datetime as dt

    monkeypatch.setattr(label_service, "business_time", lambda: dt.datetime(2026, 12, 19, 9))
    job = {"kind": "carton", "layout": "carton_big", "items": [{"sku": "A01_009"}]}
    row = env.login().post("/admin/labels/preview", json=job).json()["rows"][0]
    assert "Lokasi: L2 Cluster 1 · 203" in row and "Dicetak 19 Des 2026" in row
    job["items"][0]["values"] = {"location": "101"}
    row = env.login().post("/admin/labels/preview", json=job).json()["rows"][0]
    assert "Lokasi: 101" in row and "·" not in row
    # An item stocked in several places names each one.
    job["items"][0]["values"] = {"location": "101, 203"}
    row = env.login().post("/admin/labels/preview", json=job).json()["rows"][0]
    assert "Lokasi: 101, L2 Cluster 1 · 203" in row


def test_printed_date_months_are_indonesian():
    import datetime as dt

    assert label_service.printed_date(dt.date(2026, 8, 3)) == "3 Agu 2026"
    assert label_service.printed_date(dt.date(2026, 5, 31)) == "31 Mei 2026"


def _install_map(env):
    (env.dir / "warehouse").mkdir()
    (env.dir / "warehouse" / "denah-gudang-a4.pdf").write_bytes(b"%PDF-1.7 map")


def test_the_map_downloads_when_installed(env):
    r = env.login().get("/admin/labels/map")
    assert r.status_code == 404 and r.json()["code"] == "map_missing"
    _install_map(env)
    r = env.login().get("/admin/labels/map")
    assert r.status_code == 200 and r.content == b"%PDF-1.7 map"
    assert r.headers["content-type"] == "application/pdf"
    assert env.login("client").get("/admin/labels/map").status_code == 403


def test_the_map_prints_on_the_epson_only(env, monkeypatch):
    """D36: the A4 map goes to the Epson's driver queue as a PDF, never raw."""
    _install_map(env)
    client = env.login()
    r = client.post("/admin/labels/map/print", json={"wall": "both"})
    assert r.status_code == 409 and r.json()["code"] == "printing_off"

    env.settings["LABEL_PRINT"] = "dry_run"
    r = client.post("/admin/labels/map/print", json={"wall": "both", "copies": 2})
    assert r.status_code == 200 and r.json()["pages"] == 4
    assert [p.read_bytes() for p in env.dir.glob("*-epson.pdf")] == [b"%PDF-1.7 map"]

    env.settings["LABEL_PRINT"] = "cups"
    sent = []

    async def fake_run(args, stdin=None):
        sent.append((args, stdin))
        return 0, "request id is epson-3 (1 file(s))", ""

    monkeypatch.setattr(label_print, "_run", fake_run)
    r = client.post("/admin/labels/map/print", json={"wall": "right"})
    assert r.json() == {"mode": "cups", "job_id": "epson-3", "pages": 1}
    args, body = sent[0]
    assert args[args.index("-d") + 1] == "epson" and body == b"%PDF-1.7 map"
    assert {"media=A4", "print-scaling=none", "page-ranges=2"} <= set(args) and "raw" not in args

    async def refused(args, stdin=None):
        return 1, "", "lp: The printer or class does not exist.\n"

    monkeypatch.setattr(label_print, "_run", refused)
    r = client.post("/admin/labels/map/print", json={"wall": "left"})
    assert r.status_code == 502 and r.json()["code"] == "print_failed"
    assert client.post("/admin/labels/map/print", json={"wall": "top"}).status_code == 422


def test_the_saved_note_is_a_default(env, monkeypatch):
    """D41: the item's note prints unless the page types another one or clears it."""
    saved = {**ITEMS["A01_009"], "label_note": "+tutup"}
    monkeypatch.setattr(label_service.queries, "label_items", lambda skus: {"A01_009": saved})

    def preview(**values):
        job = _item_job(items=[{"sku": "A01_009", "values": values}])
        return env.login().post("/admin/labels/preview", json=job).json()

    body = preview()
    assert "+tutup" in body["rows"][0] and body["results"][0]["saved_note"] == "+tutup"
    typed = preview(note="promo")["rows"][0]
    assert "promo" in typed and "+tutup" not in typed
    cleared = preview(note="")
    assert "+tutup" not in cleared["rows"][0] and cleared["results"][0]["saved_note"] == "+tutup"
