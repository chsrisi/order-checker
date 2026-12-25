"""T22.1 (P-305-P-308, P-313; LABEL_PRINTING_DELTA D2-D6, D9, D18, D22): the label core.

Golden files in ``tests/labels_golden/``: regenerate after a deliberate change with
``PYTHONPATH=. uv run python tests/test_labels.py --write`` and look at the SVGs.
"""

import copy
import json
import re
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.domain.labels import code128, config, data, layout, pdf, svg, zpl
from src.domain.labels.fit import ELLIPSIS, fit, wrap
from src.domain.labels.metrics import text_width
from src.domain.labels.model import LabelLayout, LabelStocks, LabelTemplates

GOLDEN = Path(__file__).parent / "labels_golden"

ITEM = {
    "sku": "A01_009",
    "item_name": "CH41",
    "desc_label": "CH41+TUTUP",
    "uom": "Pcs",
    "qty_per_pack": 25.0,
    "qty_per_box": "1000",
    "category": "OPP",
    "location": "203",
    "location_names": {"203": "L2 Cluster 1"},
}
LONG = {
    "sku": "G07_023",
    "item_name": "Paper Box BH1375 brown kraft with window, a very long name for the small roll",
    "desc_label": None,
    "uom": "Pcs",
    "qty_per_pack": 50.0,
    "qty_per_box": "20x50",
}
CARTON_EXTRAS = {
    "date": "13 Des 2026",
    "carton_no": "3",
    "carton_total": "12",
    "note": "+tutup",
}
LOCATIONS = [
    {"location": "203", "cluster": "L2 Cluster 1"},
    {"location": "204", "cluster": ""},
    {"location": "101"},
    {"location": "A-01-02", "cluster": "Lantai 2 Rak Kardus Besar"},  # a two-line name
]


def _job(layout_id: str):
    cfg = config.load()
    lay = cfg.layout(layout_id)
    stock = cfg.stock(lay.stock)
    kind = cfg.type(lay.kind)
    if lay.kind == "location":
        fields = [dict(f) for f in LOCATIONS]
    else:
        fields = [
            data.item_fields(ITEM, lay.kind, CARTON_EXTRAS),
            data.item_fields(LONG, lay.kind, {}),
        ]
    labels = [layout.build(lay, kind, f) for f in fields]
    return labels, layout.rows(labels, stock, kind.odd), stock


LAYOUT_IDS = sorted(config.load().layouts)


def _outputs(layout_id: str) -> dict[str, bytes]:
    _, rows, stock = _job(layout_id)
    return {
        f"{layout_id}.svg": "\n".join(svg.render_row(r, stock) for r in rows).encode(),
        f"{layout_id}.zpl": zpl.render(rows, stock),
    }


# --- configuration ---------------------------------------------------------------------------


def test_shipped_configuration_loads():
    cfg = config.load()
    assert set(cfg.types) == {"item", "carton", "location"}
    assert {lay.kind for lay in cfg.layouts.values()} == {"item", "carton", "location"}
    assert {"small", "big"} <= set(cfg.stocks)
    assert cfg.stock("small").row_w == 103  # two 50 mm labels and a 3 mm gap (measured, D26)
    # Round 4 (D24): one stock per kind: item and location small, carton big.
    assert {(lay.kind, lay.stock) for lay in cfg.layouts.values()} == {
        ("item", "small"),
        ("carton", "big"),
        ("location", "small"),
    }
    # D8: thermal transfer small, direct thermal big.
    assert cfg.stock("small").media == "thermal_transfer"
    assert cfg.stock("big").media == "direct_thermal"


def _raw():
    here = Path(config.__file__).parent
    return json.loads((here / "templates.json").read_text()), json.loads(
        (here / "stocks.json").read_text()
    )


