"""Make the app's layout files from the floor plan: warehouse-layout.json (schema v2) and
cluster-locations.json (the code and readable name of each cluster).

Usage (from this directory; openpyxl is a backend dependency):

    uv run --project ../../backend python layout_to_json.py [--plot plots/]

Both files are generated; edit Layout.xlsx or AREAS in layout_source.py instead. Schema and rules:
backend/src/domain/layout_data.py. The bounded regions are clusters (areas and racks), stairs,
lifts and toilets; there are no rooms, so the office, the pantry or a wall is a cluster without
a name (it holds nothing). On each floor the largest region left is the walkable floor.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for path in (HERE, HERE.parents[1] / "backend" / "src" / "domain"):
    sys.path.insert(0, str(path))
import layout_data  # noqa: E402
from layout_source import (  # noqa: E402
    AREAS,
    FIRST_COL,
    FLOORS,
    LAST_COL,
    TERRACE,
    TEXT_BOX,
    labels,
    read_plan,
)

COL_W, ROW_H = 19.2, 20.0
MIN_CELLS = 3  # smaller leftovers are drawing details, not regions
TERRACE_COLS = 12  # FIRST_COL..13 in the plan
FLOOR_1_LEFT = 7


def _place(floor: int, r: int, c: int) -> tuple[int, int]:
    """A plan cell on its floor's own grid, with one empty cell around it. The terrace, drawn above
    floor 1 in the plan, stands in front of it (left), as in the building."""
    top = FLOORS[floor][0]
    if floor == 1:
        if r <= TERRACE[1]:
            return r - TERRACE[0] + 2, c
        return r - top + 2, c - FLOOR_1_LEFT + FIRST_COL + TERRACE_COLS
    return r - top + 2, c


def _runs(cells) -> list[list[int]]:
    out: list[list[int]] = []
    for r, c in sorted(cells):
        if out and out[-1][0] == r and out[-1][2] == c - 1:
            out[-1][2] = c
        else:
            out.append([r, c, c])
    return out


def _leftovers(bands, taken, above, left) -> list[set[tuple[int, int]]]:
    """The regions of the floor that AREAS doesn't name, largest first."""
    todo = {
        (r, c)
        for (top, bottom), first, last in bands
        for r in range(top, bottom + 1)
        for c in range(first, last + 1)
    } - taken
    found = []
    while todo:
        start = todo.pop()
        cells, queue = {start}, [start]
        while queue:
            r, c = queue.pop()
            for step, line in (
                ((r - 1, c), (r, c) in above),
                ((r + 1, c), (r + 1, c) in above),
                ((r, c - 1), (r, c) in left),
                ((r, c + 1), (r, c + 1) in left),
            ):
                if not line and step in todo:
                    todo.remove(step)
                    cells.add(step)
                    queue.append(step)
        found.append(cells)
    return sorted((f for f in found if len(f) >= MIN_CELLS), key=lambda f: (-len(f), min(f)))


def _floor_of(row: int) -> int:
    if row <= TERRACE[1]:
        return 1
    return next(f for f, (top, bottom) in FLOORS.items() if top <= row <= bottom)


def _special(kind: str, name: str) -> tuple[str, str, str] | None:
    """(kind, id suffix, name) of a landmark; the stairs up are too narrow for the full name."""
    if kind == "tangga":
        up = name.startswith("Naik")
        return "stairs", "tangga-naik" if up else "tangga-turun", "Naik" if up else name
    return {"Lift": ("lift", "lift", "Lift"), "Toilet": ("wc", "toilet", "Toilet")}.get(name)


