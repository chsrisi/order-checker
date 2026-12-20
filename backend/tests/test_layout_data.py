"""T13.5 (P-85, P-86): layout schema v2 from Layout.xlsx, cluster-locations.json, validation."""

import copy
import importlib.util
import json
import warnings
from pathlib import Path

import pytest

from src.domain import layout_data
from src.domain.layout_data import LayoutError

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "warehouse-layout"


@pytest.fixture(scope="module")
def converter():
    spec = importlib.util.spec_from_file_location("layout_to_json", TOOLS / "layout_to_json.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.QUIET = True
    return module


@pytest.fixture(scope="module")
def generated(converter):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # openpyxl: text boxes are read from the zip instead
        return converter.to_layout(converter.read_floors(str(TOOLS / "Layout.xlsx")))


@pytest.fixture
def layout():
    return json.loads((TOOLS / "warehouse-layout.json").read_text())


@pytest.fixture
def clusters():
    return json.loads((TOOLS / "cluster-locations.json").read_text())


def _size(region):
    return sum(c1 - c0 + 1 for _, c0, c1 in region["cells"])


def test_the_converter_reproduces_the_committed_files(converter, generated, layout, clusters):
    assert generated == layout
    again, added = converter.update_clusters(generated, copy.deepcopy(clusters))
    assert added == [] and again == clusters
    layout_data.validate(layout, clusters)


def test_schema_v2_has_no_rooms_or_walls(layout):
    assert layout["version"] == 2 and layout["locationRule"] == "exact"
    kinds = {r["kind"] for _, r in layout_data.regions(layout)}
    assert kinds == {"cluster", "stairs", "lift", "wc", "floor"}
    for floor in layout["floors"]:
        assert "walls" not in floor and "rooms" not in floor and "youAreHere" not in floor
        assert set(floor["outlines"]) == {"below", "right"}


def test_the_largest_unnamed_region_is_the_floor(layout):
    """MQ3: the walkable floor, 518/190/350/343 cells (FINDER_MAP_SPEC §2)."""
    sizes = []
    for floor in layout["floors"]:
        (walk,) = [r for r in floor["regions"] if r["kind"] == "floor"]
        unnamed = [r for r in floor["regions"] if r["kind"] == "cluster" and not r["name"]]
        assert all(_size(walk) > _size(r) for r in unnamed)
        sizes.append(_size(walk))
    assert sizes == [518, 190, 350, 343]


def test_rak_is_location_101_and_every_named_cluster_has_a_label(layout, clusters):
    assert clusters["clusters"]["L1-rak"]["locations"] == ["101"]  # MQ12
    named = layout_data.named_clusters(layout)
    assert set(named) == set(clusters["clusters"])
    assert clusters["clusters"]["L2-203"] == {"locations": ["203"], "label": "L2 Cluster 1"}


def test_new_clusters_get_default_labels_and_written_ones_stay(converter, layout, clusters):
    edited = copy.deepcopy(clusters)
    edited["clusters"]["L2-210"]["label"] = "L2 Rak besar"
    del edited["clusters"]["L2-203"]
    out, added = converter.update_clusters(layout, edited)
    assert added == ["L2-203"]
    assert out["clusters"]["L2-210"]["label"] == "L2 Rak besar"  # never rewritten
    # 7 entries left on Lantai 2, so 8 is next; "L2 Cluster 8" is taken (201), so 9.
    assert out["clusters"]["L2-203"] == {"locations": ["203"], "label": "L2 Cluster 9"}
    layout_data.validate(layout, out)


def test_a_first_run_numbers_each_floor_in_reading_order(converter, layout):
    out, added = converter.update_clusters(layout, None)
    assert len(added) == 15
    l2 = {cid: e["label"] for cid, e in out["clusters"].items() if cid.startswith("L2-")}
    assert l2["L2-203"] == "L2 Cluster 1"  # top-left first
    assert sorted(l2.values()) == [f"L2 Cluster {n}" for n in range(1, 9)]


def _problems(layout, clusters):
    with pytest.raises(LayoutError) as exc:
        layout_data.validate(layout, clusters)
    return " | ".join(exc.value.problems)


def test_validation_refuses_each_broken_rule(layout, clusters):
    c = clusters["clusters"]

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-204"]["locations"] = ["203"]
    assert "location '203' also in" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-204"]["label"] = " l2  cluster 1 "
    assert "also used by" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-204"]["label"] = "203"  # reads as cluster 203's location
    assert "label equals a location of L2-203" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-204"]["label"] = "l2-203"
    assert "label equals the id of L2-203" in _problems(layout, broken)

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L4-cluster-1"] = {"locations": ["401"], "label": "L4 Cluster 1"}
    broken["clusters"]["L9-nowhere"] = {"locations": ["999"], "label": "Nowhere"}
    text = _problems(layout, broken)
    assert "L4-cluster-1: not a named cluster" in text and "L9-nowhere: not a named cluster" in text

    broken = copy.deepcopy(clusters)
    broken["clusters"]["L2-204"]["label"] = "  "
    assert "label missing" in _problems(layout, broken)

    bad = copy.deepcopy(layout)
    bad["floors"][1]["regions"][0]["cells"].append([99, 1, 2])
    assert "outside the" in _problems(bad, clusters)

    bad = copy.deepcopy(layout)
    bad["floors"][0]["regions"][0]["kind"] = "room"
    assert "unknown kind 'room'" in _problems(bad, clusters)

    bad = copy.deepcopy(layout)
    bad["connectors"]["lift"].append("L2-203")
    assert "names no lift region" in _problems(bad, clusters)
    assert c  # the committed file itself stays valid (first test)


def test_the_prefix_rule_refuses_overlapping_prefixes(layout, clusters):
    prefixed = copy.deepcopy(layout)
    prefixed["locationRule"] = "prefix"
    layout_data.validate(prefixed, clusters)  # 201…210 never prefix each other
    overlapping = copy.deepcopy(clusters)
    overlapping["clusters"]["L2-204"]["locations"] = ["20"]
    assert "prefix '20' of L2-204 also matches" in _problems(prefixed, overlapping)


def test_merge_adds_locations_and_labels(layout, clusters):
    merged = layout_data.merge(layout, clusters)
    regions = {r["id"]: r for _, r in layout_data.regions(merged)}
    assert (
        regions["L2-203"]["locations"] == ["203"] and regions["L2-203"]["label"] == "L2 Cluster 1"
    )
    assert regions["L4-cluster-1"]["locations"] == [] and regions["L4-cluster-1"]["label"] is None
    assert "locations" not in regions["L2-lift"]
    assert "locations" not in next(iter(layout_data.regions(layout)))[1]  # input untouched


def test_norm_ignores_case_and_spaces():
    assert layout_data.norm("  L2   Cluster 3 ") == layout_data.norm("l2 cluster 3")


def test_labels_by_location_exact_and_prefix(layout, clusters):
    merged = layout_data.merge(layout, clusters)
    labels = layout_data.LabelIndex(merged)
    assert labels.label(" 203 ") == "L2 Cluster 1"
    assert labels.label("101") == clusters["clusters"]["L1-rak"]["label"]
    assert labels.label("203-2") is None and labels.label("") is None and labels.label(None) is None
    merged["locationRule"] = "prefix"
    assert layout_data.LabelIndex(merged).label("203-2") == "L2 Cluster 1"