def test_element_outside_the_label_is_refused():
    templates, stocks = _raw()
    templates = copy.deepcopy(templates)
    templates["layouts"][0]["elements"][0]["x"] = (
        40  # a 33 mm wide text from 40 mm on a 50 mm label
    )
    with pytest.raises(ValueError, match="outside"):
        config.check(LabelTemplates.model_validate(templates), LabelStocks.model_validate(stocks))


def test_unknown_field_is_refused():
    templates, stocks = _raw()
    templates["layouts"][0]["elements"][0]["format"] = "{price}"
    with pytest.raises(ValueError, match="unknown field"):
        config.check(LabelTemplates.model_validate(templates), LabelStocks.model_validate(stocks))


def test_format_with_a_spec_is_refused():
    templates, _ = _raw()
    templates["layouts"][0]["elements"][0]["format"] = "{desc!r}"
    with pytest.raises(ValueError):
        templates_model = LabelTemplates.model_validate(templates)
        config.check(templates_model, LabelStocks.model_validate(_raw()[1]))


def test_payload_must_name_a_field():
    templates, _ = _raw()
    templates["types"][0]["payload"] = "FIXED"
    with pytest.raises(ValidationError, match="names no field"):
        LabelTemplates.model_validate(templates)


def test_stock_wider_than_the_roll_is_refused():
    _, stocks = _raw()
    stocks["stocks"][0]["label_w"] = 60  # 2 x 60 + 4 > 120
    with pytest.raises(ValidationError, match="wider than 120"):
        LabelStocks.model_validate(stocks)


# --- values ----------------------------------------------------------------------------------


def test_clean_strips_zpl_commands_and_control_characters():
    assert data.clean("A^XZ~JA\x00\tB  C") == "A XZ JA B C"
    assert data.clean(None) == ""
    assert data.clean(50.0) == "50"
    assert len(data.clean("x" * 500)) == data.TEXT_LIMIT


def test_number():
    assert data.number(50.0) == "50"
    assert data.number(2.5) == "2.5"
    assert data.number(None) == ""


@pytest.mark.parametrize(
    ("box", "pack", "expected"),
    [
        ("1000", 25.0, "40"),
        ("20x50", 50.0, ""),
        ("1", 1.0, "1"),
        ("1", 25.0, ""),
        ("", 25.0, ""),
        ("1000", None, ""),
        ("100", 30.0, ""),
    ],
)
def test_packs_per_carton_only_for_plain_numbers(box, pack, expected):
    assert data.packs_per_carton(box, pack) == expected


def test_item_fields():
    f = data.item_fields(ITEM, "item", {})
    assert (f["sku"], f["desc"], f["qty"], f["uom"], f["category"]) == (
        "A01_009",
        "CH41+TUTUP",
        "25",
        "Pcs",
        "OPP",
    )
    assert f["packs_per_carton"] == "40"
    # D18: Desc is DescLBL, else the item name.
    assert data.item_fields(LONG, "item", {})["desc"].startswith("Paper Box")
    # D9: a carton label counts the carton.
    assert data.item_fields(LONG, "carton", {})["qty"] == "20x50"
    # Overrides typed on the page win, an empty one clears; they are cleaned too.
    f = data.item_fields(ITEM, "item", {"qty": "30", "desc": "", "note": "a^b"})
    assert (f["qty"], f["desc"], f["note"]) == ("30", "", "a b")


def test_payload_default_and_access_preset():
    f = data.item_fields(ITEM, "item", {})
    assert data.payload("{sku}", f) == ("A01_009", None)
    assert data.payload("{sku}*{qty}*{uom}***", f) == ("A01_009*25*Pcs***", None)


@pytest.mark.parametrize("bad", ["A*1", "A^1", "A~1", "A>1", "Á01", 'A"1'])
def test_payload_refuses_values_a_code_cannot_carry(bad):
    value, error = data.payload("{sku}", {"sku": bad})
    assert value == "" and error


def test_payload_needs_its_fields():
    assert (
        data.payload("{sku}*{qty}", {"sku": "A01_009", "qty": ""})[1]
        == "qty is empty, the code needs it"
    )


