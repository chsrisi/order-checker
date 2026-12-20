"""Convert the warehouse Layout.xlsx (one sheet per floor, outlines drawn as cell borders,
cluster names as cell text or text boxes) into warehouse-layout.json (schema v2), and keep
cluster-locations.json (location values and labels per cluster) in step.

Usage (from this directory; openpyxl is a backend dependency):

    uv run --project ../../backend python layout_to_json.py Layout.xlsx warehouse-layout.json \
        --clusters cluster-locations.json [--plot plots/]

Schema and rules: backend/src/domain/layout_data.py (IMPLEMENTATION_PLAN T13.5, P-85, P-86;
FINDER_MAP_SPEC §3). The bounded regions are clusters (racks and shelves); there are no rooms
or walls. On each floor the largest unnamed region is the walkable floor.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from collections import deque
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "src" / "domain"))
import layout_data  # noqa: E402

EMU = 9525
CW = 183173 / EMU
RH = 20.0
QUIET = False


def log(*args):
    if not QUIET:
        print(*args, file=sys.stderr)


def read_floors(src: str) -> list[dict]:
    """The geometry of every sheet: grid, edges, labelled regions and unlabelled areas."""
    wb = openpyxl.load_workbook(src)
    z = zipfile.ZipFile(src)
    floors = []
    for idx, ws in enumerate(wb.worksheets, 1):
        # bounds from borders
        R = C = 0
        cells = {}
        for row in ws.iter_rows():
            for c in row:
                b = c.border
                if (
                    any(s and s.style for s in (b.top, b.bottom, b.left, b.right))
                    or c.value is not None
                ):
                    R = max(R, c.row)
                    C = max(C, c.column)
        R += 2
        C += 2
        xs = [0]
        ys = [0]
        for c in range(1, C + 1):
            d = ws.column_dimensions.get(openpyxl.utils.get_column_letter(c))
            xs.append(
                xs[-1] + (d.width / 2.82421875 * CW if d and d.customWidth and d.width else CW)
            )
        for r in range(1, R + 1):
            d = ws.row_dimensions.get(r)
            ys.append(ys[-1] + ((d.height * 4 / 3) if d and d.height else RH))
        mid = {}
        for m in ws.merged_cells.ranges:
            for r in range(m.min_row, m.max_row + 1):
                for c in range(m.min_col, m.max_col + 1):
                    mid[(r, c)] = str(m)
        same = lambda a, b: a in mid and mid.get(a) == mid.get(b)
        H = set()
        V = set()  # H:(r,c) wall below cell r col c ; V:(c,r) wall right of col c at row r
        for row in ws.iter_rows(min_row=1, max_row=R, max_col=C):
            for c in row:
                b = c.border
                r, k = c.row, c.column
                if b.top and b.top.style and not same((r, k), (r - 1, k)):
                    H.add((r - 1, k))
                if b.bottom and b.bottom.style and not same((r, k), (r + 1, k)):
                    H.add((r, k))
                if b.left and b.left.style and not same((r, k), (r, k - 1)):
                    V.add((k - 1, r))
                if b.right and b.right.style and not same((r, k), (r, k + 1)):
                    V.add((k, r))
        # labels
        labels = []
        merged = {(m.min_row, m.min_col): m for m in ws.merged_cells.ranges}

        def cellAt(px, py):
            c = next(i for i in range(1, C + 1) if xs[i] > px)
            r = next(i for i in range(1, R + 1) if ys[i] > py)
            return r, c

        for row in ws.iter_rows():
            for c in row:
                if c.value is None or str(c.value).strip().upper() == "X":
                    continue
                m = merged.get((c.row, c.column))
                r0, c0, r1, c1 = (
                    (m.min_row, m.min_col, m.max_row, m.max_col)
                    if m
                    else (c.row, c.column, c.row, c.column)
                )
                labels.append(
                    (
                        str(c.value).strip(),
                        (xs[c0 - 1] + xs[c1]) / 2,
                        (ys[r0 - 1] + ys[r1]) / 2,
                        (r0, c0, r1, c1) if m else None,
                    )
                )
        pin = None
        rels = z.read(f"xl/worksheets/_rels/sheet{idx}.xml.rels").decode()
        dm = re.search(r"drawings/(drawing\d+\.xml)", rels)
        if dm:
            s = z.read("xl/drawings/" + dm.group(1)).decode()
            for a in re.findall(r"<xdr:twoCellAnchor.*?</xdr:twoCellAnchor>", s, re.S):

                def pos(t):
                    g = re.search(
                        rf"<xdr:{t}><xdr:col>(\d+)</xdr:col><xdr:colOff>(-?\d+)</xdr:colOff><xdr:row>(\d+)</xdr:row><xdr:rowOff>(-?\d+)</xdr:rowOff>",
                        a,
                    )
                    c, co, r, ro = map(int, g.groups())
                    return xs[c] + co / EMU, ys[r] + ro / EMU

                (x0, y0), (x1, y1) = pos("from"), pos("to")
                if "<xdr:pic" in a:
                    pin = ((x0 + x1) / 2, (y0 + y1) / 2)
                    continue
                t = " ".join(x.strip() for x in re.findall(r"<a:t>(.*?)</a:t>", a)).strip()
                if t:
                    labels.append((t, (x0 + x1) / 2, (y0 + y1) / 2, None))
        # rooms by ray cast
        rooms = []
        for t, cx, cy, mr in labels:
            rc, cc = cellAt(cx, cy)
            l = cc
            while l > 1 and (l - 1, rc) not in V:
                l -= 1
            rt = cc
            while rt < C and (rt, rc) not in V:
                rt += 1
            tp = rc
            while tp > 1 and (tp - 1, cc) not in H:
                tp -= 1
            bt = rc
            while bt < R and (bt, cc) not in H:
                bt += 1
            if mr:
                tp, l, bt, rt = mr
            low = t.lower()
            kind = (
                "lift"
                if low == "lift"
                else "stairs"
                if low.startswith("tangga")
                else "wc"
                if "mandi" in low
                else "rack"
                if low.startswith("rak")
                else "room"
            )
            rooms.append(
                dict(
                    name=t,
                    kind=kind,
                    r0=tp,
                    c0=l,
                    r1=bt,
                    c1=rt,
                    lx=round(cx, 1),
                    ly=round(cy, 1),
                    rc=rc,
                    cc=cc,
                )
            )
        # flood fill unlabeled regions
        seen = {}
        comps = []
        for r in range(1, R + 1):
            for c in range(1, C + 1):
                if (r, c) in seen:
                    continue
                q = deque([(r, c)])
                seen[(r, c)] = len(comps)
                cs = []
                while q:
                    a, b = q.popleft()
                    cs.append((a, b))
                    for na, nb, blk in (
                        (a, b + 1, (b, a) in V),
                        (a, b - 1, (b - 1, a) in V),
                        (a + 1, b, (a, b) in H),
                        (a - 1, b, (a - 1, b) in H),
                    ):
                        if 1 <= na <= R and 1 <= nb <= C and not blk and (na, nb) not in seen:
                            seen[(na, nb)] = len(comps)
                            q.append((na, nb))
                comps.append(cs)
        centers = {(rm["rc"], rm["cc"]) for rm in rooms}
        for rm in rooms:
            cs = comps[seen[(rm["rc"], rm["cc"])]]
            rect = (rm["r1"] - rm["r0"] + 1) * (rm["c1"] - rm["c0"] + 1)
            closed = not any(a in (1, R) or b in (1, C) for a, b in cs)
            others = sum(1 for x in centers if x in set(cs))
            if closed and others == 1 and len(cs) <= rect * 2.5:
                rm["cells"] = sorted(cs)
            else:
                rm["cells"] = [
                    (r, c)
                    for r in range(rm["r0"], rm["r1"] + 1)
                    for c in range(rm["c0"], rm["c1"] + 1)
                ]
        covered = set()
        for rm in rooms:
            covered.update(rm["cells"])
        areas = []
        for cs in comps:
            if any(a in (1, R) or b in (1, C) for a, b in cs):
                continue  # outside
            n = len(cs)
            cov = sum(1 for x in cs if x in covered)
            if cov > n * 0.3:
                continue
            if n < 3:
                continue
            areas.append(cs)
        log(
            ws.title,
            "rooms:",
            [(x["name"], len(x["cells"])) for x in rooms],
            "R",
            R,
            "C",
            C,
            "areas",
            sorted(len(a) for a in areas),
            "pin",
            pin,
        )

        def rle(cs):
            out = []
            for r, c in sorted(cs):
                if out and out[-1][0] == r and out[-1][2] == c - 1:
                    out[-1][2] = c
                else:
                    out.append([r, c, c])
            return out

        for rm in rooms:
            rm["cells"] = rle(rm["cells"])
            for k in ("r0", "c0", "r1", "c1", "rc", "cc"):
                rm.pop(k)
        floors.append(
            dict(
                name=ws.title,
                R=R,
                C=C,
                xs=[round(v, 2) for v in xs],
                ys=[round(v, 2) for v in ys],
                H=[list(x) for x in sorted(H)],
                V=[list(x) for x in sorted(V)],
                rooms=rooms,
                areas=[rle(a) for a in areas],
                pin=[round(pin[0], 1), round(pin[1], 1)] if pin else None,
            )
        )
    return json.loads(json.dumps(floors))  # tuples -> lists


UP = {1: "Tangga", 2: "Tangga ke lt 3", 3: "Tangga ke lt 4"}
DOWN = {2: "Tangga dari Lt 1", 3: "Tangga dari Lt 2", 4: "Tangga"}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def to_layout(geo: list[dict], rule: str = "exact") -> dict:
    """Schema v2: regions of kind cluster / stairs / lift / wc / floor; outlines, not walls."""
    out = {
        "version": layout_data.LAYOUT_VERSION,
        "source": "Layout.xlsx",
        "units": "px at 100% zoom (1 column ~ 19.2, 1 row = 20)",
        "locationRule": rule,
        "floors": [],
        "connectors": {"stairs": [], "lift": []},
    }
    ids = {}
    for i, g in enumerate(geo, 1):
        regions = []
        for r in g["rooms"]:
            rid = f"L{i}-{slug(r['name'])}"
            ids[(i, r["name"])] = rid
            kind = r["kind"] if r["kind"] in ("stairs", "lift", "wc") else "cluster"
            regions.append(
                {
                    "id": rid,
                    "kind": kind,
                    "name": r["name"],
                    "labelAt": [r["lx"], r["ly"]],
                    "cells": r["cells"],
                }
            )
        # The largest unnamed region is the walkable floor (MQ3); the others are clusters
        # without a name yet (MQ4), drawn but holding no stock.
        areas = sorted(g["areas"], key=lambda a: -sum(c1 - c0 + 1 for _, c0, c1 in a))
        for j, a in enumerate(areas):
            floor = j == 0
            regions.append(
                {
                    "id": f"L{i}-floor" if floor else f"L{i}-cluster-{j}",
                    "kind": "floor" if floor else "cluster",
                    "name": None,
                    "labelAt": None,
                    "cells": a,
                }
            )
        out["floors"].append(
            {
                "index": i,
                "name": g["name"],
                "grid": {"colX": g["xs"], "rowY": g["ys"]},
                "outlines": {"below": g["H"], "right": g["V"]},
                "regions": regions,
            }
        )
    for f, n in UP.items():
        out["connectors"]["stairs"].append(
            {"lower": ids[(f, n)], "upper": ids[(f + 1, DOWN[f + 1])]}
        )
    out["connectors"]["lift"] = [ids[(i, n)] for (i, n) in ids if n.lower() == "lift"]
    return out


def _top_left(region: dict) -> tuple[int, int]:
    return min((r, c0) for r, c0, _ in region["cells"])


def update_clusters(layout: dict, existing: dict | None) -> tuple[dict, list[str]]:
    """Adds an entry for each named cluster without one (P-85): its name as the location
    (S3, the exact rule) and the label ``L{floor} Cluster {n}``, numbered in reading order after
    the floor's existing entries. Written entries are never changed. Returns the file and the
    ids added."""
    data = existing or {"version": layout_data.CLUSTERS_VERSION, "clusters": {}}
    entries = data.setdefault("clusters", {})
    used = {layout_data.norm(e.get("label", "")) for e in entries.values()}
    added = []
    for floor in layout["floors"]:
        named = [r for r in floor["regions"] if r["kind"] == "cluster" and r["name"]]
        n = sum(1 for r in named if r["id"] in entries)
        for region in sorted((r for r in named if r["id"] not in entries), key=_top_left):
            n += 1
            label = f"L{floor['index']} Cluster {n}"
            while layout_data.norm(label) in used:
                n += 1
                label = f"L{floor['index']} Cluster {n}"
            used.add(layout_data.norm(label))
            entries[region["id"]] = {"locations": [region["name"]], "label": label}
            added.append(region["id"])
    data["clusters"] = dict(sorted(entries.items()))
    return data, added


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
    merged = layout_data.merge(layout, clusters)
    written = []
    for floor in merged["floors"]:
        xs, ys = floor["grid"]["colX"], floor["grid"]["rowY"]
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {xs[-1]:.0f} {ys[-1]:.0f}" font-family="sans-serif" font-size="9">'
        ]
        for region in floor["regions"]:
            fill = (
                KIND_FILL[region["kind"]]
                if region.get("name") or region["kind"] == "floor"
                else "#f4f4f4"
            )
            for r, c0, c1 in region["cells"]:
                parts.append(
                    f'<rect x="{xs[c0 - 1]:.1f}" y="{ys[r - 1]:.1f}" width="{xs[c1] - xs[c0 - 1]:.1f}" height="{ys[r] - ys[r - 1]:.1f}" fill="{fill}"/>'
                )
        for r, c in floor["outlines"]["below"]:
            if 0 < c < len(xs):
                parts.append(
                    f'<line x1="{xs[c - 1]:.1f}" y1="{ys[r]:.1f}" x2="{xs[c]:.1f}" y2="{ys[r]:.1f}" stroke="#333"/>'
                )
        for c, r in floor["outlines"]["right"]:
            if 0 < r < len(ys):
                parts.append(
                    f'<line x1="{xs[c]:.1f}" y1="{ys[r - 1]:.1f}" x2="{xs[c]:.1f}" y2="{ys[r]:.1f}" stroke="#333"/>'
                )
        for region in floor["regions"]:
            r, c = _top_left(region)
            text = (
                region.get("label") or region.get("name") or region["kind"]
                if region["kind"] != "cluster" or region.get("name")
                else "?"
            )
            at = region.get("labelAt") or [xs[c - 1] + 3, ys[r - 1] + 10]
            parts.append(
                f'<text x="{at[0]:.1f}" y="{at[1]:.1f}" text-anchor="middle">{text}</text>'
            )
        parts.append("</svg>")
        path = out_dir / f"{slug(floor['name'])}.svg"
        path.write_text("\n".join(parts))
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    global QUIET
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("xlsx")
    p.add_argument("layout_json")
    p.add_argument("--clusters", required=True, help="cluster-locations.json (kept, extended)")
    p.add_argument("--rule", choices=layout_data.LOCATION_RULES, default="exact")
    p.add_argument("--plot", type=Path, help="write one SVG per floor into this directory")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)
    QUIET = args.quiet
    layout = to_layout(read_floors(args.xlsx), args.rule)
    path = Path(args.clusters)
    existing = json.loads(path.read_text()) if path.exists() else None
    clusters, added = update_clusters(layout, existing)
    try:
        layout_data.validate(layout, clusters)
    except layout_data.LayoutError as e:
        for problem in e.problems:
            print("invalid:", problem, file=sys.stderr)
        return 1
    Path(args.layout_json).write_text(json.dumps(layout, separators=(",", ":")))
    path.write_text(json.dumps(clusters, indent=2, ensure_ascii=False) + "\n")
    if added:
        log("new clusters (check their labels):", ", ".join(added))
    if args.plot:
        log("plots:", ", ".join(str(x) for x in plot(layout, clusters, args.plot)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
