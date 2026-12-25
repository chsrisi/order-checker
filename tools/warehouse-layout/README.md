# Warehouse floor layout

Sources for the warehouse map: the Finder tray and the cluster map in the app and the console, and
the printed A4 map (`docs/LABEL_PRINTING_DELTA.md` round 10; earlier decisions in
`docs/archive/FINDER_MAP_SPEC.md` and `docs/archive/V2_STOCK_DELTA.md` rounds 3–9).

| File | What it is | Edited by |
|---|---|---|
| `Layout.xlsx` | The owner's floor plan, one sheet: the terrace, then floors 1–4. Lines are cell borders. The source of truth for shapes; its texts are notes. | hand (Excel) |
| `layout_source.py` | `AREAS`: for each region a cell inside it, its kind, code and name. The source of truth for codes and names. | hand |
| `layout_to_json.py` | Makes the two JSON files. | – |
| `denah_cetak.py` | Makes the printed map (needs LibreOffice). | – |
| `warehouse-layout.json` | The app's layout, schema v2. | generated |
| `cluster-locations.json` | The code and the readable name of each cluster. | generated |
| `denah-gudang-a4.pdf` | The map to print: page 1 for the left wall (as drawn), page 2 for the right wall (each floor turned 180°, text upright). | generated |
| `denah-gudang.xlsx` | The same two pages as a workbook, with the list of codes. | generated |

The left side of the plan is the front of the building. The terrace is drawn above floor 1; in the
app it stands in front of it.

## Codes and names

- A **code** (`2G`) is what is stored, scanned and sent (`warehouse.stocks.location`): the floor
  digit and a letter, from the front to the back along the left wall, the middle, then the right wall.
  Never E, I, L or O (`3E01` becomes a number in Excel; I and O read as 1 and 0; `3L` as "L3").
- A **name** is what people read (*Area Lift Lt. 2 · 2G*). Names must be unique too, because a
  typed name stands for its code (MQ11c, D37). A name used on several floors gets `Lt. N`
  added in the app; the printed map shows it without.

## The model (schema v2)

There are no rooms and no walls. Every bounded region is one of:

- **cluster**: an area or a rack; it holds stock when it has a code. The office, the pantry, the
  balcony and the walls are clusters without a name: drawn pale, holding nothing.
- **stairs**, **lift**, **wc**: landmarks for finding the way.
- **floor**: the walkable space, one per floor: the largest region left.

The rules and the validation are in `backend/src/domain/layout_data.py`, which the server uses too.

## Update

Edit `Layout.xlsx` and/or `AREAS`, then from this directory:

```bash
uv run --project ../../backend python layout_to_json.py --plot /tmp/layout-plots
uv run --project ../../backend python denah_cetak.py
```

The first refuses to write anything when a rule is broken and prints each problem; `--plot` writes one
SVG per floor to check by eye. Look at both PDF pages too: a long name can be cut off in a small
box. `backend/tests/test_layout_data.py` checks that the committed JSON files match the plan.
Commit everything, then copy the files to the server (`docs/OPERATIONS.md` "Warehouse layout").