def build() -> tuple[dict, dict]:
    """(warehouse-layout.json, cluster-locations.json)."""
    above, left, plan = read_plan()
    names = labels()
    clusters = {}
    floors = []
    for floor, (top, bottom) in FLOORS.items():
        bands = [((top, bottom), FLOOR_1_LEFT if floor == 1 else FIRST_COL, LAST_COL)]
        if floor == 1:
            bands.append((TERRACE, FIRST_COL, FIRST_COL + TERRACE_COLS - 1))
        regions, unnamed, taken = [], [], set()
        for ref, kind, code, name in AREAS:
            cells = plan[ref]
            if _floor_of(min(cells)[0]) != floor:
                continue
            taken |= cells
            special = _special(kind, name)
            if not code and not special:
                unnamed.append(cells)
                continue
            r0, c0, r1, c1 = TEXT_BOX.get(
                ref,
                (
                    min(r for r, _ in cells),
                    min(c for _, c in cells),
                    max(r for r, _ in cells),
                    max(c for _, c in cells),
                ),
            )
            (ra, ca), (rb, cb) = _place(floor, r0, c0), _place(floor, r1, c1)
            region_kind, suffix, shown = special or ("cluster", code.lower(), code)
            regions.append(
                {
                    "id": f"L{floor}-{suffix}",
                    "kind": region_kind,
                    "name": shown,
                    "labelAt": [
                        round((ca - 1 + cb) * COL_W / 2, 1),
                        round((ra - 1 + rb) * ROW_H / 2, 1),
                    ],
                    "cells": _runs(_place(floor, *at) for at in cells),
                }
            )
            if code:
                clusters[f"L{floor}-{suffix}"] = {"locations": [code], "label": names[code]}
        walk, *rest = _leftovers(bands, taken, above, left)
        for i, cells in enumerate([walk, *unnamed, *rest]):
            regions.append(
                {
                    "id": f"L{floor}-cluster-{i}" if i else f"L{floor}-floor",
                    "kind": "cluster" if i else "floor",
                    "name": None,
                    "labelAt": None,
                    "cells": _runs(_place(floor, *at) for at in cells),
                }
            )
        below, right = set(), set()  # (row, col) under it; (col, row) right of it
        for (t, b), first, last in bands:
            for r in range(t, b + 1):
                for c in range(first, last + 1):
                    row, col = _place(floor, r, c)
                    if (r, c) in above:
                        below.add((row - 1, col))
                    if (r + 1, c) in above:
                        below.add((row, col))
                    if (r, c) in left:
                        right.add((col - 1, row))
                    if (r, c + 1) in left:
                        right.add((col, row))
        cols = _place(floor, top, LAST_COL)[1] + 1
        rows = bottom - top + 3
        floors.append(
            {
                "index": floor,
                "name": f"Lantai {floor}",
                "grid": {
                    "colX": [round(i * COL_W, 2) for i in range(cols + 1)],
                    "rowY": [round(i * ROW_H, 2) for i in range(rows + 1)],
                },
                "outlines": {
                    "below": [list(x) for x in sorted(below)],
                    "right": [list(x) for x in sorted(right)],
                },
                "regions": regions,
            }
        )
    layout = {
        "version": layout_data.LAYOUT_VERSION,
        "source": "Layout.xlsx",
        "units": "px at 100% zoom (1 column = 19.2, 1 row = 20)",
        "locationRule": "exact",
        "floors": floors,
        "connectors": {
            "stairs": [
                {"lower": f"L{f}-tangga-naik", "upper": f"L{f + 1}-tangga-turun"}
                for f in list(FLOORS)[:-1]
            ],
            "lift": [f"L{f}-lift" for f in FLOORS],
        },
    }
    clusters = {"version": layout_data.CLUSTERS_VERSION, "clusters": dict(sorted(clusters.items()))}
    layout_data.validate(layout, clusters)
    return layout, clusters


KIND_FILL = {
    "cluster": "#d9d9d9",
    "stairs": "#f2d7a6",
    "lift": "#c9dcf2",
    "wc": "#d8ecd0",
    "floor": "#ffffff",
}


def plot(layout: dict, clusters: dict, out_dir: Path) -> list[Path]:
    """One SVG per floor for checking the regions and labels by eye (README)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for floor in layout_data.merge(layout, clusters)["floors"]:
        xs, ys = floor["grid"]["colX"], floor["grid"]["rowY"]
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{xs[-1]:.0f}" height="{ys[-1]:.0f}"'
            ' font-family="sans-serif" font-size="11"><rect width="100%" height="100%" fill="#eee"/>'
        ]
        for region in floor["regions"]:
            named = region["name"] or region["kind"] == "floor"
            fill = KIND_FILL[region["kind"]] if named else "#f4f4f4"
            for r, c0, c1 in region["cells"]:
                parts.append(
                    f'<rect x="{xs[c0 - 1]}" y="{ys[r - 1]}" width="{xs[c1] - xs[c0 - 1]:.1f}"'
                    f' height="{ROW_H}" fill="{fill}"/>'
                )
        for r, c in floor["outlines"]["below"]:
            parts.append(f'<path d="M{xs[c - 1]} {ys[r]}H{xs[c]}" stroke="#333"/>')
        for c, r in floor["outlines"]["right"]:
            parts.append(f'<path d="M{xs[c]} {ys[r - 1]}V{ys[r]}" stroke="#333"/>')
        for region in floor["regions"]:
            if region["labelAt"]:
                x, y = region["labelAt"]
                text = region["name"] + (f" {region['label']}" if region.get("label") else "")
                parts.append(f'<text x="{x}" y="{y + 4}" text-anchor="middle">{text}</text>')
        path = out_dir / f"lantai-{floor['index']}.svg"
        path.write_text("\n".join([*parts, "</svg>"]), encoding="utf-8")
        written.append(path)
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plot", type=Path, help="write one SVG per floor to this directory")
    args = ap.parse_args()
    try:
        layout, clusters = build()
    except layout_data.LayoutError as exc:
        raise SystemExit("\n".join(["Nothing written:", *exc.problems])) from exc
    for name, data, sep in (
        ("warehouse-layout.json", layout, {"separators": (",", ":")}),
        ("cluster-locations.json", clusters, {"indent": 2}),
    ):
        (HERE / name).write_text(
            json.dumps(data, ensure_ascii=False, **sep) + "\n", encoding="utf-8"
        )
    if args.plot:
        plot(layout, clusters, args.plot)


if __name__ == "__main__":
    main()