def test_payload_length_limit():
    assert data.payload("{sku}{note}", {"sku": "A" * 50, "note": "B" * 40})[1].startswith(
        "the code would be 90"
    )


# --- fitting ---------------------------------------------------------------------------------


def test_fit_keeps_short_text_at_full_size():
    f = fit("CH41", 30, 5, 3, 2)
    assert f.lines == ("CH41",) and f.size == 5 and not f.cut


def test_fit_prefers_larger_even_lines_to_one_shrunk_line():
    """D43: one handler for every label."""
    f = fit("Brown Kraft Paper Cup", text_width("Brown Kraft Paper Cup", 5) * 0.9, 5, 3, 2)
    assert f.lines == ("Brown Kraft", "Paper Cup") and f.size == 5
    one = fit("Brown Kraft Paper Cup", 30, 5, 2, 1)
    assert len(one.lines) == 1 and one.size < 5 and not one.cut


def test_fit_keeps_a_location_name_and_its_code_together():
    text = "Lokasi: Rak Cup Besar · 1A, Area Tengah · 3H"
    for width in (25, 30, 40, 60, 90):
        for line in wrap(text, width, 4.5):
            assert not line.startswith("·") and not line.endswith("·")


def test_fit_wraps_when_shrinking_is_not_enough():
    f = fit("Brown Kraft Paper Salad Bowl 1000 ml", 45, 5, 4, 2, bold=True)
    assert len(f.lines) == 2 and not f.cut
    assert all(text_width(line, f.size, True) <= 45 for line in f.lines)


def test_fit_cuts_at_the_minimum_size_with_an_ellipsis():
    f = fit("word " * 40, 30, 5, 3, 2)
    assert f.cut and f.size == 3 and len(f.lines) == 2
    assert f.lines[-1].endswith(ELLIPSIS)
    assert all(text_width(line, 3) <= 30 for line in f.lines)


