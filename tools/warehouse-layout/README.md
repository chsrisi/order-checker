# Warehouse floor layout

Sources for the warehouse map: the Finder tray and the cluster map
(`docs/archive/FINDER_MAP_SPEC.md`, decisions in `docs/archive/V2_STOCK_DELTA.md` rounds 3–9, plan step 13).

| File | What it is | Edited by |
|---|---|---|
| `Layout.xlsx` | The owner's floor plan: one sheet per floor (*Lantai 1–4*). Lines are cell borders, names are cell text or text boxes. The source of truth for shapes. | hand (Excel) |
| `layout_to_json.py` | Converts `Layout.xlsx` into `warehouse-layout.json` and keeps `cluster-locations.json` in step. | – |
| `warehouse-layout.json` | The generated layout, schema v2. Never edit it by hand. | the converter |
| `cluster-locations.json` | Per named cluster: the location values that map to it and its readable label. | hand, plus the converter for new clusters |

## The model (schema v2)

There are no rooms and no walls. Every bounded region is one of:

- **cluster**: a rack or a group of shelves; it holds stock. A cluster with a name (`203`,
  `Rak`) can have locations; an unnamed one (`name: null`, id `L4-cluster-3`) is drawn but holds
  nothing until it gets a name in `Layout.xlsx`.
- **stairs**, **lift**, **wc**: landmarks for finding the way.
- **floor**: the walkable space, one per floor: the largest unnamed region on the sheet.

Lines are cluster **outlines** (`outlines.below` / `outlines.right`), never used for routing.
The rules and the validation are in `backend/src/domain/layout_data.py`, which the server uses too.

## Locations and labels (`cluster-locations.json`)

```json
{"version": 1, "clusters": {"L2-203": {"locations": ["203"], "label": "L2 Cluster 1"}}}
```

- `locations`: what is stored, scanned and sent (`warehouse.stocks.location`). With the `exact`
  rule a stock location maps to the cluster whose list holds it (compared ignoring case and
  spaces). `Rak` on Lantai 1 is location `101`.
- `label`: what people read (*L2 Cluster 1 · 203*). Change it freely; the converter never
  rewrites a label. Rules: no two clusters share a label, and a label must not equal another
  cluster's location or id (a typed label is turned into its id).
- A newly named cluster gets an entry on the next run: its name as the location and the label
  `L{floor} Cluster {n}`, numbered in reading order (top row first, left to right) after the
  floor's existing entries. Check new labels before committing.

## Update

Edit `Layout.xlsx` and/or `cluster-locations.json`, then from this directory:

```bash
uv run --project ../../backend python layout_to_json.py Layout.xlsx warehouse-layout.json \
    --clusters cluster-locations.json --plot /tmp/layout-plots
```

It refuses to write anything when a rule is broken and prints each problem. `--plot` writes one
SVG per floor (clusters grey with their labels, unnamed clusters pale with `?`, landmarks
coloured, the floor white) to check by eye. `backend/tests/test_layout_data.py` checks that the
committed files match `Layout.xlsx` and are valid. Commit all three files.

**Serving:** the server reads both JSON files from the read-only `data/warehouse/` volume
(`docs/OPERATIONS.md`), so copy them there when they change.
