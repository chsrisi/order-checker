"""Warehouse layout data, schema v2 (IMPLEMENTATION_PLAN T13.5, T13.6; P-85, P-86;
FINDER_MAP_SPEC §3).

Two files, both in the read-only ``data/warehouse/`` volume on the server and committed under
``tools/warehouse-layout/``:

* ``warehouse-layout.json``: generated from ``Layout.xlsx``. Floors, each with a grid, the
  outlines (cell edges drawn as lines; never walls) and regions of kind ``cluster`` (holds
  stock), ``stairs`` / ``lift`` / ``wc`` (landmarks) and ``floor`` (the walkable space, one per
  floor). An unnamed cluster has ``name: null`` and holds no stock.
* ``cluster-locations.json``: generated with it. Per named cluster id, the location values that
  map to it and the readable label: ``{"version": 1, "clusters": {"L2-2g": {"locations":
  ["2G"], "label": "Area Lift Lt. 2"}}}``.

Labels are unique because a typed label stands for its location (V2_STOCK_DELTA round 9, MQ11c;
kept in LABEL_PRINTING_DELTA D37).

Dependency-free on purpose: the converter in ``tools/`` imports this file by path.
"""

from __future__ import annotations

import copy
from typing import Any

LAYOUT_VERSION = 2
CLUSTERS_VERSION = 1
REGION_KINDS = ("cluster", "stairs", "lift", "wc", "floor")
LOCATION_RULES = ("exact", "prefix")


class LayoutError(ValueError):
    """The layout or the cluster file breaks a rule; ``problems`` lists each one."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def norm(text: str) -> str:
    """How labels and locations compare (V2_STOCK_DELTA round 9, MQ11c): spaces trimmed and
    collapsed, case ignored."""
    return " ".join(str(text).split()).casefold()


def regions(layout: dict[str, Any]):
    """Every region with its floor index."""
    for floor in layout.get("floors", []):
        for region in floor.get("regions", []):
            yield floor.get("index"), region


def named_clusters(layout: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for _, r in regions(layout) if r.get("kind") == "cluster" and r.get("name")}


def _check_layout(layout: dict[str, Any], problems: list[str]) -> None:
    if layout.get("version") != LAYOUT_VERSION:
        problems.append(f"layout version must be {LAYOUT_VERSION}")
    if layout.get("locationRule") not in LOCATION_RULES:
        problems.append(f"locationRule must be one of {', '.join(LOCATION_RULES)}")
    seen: set[str] = set()
    for floor in layout.get("floors", []):
        grid = floor.get("grid", {})
        rows, cols = len(grid.get("rowY", [])) - 1, len(grid.get("colX", [])) - 1
        floors_here = 0
        for region in floor.get("regions", []):
            rid = region.get("id")
            if not rid or rid in seen:
                problems.append(f"region id {rid!r} missing or used twice")
            seen.add(rid)
            if region.get("kind") not in REGION_KINDS:
                problems.append(f"{rid}: unknown kind {region.get('kind')!r}")
            floors_here += region.get("kind") == "floor"
            for run in region.get("cells", []):
                r, c0, c1 = run
                if not (1 <= r <= rows and 1 <= c0 <= c1 <= cols):
                    problems.append(f"{rid}: cell run {run} outside the {rows}×{cols} grid")
                    break
        if floors_here > 1:
            problems.append(f"{floor.get('name')}: more than one floor region")
    kinds = {r["id"]: r.get("kind") for _, r in regions(layout) if r.get("id")}
    connectors = layout.get("connectors", {})
    for pair in connectors.get("stairs", []):
        for end in ("lower", "upper"):
            if kinds.get(pair.get(end)) != "stairs":
                problems.append(f"stairs connector {pair} names no stairs region")
    for rid in connectors.get("lift", []):
        if kinds.get(rid) != "lift":
            problems.append(f"lift connector {rid!r} names no lift region")


def _check_clusters(layout: dict[str, Any], clusters: dict[str, Any], problems: list[str]) -> None:
    if clusters.get("version") != CLUSTERS_VERSION:
        problems.append(f"cluster file version must be {CLUSTERS_VERSION}")
    drawn = named_clusters(layout)
    entries: dict[str, Any] = clusters.get("clusters", {})
    labels: dict[str, str] = {}
    owners: dict[str, str] = {}  # location -> cluster id
    for cid, entry in entries.items():
        if cid not in drawn:
            problems.append(f"{cid}: not a named cluster in the layout")
        label = entry.get("label")
        if not isinstance(label, str) or not label.strip():
            problems.append(f"{cid}: label missing")
        elif norm(label) in labels:
            problems.append(f"{cid}: label {label!r} also used by {labels[norm(label)]}")
        else:
            labels[norm(label)] = cid
        for loc in entry.get("locations", []):
            if not isinstance(loc, str) or not loc.strip():
                problems.append(f"{cid}: empty location")
            elif norm(loc) in owners:
                problems.append(f"{cid}: location {loc!r} also in {owners[norm(loc)]}")
            else:
                owners[norm(loc)] = cid
    # A label must never read as another cluster's location or id (typed input, MQ11c).
    for key, cid in labels.items():
        if key in owners and owners[key] != cid:
            problems.append(f"{cid}: label equals a location of {owners[key]}")
        other = next((o for o in entries if o != cid and norm(o) == key), None)
        if other:
            problems.append(f"{cid}: label equals the id of {other}")
    if layout.get("locationRule") == "prefix":
        locs = list(owners.items())
        for a, ca in locs:
            for b, cb in locs:
                if ca != cb and b.startswith(a):
                    problems.append(f"prefix {a!r} of {ca} also matches {b!r} of {cb}")


def validate(layout: dict[str, Any], clusters: dict[str, Any]) -> None:
    """Raises :class:`LayoutError` listing every problem (P-86)."""
    problems: list[str] = []
    _check_layout(layout, problems)
    _check_clusters(layout, clusters, problems)
    if problems:
        raise LayoutError(problems)


def merge(layout: dict[str, Any], clusters: dict[str, Any]) -> dict[str, Any]:
    """The layout as served: each cluster region gains ``locations`` and ``label`` (none for
    an unnamed cluster, or a named one without an entry yet)."""
    out = copy.deepcopy(layout)
    entries = clusters.get("clusters", {})
    for _, region in regions(out):
        if region.get("kind") != "cluster":
            continue
        entry = entries.get(region["id"]) if region.get("name") else None
        region["locations"] = list(entry.get("locations", [])) if entry else []
        region["label"] = entry.get("label") if entry else None
    return out


class LabelIndex:
    """Location → cluster label, by the layout's rule (``exact``: equal; ``prefix``: the longest
    location value the stock location starts with), compared with :func:`norm`."""

    def __init__(self, merged: dict[str, Any]):
        self.rule = merged.get("locationRule", "exact")
        self.locations: list[str] = sorted(
            loc
            for _, region in regions(merged)
            if region.get("kind") == "cluster"
            for loc in region.get("locations", [])
        )
        self._entries: list[tuple[str, str]] = sorted(
            (
                (norm(loc), region["label"])
                for _, region in regions(merged)
                if region.get("kind") == "cluster" and region.get("label")
                for loc in region.get("locations", [])
            ),
            key=lambda e: -len(e[0]),
        )

    def label(self, location: str | None) -> str | None:
        if not location or not location.strip():
            return None
        key = norm(location)
        for loc, label in self._entries:
            if key == loc or (self.rule == "prefix" and key.startswith(loc)):
                return label
        return None
