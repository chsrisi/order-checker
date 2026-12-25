"""T13.5 (P-85, P-86): layout schema v2 from Layout.xlsx, cluster-locations.json, validation."""

import copy
import importlib.util
import json
import re
from pathlib import Path

import pytest

from src.domain import layout_data
from src.domain.layout_data import LayoutError

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "warehouse-layout"


@pytest.fixture(scope="module")
def generated():
    """What the tools make of Layout.xlsx now: (layout, clusters)."""
    spec = importlib.util.spec_from_file_location("layout_to_json", TOOLS / "layout_to_json.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build()


@pytest.fixture
def layout():
    return json.loads((TOOLS / "warehouse-layout.json").read_text())


@pytest.fixture
def clusters():
    return json.loads((TOOLS / "cluster-locations.json").read_text())


def _size(region):
    return sum(c1 - c0 + 1 for _, c0, c1 in region["cells"])


def test_the_converter_reproduces_the_committed_files(generated, layout, clusters):
    assert generated == (layout, clusters)
    layout_data.validate(layout, clusters)


def test_the_printed_map_is_committed():
    assert (TOOLS / "denah-gudang-a4.pdf").read_bytes().startswith(b"%PDF-")


def test_schema_v2_has_no_rooms_or_walls(layout):
    assert layout["version"] == 2 and layout["locationRule"] == "exact"
    kinds = {r["kind"] for _, r in layout_data.regions(layout)}
    assert kinds == {"cluster", "stairs", "lift", "wc", "floor"}
    for floor in layout["floors"]:
        assert "walls" not in floor and "rooms" not in floor and "youAreHere" not in floor
        assert set(floor["outlines"]) == {"below", "right"}


def test_the_largest_unnamed_region_is_the_floor(layout):
    """MQ3: the walkable floor."""
    for floor in layout["floors"]:
        (walk,) = [r for r in floor["regions"] if r["kind"] == "floor"]
        unnamed = [r for r in floor["regions"] if r["kind"] == "cluster" and not r["name"]]
        assert unnamed, "the office, pantry, walls and balcony are clusters without a name"
        assert _size(walk) > 100


def test_no_cell_belongs_to_two_regions(layout):
    for floor in layout["floors"]:
        cells = [
            (r, c) for g in floor["regions"] for r, c0, c1 in g["cells"] for c in range(c0, c1 + 1)
        ]
        assert len(cells) == len(set(cells))


def test_codes_and_names(layout, clusters):
    """LABEL_PRINTING_DELTA D35, D37: floor digit + letter, no E, I, L or O; names unique."""
    entries = clusters["clusters"]
    assert set(layout_data.named_clusters(layout)) == set(entries) and len(entries) == 33
    for cid, entry in entries.items():
        (code,) = entry["locations"]
        assert re.fullmatch(r"[1-4][A-DF-HJKMNP-Z]", code) and cid == f"L{code[0]}-{code.lower()}"
    assert entries["L1-1a"]["label"] == "Teras"  # one floor only: the name alone
    assert entries["L3-3h"]["label"] == "Area Tengah Lt. 3"
    assert layout_data.LabelIndex(layout_data.merge(layout, clusters)).locations[:2] == ["1A", "1B"]


def _problems(layout, clusters):
    with pytest.raises(LayoutError) as exc:
        layout_data.validate(layout, clusters)
    return " | ".join(exc.value.problems)


def test_validation_refuses_each_broken_rule(layout, clusters):
    c = clusters["clusters"]

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-2f"]["locations"] = ["2G"]
    assert "location '2G' also in" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-2f"]["label"] = " area lift  lt. 2 "
    assert "also used by" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-2f"]["label"] = "2g"  # reads as cluster 2G's location
    assert "label equals a location of L2-2g" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-2f"]["label"] = "l2-2g"
    assert "label equals the id of L2-2g" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L4-cluster-1"] = {"locations": ["401"], "label": "L4 Cluster 1"}
    broken["clusters"]["L9-nowhere"] = {"locations": ["999"], "label": "Nowhere"}
    text = _problems(layout, broken)
    assert "L4-cluster-1: not a named cluster" in text and "L9-nowhere: not a named cluster" in text

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-2f"]["label"] = "  "
    assert "label missing" in _problems(layout, broken)

    bad = copy.deepcopy(layout)
    bad["floors"][1]["regions"][0]["cells"].append([99, 1, 2])
    assert "outside the" in _problems(bad, clusters)

    bad = copy.deepcopy(layout)
    bad["floors"][0]["regions"][0]["kind"] = "room"
    assert "unknown kind 'room'" in _problems(bad, clusters)

    bad = copy.deepcopy(layout)
    bad["connectors"]["lift"].append("L2-2g")
    assert "names no lift region" in _problems(bad, clusters)
    assert c  # the committed file itself stays valid (first test)


def test_the_prefix_rule_refuses_overlapping_prefixes(layout, clusters):
    prefixed = copy.deepcopy(layout)
    prefixed["locationRule"] = "prefix"
    layout_data.validate(prefixed, clusters)  # two-character codes never prefix each other
    overlapping = copy.deepcopy(clusters)
    overlapping["clusters"]["L2-2f"]["locations"] = ["2"]
    assert "prefix '2' of L2-2f also matches" in _problems(prefixed, overlapping)


def test_merge_adds_locations_and_labels(layout, clusters):
    merged = layout_data.merge(layout, clusters)
    regions = {r["id"]: r for _, r in layout_data.regions(merged)}
    assert (
        regions["L2-2g"]["locations"] == ["2G"] and regions["L2-2g"]["label"] == "Area Lift Lt. 2"
    )
    assert regions["L4-cluster-1"]["locations"] == [] and regions["L4-cluster-1"]["label"] is None
    assert "locations" not in regions["L2-lift"]
    assert "locations" not in next(iter(layout_data.regions(layout)))[1]  # input untouched


def test_norm_ignores_case_and_spaces():
    assert layout_data.norm("  L2   Cluster 3 ") == layout_data.norm("l2 cluster 3")


def test_labels_by_location_exact_and_prefix(layout, clusters):
    merged = layout_data.merge(layout, clusters)
    labels = layout_data.LabelIndex(merged)
    assert labels.label(" 2g ") == "Area Lift Lt. 2"
    assert labels.label("2G01") is None and labels.label("") is None and labels.label(None) is None
    merged["locationRule"] = "prefix"
    assert layout_data.LabelIndex(merged).label("2G01") == "Area Lift Lt. 2"
