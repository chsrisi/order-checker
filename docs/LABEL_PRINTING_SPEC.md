# Item, carton and location labels: review and spec

> **Status: review, step 1 of the planning flow (no code changes).** Checked against `dev` @
> `42b9b6f` (2026-12-13); the console parts re-checked against `dev` @ `9a59472` (console-compact
> merged, PR #83). Starts from the maintainer's starter spec
> [label-printing/item-labels-spec.md](label-printing/item-labels-spec.md) (2026-12-13) and the
> proof-of-concept label server in [label-printing/label-server/](label-printing/label-server/).
> Every claim about current behaviour in §2 was checked in the code; where the starter spec and
> the code disagree, the code is quoted and wins.
>
> **Decisions:** [LABEL_PRINTING_DELTA.md](LABEL_PRINTING_DELTA.md) (round 1, 2026-12-13) wins over
> this file.
>
> **Not in the next release.** It builds on the console-compact work (plan steps 19 and 20,
> merged to `dev` in #83, archived in `archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md`). Its step number and P-*
> defaults are the next free ones when the plan is written (step 21 / P-298 went to the v1
> clean-up, 2026-12-13). Edits are adjusted to the stable
> version when that release is out.

Related docs:

| Doc | Why it matters here |
|---|---|
| [LABEL_PRINTING_FINDINGS.md](LABEL_PRINTING_FINDINGS.md) | Headless printing proof of concept (CUPS on Fedora, Zebra ZD230 + Epson L120). LP1–LP10 apply. Its topic (marketplace **shipping** labels) stays separate and parked. |
| [SYSTEM_REFERENCE.md](SYSTEM_REFERENCE.md) §2 (`warehouse.items`, `warehouse.stocks`), §7.4 (barcode resolution), "Warehouse layout" (`GET /v2/layout`) | The item data, the SKU pattern and the location data the labels are built from. |
| [archive/FINDER_MAP_SPEC.md](archive/FINDER_MAP_SPEC.md) | The reworked map: clusters, `cluster-locations.json`. **Replaces** the `warehouse-map-spec.md` the starter spec cites. |
| [archive/MARKETPLACE_SANDBOX_SPEC.md](archive/MARKETPLACE_SANDBOX_SPEC.md) §5.4, TODO.md "Barcode rules as configuration" | Marketplace label codes. New codes here must not be mistaken for them. |
| [UX.md](UX.md) §1.3 | Every console screen needs a desktop and a phone layout. |

## 1. The request

Generate three kinds of labels from data, instead of laying them out by hand in Word or Excel,
and a page to preview and print them:

| Label | Stock | Main code | Today |
|---|---|---|---|
| Item label | 100 mm roll, 2 labels across, size to measure | QR | Hand-made (starter spec sample A) |
| Carton label (*dus*) | 100 x 150 mm, thermal transfer | QR | Hand-made (sample B) |
| Location label | To decide | Code 128 and/or QR | None |

Printing goes to the Zebra as ZPL (raw queue) or as a PDF to any CUPS queue (Zebra driver queue,
Epson A4), or a PDF download. Layouts, sizes and the open questions are in the starter spec
§3–§11; this review keeps its layout drafts and changes only what the code contradicts.

## 2. System map (what the code has today)

### 2.1 Item data: there is an item master

`warehouse.items` (`models.WarehouseItem`, `models.py:794` at `c746bc2`) is the ERP import, ~60 columns,
loaded by the admin spreadsheet import (`services/import_service.py`, `ITEM_COLUMNS`). The
fields the labels need are all there:

| Label field | Column | ERP column | Type and catch |
|---|---|---|---|
| SKU | `sku` (PK) | `IDBrng` | Text. |
| Name | `item_name` | `NmBrng` | Text, may be NULL. |
| Unit | `uom` | `UoM` / `Satuan` | Text. |
| Qty per carton | `qty_per_box` | `QtyPerDus` | **Text, not a number**: may hold values that aren't a plain count (to check on real data, §5 Q9). |
| Qty per pack | `qty_per_pack` | `QtyPerPack` | Float: print `50`, not `50.0`. |
| Whole unit, denominator | `whole_uom`, `whole_deno` | `WholeUoM`, `WholeDeno` | Possibly the "pack" unit; to check. |
| Note | `note` | `Note` | A general ERP field whose content hasn't been checked (the BOM headers endpoint reads it, SYSTEM_REFERENCE §2); **not** the label's note. |
| Supplier barcode | `supplier_barcode` | `BarcodeSup` | Already scanned and resolved (§2.3). |

So the starter spec's §9 question "is there an item master?" is answered: yes, read-only,
refreshed by the import. Labels read it; this feature edits nothing in it (starter Q7 default
holds). A carton *catatan* has no column: it is typed on the page per print job.

### 2.2 Locations: room numbers, not bin codes (starter spec outdated here)

The starter spec's location context comes from the original map proof of concept, reworked on
2026-12-04. Today:

| Starter spec says | Code today |
|---|---|
| Bin codes like `A-01-02`, ranges `A-01-01`…`A-01-12` | `warehouse.stocks.location` is **free text**, nullable. In practice a room number such as `203` (`tools/warehouse-layout/warehouse-layout.json`: `"locationRule": "exact"`). The app assumes **no format** (`ops/StockFlow.kt`: "today a location is a room number such as `203`, and that will change"). |
| `room-bins.json`, bin prefix → room, longest match | `tools/warehouse-layout/cluster-locations.json`: per cluster id the location values that map to it and a label, e.g. `"L2-203": {"locations": ["203"], "label": "L2 Cluster 1"}`. Rule `exact` (a `prefix` rule exists in `layout_data.LOCATION_RULES`, unused). |
| Room name and floor ("201 · Lantai 2") | The cluster label ("L2 Cluster 8") and the floor index from the layout. Served by `GET /v2/layout` (any login), merged and validated by `services/layout_service.py`; missing or invalid files answer 503. |
| A location belongs to an item ("home bin") | An item has **zero or more** locations: `WarehouseItem.location` is a property joining its distinct stock locations with `", "`. There is no "home" location. |

Consequences: a location label prints the location value **as stored** (trimmed, same case as
the record, because the server compares trimmed and upper-cased and the app trimmed and
case-insensitively), with the cluster label as a caption when the layout maps it. "Print a range"
becomes "print a list": the distinct values of `warehouse.stocks.location`, optionally the
locations of one cluster from `cluster-locations.json`. When locations get a real format later,
the label follows the data, not a pattern.

### 2.3 Scanning: how a printed code would be read

- **SKU pattern** (`queries/warehouse.resolve_barcode_to_item`, SYSTEM_REFERENCE §7.4): the first
  token of the scan, the part **before the first `*`**, matched against `[a-zA-Z]\d{2}_\d{3}`
  (`A01_009`, `G07_023`, matching the samples), then the supplier barcode, then an exact SKU.
  A QR holding just the SKU already resolves everywhere the app or console takes an item scan
  (pick, count, stock update, Finder). The `*` rule suggests older codes carried something after
  the SKU (`A01_009*25`?): worth knowing for starter Q2.
- **The app doesn't classify scans by pattern.** Input is a keyboard wedge (`scan/ScanInput.kt`,
  `WEDGE` only; the camera comes later), and each screen asks for one thing at a time: the stock
  flow goes location → item → quantity → destination (`ops/StockFlow.kt`), a count task checks
  the scanned location against the task's. So a plain location code (`203`) and a plain SKU
  never compete; starter D4 (plain codes, no prefix) holds.
- **Marketplace codes** are told apart by shape on the server (P-281; "Barcode rules as
  configuration" is in the TODO backlog). Order scans go to order screens only. A 3-digit room
  number or an `A01_009` SKU doesn't look like a Shopee SN (14 characters) or a tracking number.
- **Scanner capability** (starter Q5): the MT67's imager isn't recorded in the docs as reading QR.
  This decides whether the item label's only code can be a QR (§4 R4).

### 2.4 Console, auth and printing path

- **Console:** Vue (`frontend/admin-web`), with admin and `dev` permissions (`require(Perm…)` in
  the routers). It already draws QR codes in the browser with `bwip-js` (`src/lib/qr.ts`, device
  enrollment), which also does Code 128. Since console-compact (`src/nav.ts`) pages sit in groups,
  each tied to an app: the **Warehouse** group (`wms`) has Overview, Stock (`/warehouse`) and
  Import (`/warehouse/import`, behind the `warehouse.import` permission). A page can carry its own
  permission, and the WMS overview lists the group's other pages. A page with a list freezes its
  header, footer and table header (`components/FrozenPage.vue`, UX.md §1.3).
- **Backend deployment:** Docker Compose on the server (`server`, `db`, `redis`, `admin-web`;
  DEPLOY_RUNBOOK). The image has no CUPS client and nothing in the backend prints.
- **Print host:** the proof of concept ran CUPS on a headless Fedora box next to the printers
  (LABEL_PRINTING_FINDINGS §3). Whether that is the same machine as the Compose server isn't
  recorded (§5 Q10).
- **Dependencies:** the backend has no QR or PDF library (`backend/pyproject.toml`). The PoC
  wrote PDF by hand with the standard library and had Code 128 only.

## 3. Feasibility

All three labels can be built from data the server already has. Two parts need a decision
first: how the backend reaches CUPS (§5 Q10), and how the server draws a QR for the PDF and the
preview (§4 R3, a new dependency). Everything else reuses the PoC's design: one layout in
millimetres, several renderers, sanitising in one place, `lp` returning the CUPS job id, a
dry-run that writes files.

## 4. Findings and recommendations

| # | Finding | Recommendation |
|---|---|---|
| R1 | The starter spec's location model (bin codes, prefix ranges, `room-bins.json`) is out of date (§2.2). | Location labels print stored values from `warehouse.stocks.location` plus the cluster label from the layout, chosen from a list or by cluster. No format assumed. Starter §3.3 and §8 D4 are rewritten that way in the plan. |
| R2 | Printing belongs inside Order Checker (LP7, findings Q5, starter D1): auth and item data are there. | A backend module (`services/label_service.py` + `labels/` for layouts and renderers) and an admin router; the PoC server stays a test tool, kept in `docs/label-printing/label-server/` as reference. |
| R3 | The server needs a QR for SVG/PDF; ZPL has `^BQ` built in. | Add **`segno`** (pure Python, no dependencies of its own) as a runtime dependency, **needs the maintainer's yes** (CLAUDE.md). Alternative without it: preview drawn in the console with `bwip-js`, and the PDF path drops QR (Code 128 only); worse, because the PDF is the fallback print path. |
| R4 | Not every label can rely on QR until the scanners are known to read it (§2.3). | Item label: QR as in the sample; carton label: QR **and** Code 128 (starter Q5 default). Confirm on the MT67 with one test print before the layouts are fixed. |
| R5 | The preview page in the starter spec is a backend-served HTML page; the project's admin UI is the console, which needs both phone and desktop layouts. | A console page **Labels** (`/warehouse/labels`) in the Warehouse group, after Import, behind its own permission (Q12); it then shows on the WMS overview by itself. Its item and location lists use `FrozenPage`. Preview SVG comes from the **server's** renderer, so preview and print share one layout and one text-fitting step (starter §4 point 4). On a phone: the preview scales to the width, settings stack under it. |
| R6 | Text fitting must be decided once (starter §4, D2). | First build: native ZPL fonts with the fit computed from fixed metrics for font 0 and Helvetica, documented as "close, not exact" (starter D2 default). Prototype the `^GFA` raster alternative on one item label only if the difference shows in tests on real names. |
| R7 | `qty_per_box` is text and a label's note belongs to one print, while the item's `note` is a general ERP field whose content hasn't been checked (§2.1). | Carton fields: print `qty_per_box` as stored; compute packs per carton only when both values are plain numbers; the *catatan* is typed per job, not read from `note`. |
| R8 | Item names come from the ERP import and go into ZPL. | Sanitise every field in one place (strip `^` and `~`, control characters, length caps; LP6), as the PoC does. |
| R9 | Layout and stock-profile files edited from the page would be a new kind of server-side config. | First build: templates and stock profiles are versioned files in the repo (`backend/src/labels/*.json`), read-only on the server; the page edits values for the **current preview only** and offers "download as JSON" to commit. No database table, no migration. |
| R10 | Printing reaches CUPS over the network from a container; the raw queue must never be on the LAN (LP2). | See Q10. Working default: CUPS on the same host, reached on the container bridge only, `cups-client` added to the image (a system package, not a Python dependency). |
| R11 | Item, carton and location labels are a console/backend feature; the operator app only scans them. | No app change and no change to the client contract (`backend/tests/contracts/client_v2.json` since the v1 clean-up). |

## 5. Questions (with recommendations)

Starter spec questions Q1–Q8 stay open with their defaults; answers to Q1–Q3 and Q5 are needed
before the layouts are fixed, the rest before the plan. New questions:

| # | Question | Recommendation / working default | Needed |
|---|---|---|---|
| Q9 | What does `qty_per_box` hold on real items (plain counts, or text like `20 x 50`)? And on sample A, which field is "QTY: 25 Pcs": `qty_per_pack`, or `whole_deno` with `whole_uom`? | Item label: `qty_per_pack` + `uom`. Carton: `qty_per_box` as stored. Maintainer to check a few real rows on the server (counts only, no export). | Before planning |
| Q10 | Is the print host (CUPS + printers) the same machine as the Compose server? Network or USB Zebra in production (findings Q6)? | Same host → backend talks to host CUPS on the container bridge (CUPS listens there and on localhost only; raw queue stays private). Different host → a small print agent on the CUPS box with a shared token (the PoC server, cut down). | Before planning |
| Q11 | Add `segno` as a backend runtime dependency (R3)? | Yes. | Before planning |
| Q12 | Who may print: admins, or also a narrower role (e.g. a warehouse lead)? | Admins and `dev`, through a new permission (`labels.print`, like `warehouse.import`) so it can be given out later. | Before planning |
| Q13 | Is a location label wanted for every distinct location value, or only for locations that are in `cluster-locations.json`? | Any stored value; cluster label shown when mapped. | Before location labels |
| Q14 | Should printing be logged (who printed what, how many)? | Yes, as a log line with the CUPS job id, no table (LP5). | Before planning |

## 6. Proposed scope of the first build (for the plan)

1. Layout model and renderers (SVG, PDF, ZPL) for the three label types, from versioned JSON
   templates and stock profiles; text fitting in the layout step; sanitising; dry-run.
2. Admin API: preview (SVG), download (PDF, ZPL), print to a configured target, targets and
   queue status. Data from `warehouse.items`, `warehouse.stocks.location` and the layout.
3. Console page Labels (`/warehouse/labels`, §4 R5): pick type, items or locations, quantities; true-size
   preview with outlines and two-across view; output buttons; desktop and phone layouts.
4. Print path per Q10, with setup notes in OPERATIONS and the runbook.
5. Docs: SYSTEM_REFERENCE section, API.md, TESTING (dry-run), LABEL_PRINTING_FINDINGS
   cross-link.

Acceptance: the starter spec §10 list, with "location label prints for one bin and for a range"
read as "for one location and for a list or a cluster".

## 7. Files

- `docs/label-printing/item-labels-spec.md`: the maintainer's starter spec, kept as written.
- `docs/label-printing/label-server/`: the PoC label server (unpacked from `label-server.zip`),
  reference only, not run by CI or deployed. Its sample PDFs use mock orders.