def test_fit_breaks_a_word_wider_than_the_box():
    lines = wrap("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 20, 5)
    assert len(lines) > 1 and "".join(lines) == "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def test_fit_non_ascii_counts_on_the_safe_side():
    assert text_width("é", 10) >= text_width("e", 10)
    assert fit("Kue Lapis Legit é", 40, 5, 3, 1).lines


def test_fit_empty():
    assert fit("   ", 30, 5, 3, 2).lines == ()


# --- layout ----------------------------------------------------------------------------------


def test_identical_values_render_identically():
    cfg = config.load()
    lay, kind = cfg.layout("item_small"), cfg.type("item")
    f = data.item_fields(ITEM, "item", {})
    assert layout.build(lay, kind, f).ops == layout.build(lay, kind, f).ops


def test_hidden_elements_and_requires():
    cfg = config.load()
    lay = cfg.layout("carton_big")
    built = layout.build(lay, cfg.type("carton"), data.item_fields(LONG, "carton", {}))
    ids = {op.id for op in built.ops}
    # 20x50 → no packs per carton, and its caption goes with it; no date or carton number.
    assert "packs" not in ids and "packs_caption" not in ids
    assert not ids & {"date", "batch", "carton", "note", "location"}
    assert all(e.id != "batch" for e in lay.elements)  # removed (delta D28)
    assert "whole" not in ids  # disabled in the shipped layout
    assert {"sku", "qr", "code128", "box", "box_caption"} <= ids


def test_a_code_error_is_reported_not_drawn():
    cfg = config.load()
    built = layout.build(
        cfg.layout("item_small"),
        cfg.type("item"),
        data.item_fields({**ITEM, "sku": "A01*9"}, "item", {}),
    )
    assert built.errors and not any(isinstance(op, layout.QrOp) for op in built.ops)


def test_code128_too_wide_is_an_error():
    cfg = config.load()
    lay = cfg.layout("location_small")
    # Code 128 is off in the shipped location layout (round 4: QR); switch it on.
    lay = lay.model_copy(
        update={
            "elements": [
                e.model_copy(update={"enabled": True}) if e.kind == "code128" else e
                for e in lay.elements
            ]
        }
    )
    built = layout.build(lay, cfg.type("location"), {"location": "A-VERY-LONG-LOCATION-NAME-123"})
    assert any("Code 128" in e for e in built.errors)


def test_d22_sku_only_fits_the_small_label_but_the_access_format_does_not():
    """LABEL_PRINTING_DELTA D17/D22: SKU only fits Code 128 at 2 dots; the Access format doesn't."""
    assert code128.width_modules("A01_008") * 2 / 8 <= 48
    assert code128.width_modules("A01_008*25*Pcs***") * 2 / 8 > 48


def test_qr_uses_the_largest_module_that_fits():
    cfg = config.load()
    built = layout.build(
        cfg.layout("item_small"), cfg.type("item"), data.item_fields(ITEM, "item", {})
    )
    qr = next(op for op in built.ops if isinstance(op, layout.QrOp))
    assert len(qr.matrix) == 21 and qr.module_dots == int(13.5 * 8) // 21
    assert qr.size <= 13.5


@pytest.mark.parametrize("layout_id", ["item_small", "item_small_sku"])
@pytest.mark.parametrize(
    ("sku", "modules", "module_dots"),
    [("A01_009", 21, 5), ("ABCDEFGHIJKLMNOPQR_1", 25, 4)],
)
def test_item_qr_modules_stay_large_enough_for_a_phone_camera(layout_id, sku, modules, module_dots):
    # A phone camera needs clean modules of at least 4 dots (0.5 mm) at 203 dpi: at 3 dots the
    # smeared hand-made labels needed 2-4x the pixels of a clean QR (2026-12-21 samples). The
    # QR keeps 2 modules of quiet zone to the label's edge and to the text column.
    cfg = config.load()
    lay = cfg.layout(layout_id)
    built = layout.build(lay, cfg.type("item"), data.item_fields({**ITEM, "sku": sku}, "item", {}))
    qr = next(op for op in built.ops if isinstance(op, layout.QrOp))
    assert (len(qr.matrix), qr.module_dots) == (modules, module_dots)
    quiet = 2 * qr.module_dots / layout.DOTS_PER_MM
    stock = cfg.stock(lay.stock)
    assert qr.x + qr.size + quiet <= stock.label_w
    text_right = max(
        el.x + el.w for el in lay.elements if el.kind == "text" and el.y < qr.y + qr.size
    )
    assert text_right + quiet <= qr.x


@pytest.mark.parametrize(("location", "modules"), [("203", 21), ("A-01-02", 21)])
def test_location_qr_modules_match_the_item_labels(location, modules):
    # The location label was left at a 12 mm box (4 dots a module) when the item layouts moved
    # to 13.5 mm (2026-12-21); it gets the same box: 5 dots for a short code, the same quiet zone.
    cfg = config.load()
    lay = cfg.layout("location_small")
    built = layout.build(lay, cfg.type("location"), {"location": location, "cluster": "L2"})
    qr = next(op for op in built.ops if isinstance(op, layout.QrOp))
    assert (len(qr.matrix), qr.module_dots) == (modules, 5)
    quiet = 2 * qr.module_dots / layout.DOTS_PER_MM
    assert qr.x + qr.size + quiet <= cfg.stock(lay.stock).label_w
    text_right = max(el.x + el.w for el in lay.elements if el.kind == "text")
    assert text_right + quiet <= qr.x


def test_rows_two_across_blank_or_copy():
    cfg = config.load()
    labels = [layout.Label(key=str(i)) for i in range(3)]
    small = cfg.stock("small")
    assert [len(r) for r in layout.rows(labels, small, "blank")] == [2, 2]
    assert layout.rows(labels, small, "blank")[-1][1] is None
    assert layout.rows(labels, small, "copy")[-1][1] is labels[2]
    assert len(layout.rows(labels, cfg.stock("big"), "blank")) == 3


# --- renderers -------------------------------------------------------------------------------


def test_zpl_header_and_two_across():
    _, rows, stock = _job("item_small")
    out = zpl.render(rows, stock).decode()
    assert out.startswith("^XA\n^CI28\n^MTT\n^MNY\n^PW824\n^LL160\n")
    # The right-hand label is shifted by 50 + 3 mm = 424 dots.
    assert "^FO12,10^A0N" in out and "^FO436,10^A0N" in out
    assert out.count("^XA") == 1 and out.rstrip().endswith("^PQ1\n^XZ")


def test_zpl_direct_thermal_on_the_big_stock():
    _, rows, stock = _job("carton_big")
    assert "^MTD" in zpl.render(rows, stock).decode()


def test_zpl_never_wraps_with_fb():
    _, rows, stock = _job("item_small")
    for block in re.findall(r"\^FB(\d+),(\d+)", zpl.render(rows, stock).decode()):
        assert block[1] == "1"


def test_zpl_folds_identical_rows_and_copies():
    cfg = config.load()
    lay, kind, stock = cfg.layout("item_small"), cfg.type("item"), cfg.stock("small")
    same = [layout.build(lay, kind, data.item_fields(ITEM, "item", {})) for _ in range(6)]
    out = zpl.render(layout.rows(same, stock, "blank"), stock, copies=2).decode()
    assert out.count("^XA") == 1 and "^PQ6" in out
    mixed = same[:2] + [layout.build(lay, kind, data.item_fields(LONG, "item", {}))] * 2
    out = zpl.render(layout.rows(mixed, stock, "blank"), stock, copies=2).decode()
    assert out.count("^XA") == 4 and out.count("^PQ1") == 4


def test_zpl_darkness_and_speed():
    cfg = config.load()
    stock = cfg.stock("big").model_copy(update={"darkness": 20, "speed": 3})
    out = zpl.render([], stock).decode()
    assert out == ""  # nothing to print
    _, rows, _ = _job("carton_big")
    out = zpl.render(rows, stock).decode()
    assert "~SD20" in out and "^PR3" in out


def test_pdf_one_page_per_row():
    _, rows, stock = _job("item_small")
    out = pdf.render(rows, stock)
    assert out.startswith(b"%PDF-1.4") and out.rstrip().endswith(b"%%EOF")
    assert b"/Count 1" in out and b"/MediaBox [0 0 291.97 56.69]" in out
    _, rows, stock = _job("carton_big")
    assert b"/Count 2" in pdf.render(rows, stock)  # one carton per page


def test_svg_is_true_size_and_escaped():
    cfg = config.load()
    lay, kind, stock = cfg.layout("item_small"), cfg.type("item"), cfg.stock("small")
    label = layout.build(
        lay, kind, data.item_fields({**ITEM, "desc_label": "Cup <12oz> & lid"}, "item", {})
    )
    out = svg.render_row((label, None), stock)
    assert 'width="103mm" height="20mm"' in out
    assert "Cup &lt;12oz&gt; &amp; lid" in out
    assert out.count('class="oc-label-outline"') == 2


@pytest.mark.parametrize("layout_id", LAYOUT_IDS)
def test_golden(layout_id):
    for name, body in _outputs(layout_id).items():
        assert (GOLDEN / name).read_bytes() == body, (
            f"{name} changed: regenerate with --write and look at it"
        )


if __name__ == "__main__" and "--write" in sys.argv:
    GOLDEN.mkdir(exist_ok=True)
    for layout_id in LAYOUT_IDS:
        for name, body in _outputs(layout_id).items():
            (GOLDEN / name).write_bytes(body)
    print(f"wrote {GOLDEN}")


# --- round 6: `below`, location names, the print date ----------------------------------------


def _loc(cluster: str):
    cfg = config.load()
    lay = cfg.layout("location_small")
    built = layout.build(lay, cfg.type("location"), {"location": "203", "cluster": cluster})
    return {op.id: op for op in built.ops if isinstance(op, layout.TextOp)}


def test_the_code_leads_and_the_name_fills_the_rest():
    """LABEL_PRINTING_DELTA D40: the code on top, one size on every label; the name below it as
    large as the rest of the label allows."""
    short, long = _loc("Teras"), _loc("Area Samping Tangga Lt. 4")
    for ops in (short, long):
        assert ops["location"].size == 6.5 and ops["location"].bold
        assert ops["cluster"].y >= ops["location"].y + ops["location"].h
        assert ops["cluster"].y + ops["cluster"].h <= 19
    assert len(short["cluster"].lines) == 1 and short["cluster"].size == 6
    # Two larger lines, not one line shrunk to fit.
    assert len(long["cluster"].lines) == 2 and long["cluster"].size >= 4


def test_every_name_on_the_map_fits_its_label():
    clusters = json.loads(
        (Path(__file__).parents[2] / "tools/warehouse-layout/cluster-locations.json").read_text()
    )["clusters"]
    for entry in clusters.values():
        name = _loc(entry["label"])["cluster"]
        assert all(len(x.text) > 1 for x in name.lines), "a lone floor number"
        assert name.size >= 4 and " ".join(x.text for x in name.lines) == entry["label"]


def test_a_location_without_a_name_shows_its_code_large():
    """`unless`: the large code stands in when the map has no name for the location."""
    ops = _loc("")
    assert set(ops) == {"location_alone"} and ops["location_alone"].size == 7
    named = _loc("L2 Cluster 1")
    assert set(named) == {"cluster", "location"}


def test_below_takes_a_hidden_elements_place():
    cfg = config.load()
    lay = cfg.layout("location_small")
    code, name = lay.elements[:2]
    elements = [
        code.model_copy(update={"enabled": False}),
        name.model_copy(update={"below": code.id, "gap": 0.6}),
    ]
    lay = lay.model_copy(update={"elements": elements})
    built = layout.build(lay, cfg.type("location"), {"location": "203", "cluster": "L2"})
    ops = {op.id: op for op in built.ops if isinstance(op, layout.TextOp)}
    assert "location" not in ops
    assert ops["cluster"].y == pytest.approx(1.2 + 0.6)


def test_below_must_name_an_earlier_text_element():
    templates, stocks = _raw()
    templates = copy.deepcopy(templates)
    lay = next(x for x in templates["layouts"] if x["id"] == "location_small")
    lay["elements"][0]["below"] = "cluster"  # a later element
    with pytest.raises(ValueError, match="below"):
        config.check(LabelTemplates.model_validate(templates), LabelStocks.model_validate(stocks))


def test_location_label_name_dot_code():
    assert data.item_fields(ITEM, "carton", {})["location_label"] == "L2 Cluster 1 · 203"
    plain = {k: v for k, v in ITEM.items() if k != "location_names"}
    assert data.item_fields(plain, "carton", {})["location_label"] == "203"
    several = {**ITEM, "location": "101, 203", "location_names": {"203": "L2 Cluster 1"}}
    assert data.item_fields(several, "carton", {})["location_label"] == "101, L2 Cluster 1 · 203"
    assert data.item_fields(ITEM, "carton", {"location": ""})["location_label"] == ""


def test_middle_dot_has_a_width_and_renders_everywhere():
    assert text_width("·", 10) < text_width("a", 10)
    _, rows, stock = _job("carton_big")
    assert "· 203" in svg.render_row(rows[0], stock)
    assert "· 203".encode() in zpl.render(rows, stock)
    assert b"\xb7 203" in pdf.render(rows, stock)


def test_item_qty_follows_the_name():
    """Round 7: bare `25 Pcs` right under the name; it moves up when the name takes one line."""
    cfg = config.load()
    lay, kind = cfg.layout("item_small"), cfg.type("item")
    short = layout.build(lay, kind, data.item_fields(ITEM, "item", {}))
    long = layout.build(lay, kind, data.item_fields(LONG, "item", {}))
    ops = [{op.id: op for op in b.ops if isinstance(op, layout.TextOp)} for b in (short, long)]
    assert ops[0]["qty"].lines[0].text == "25 Pcs"
    assert len(ops[0]["desc"].lines) == 1 and len(ops[1]["desc"].lines) == 2
    assert ops[0]["qty"].y < ops[1]["qty"].y
    gap = next(e.gap for e in lay.elements if e.id == "qty")
    assert ops[0]["qty"].y == pytest.approx(ops[0]["desc"].y + ops[0]["desc"].h + gap)
    # D42: the quantity is printed at the name's size, the SKU bold under the QR.
    assert ops[0]["qty"].size == ops[0]["desc"].size == 4
    assert ops[1]["qty"].size == ops[1]["desc"].size < 4
    assert ops[0]["sku"].size == 3.3 and ops[0]["sku"].bold


def _item_texts(**fields):
    cfg = config.load()
    values = {"sku": "A01_009", "qty": "50", "uom": "Pcs", **fields}
    label = layout.build(cfg.layout("item_small"), cfg.type("item"), values)
    return label, {op.id: op for op in label.ops if isinstance(op, layout.TextOp)}


def test_item_name_wraps_like_the_location_name():
    """D42: two larger, even lines rather than one line shrunk to fit; never a third."""
    _, ops = _item_texts(desc="Paper cup 8 oz polos putih")
    assert ops["desc"].size == 4 and len(ops["desc"].lines) == 2
    label, ops = _item_texts(desc="Cetakan cupcake motif bunga warna-warni ukuran besar isi campur")
    assert len(ops["desc"].lines) == 2 and label.warnings


@pytest.mark.parametrize("sku", ["A01_009", "GUDANG_A01_009"])
@pytest.mark.parametrize("desc", ["CH41", "Paper cup 8 oz polos putih"])
@pytest.mark.parametrize("note", ["+tutup", "+tutup hitam", "+tutup hitam, sedotan, stiker, pita"])
def test_item_note_takes_the_rest(sku, desc, note):
    """D42: under the quantity, down to the label's edge, clear of the SKU however long."""
    _, ops = _item_texts(sku=sku, desc=desc, note=note)
    assert ops["note"].y >= ops["qty"].y + ops["qty"].h
    assert ops["note"].y + ops["note"].h <= 19.4 + 1e-6
    right = max(x.x + text_width(x.text, ops["note"].size, True) for x in ops["note"].lines)
    assert right <= ops["sku"].lines[0].x - layout.BESIDE_GAP + 1e-6
    if note == "+tutup":  # recognizable under a two-line name and the quantity
        assert ops["note"].size >= 3


def test_fit_never_wraps_past_the_box_height():
    text = "+tutup hitam, sedotan terpisah, stiker dua lembar"
    f = fit(text, 32, 4, 2.4, 2, True, 3.6)
    assert len(f.lines) == 1 and f.cut


@pytest.mark.parametrize("key", ["size_of", "left_of"])
def test_references_must_name_an_earlier_text_element(key):
    cfg = config.load()
    lay = cfg.layout("item_small").model_dump()
    lay["elements"][0][key] = "sku"  # a later element
    with pytest.raises(ValueError, match=key):
        LabelLayout.model_validate(lay).check(cfg.stock("small"))


def test_a_long_unnamed_location_code_wraps_instead_of_being_cut():
    cfg = config.load()
    built = layout.build(
        cfg.layout("location_small"), cfg.type("location"), {"location": "GUDANG-BELAKANG-RAK-07"}
    )
    op = next(o for o in built.ops if isinstance(o, layout.TextOp))
    assert [line.text for line in op.lines] == ["GUDANG-BELA", "KANG-RAK-07"]
    assert not built.warnings
