# v2 Stockkeeping, Stock & finder and the map: decisions

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Decision delta for [V2_STOCK_SPEC.md](V2_STOCK_SPEC.md) (SPEC below). Where they disagree, this
file wins, and later rounds win over earlier ones. Code checked at `78b4c3a`.

Status key: ✅ decided · ⚠️ revisit · ❓ open (working default stated) · 📌 kept for later.

## Round 1 (2026-11-27)

### R1.1 Decisions

| Ref | Decision | Status |
|---|---|---|
| S1 | **B: guided actions**, a newly designed Stockkeeping, not the v1 form. **Finding from operations:** Stockkeeping is almost never used, partly because nothing enforces it and partly because the v1 model is unintuitive. | ✅ |
| S2 | Stockkeeping shows the current quantity; count **tasks** stay blind (T6). | ✅ |
| S3 | Locations today are **rooms**: floor digit + 2-digit sequence (`201`, `203`). The format will change, so location handling must be **modular** (R1.3). | ✅ |
| S4 | Sources in `tools/warehouse-layout/` (with a README), the map spec as `docs/WAREHOUSE_MAP_SPEC.md`, the served files in a read-only `data/warehouse/` volume. | ✅ |
| S5 | `WAREHOUSE_MAP` in `/v2/meta` features, plus a per-device switch in the hidden settings. | ✅ |
| S6 | Trial events are structured log lines through `POST /v2/events`. No table. | ✅ |
| S7 | `openpyxl` is not a backend dependency: `uv run --with openpyxl`. | ✅ |
| S8 | The console shows each item's change history from `stocks_log` (one additive admin endpoint, paged). | ✅ |
| S9 | A map in the console: later, pinned. The maintainer is in favour of building it. | 📌 |
| S10 | The map is built after Stockkeeping, Stock & finder and Finder round 1, behind the flag. The trial comes when v2 is on the floor. | ✅ |
| S11 | No undo in Stockkeeping: the result line shows before → after, and a Set corrects a mistake. | ✅ |

### R1.2 Stockkeeping as guided actions (S1)

- **Shape:** Stockkeeping opens on three large actions, **Receive** (add), **Count** (set) and
  **Move** (transfer). Each is a fixed sequence, one step per screen: **scan location → scan item
  → quantity → confirm**. The confirm step shows the result before → after (S2, S11).
- **One screen for two uses:** the count-task screen of step 9 (T9.4) **is** the Count action,
  locked to the task's item and location, with the quantity hidden (blind, T6). Build the guided
  flow once, with a "task" mode. Whichever of T6.15e and T9.4 comes first builds it; the other
  reuses it. The step 9 session has been told.
- **In `single` mode** (production):
  - the location step for Receive and Count **confirms** the item's known location ("Scan 203 to
    confirm") instead of asking for one;
  - Move asks for the destination and moves all of it.
  - A first location for an item that has none yet is asked for as in `multi` mode.
- **Why the scan of the location stays:** it proves the worker is at the shelf. It costs one
  scan, and it is what makes a count trustworthy.
- **Usage:** a nicer screen alone won't make Stockkeeping used. The finding points at
  enforcement. What would enforce it is a later topic, pinned below: count tasks (step 9), strict
  stock (`STOCK_STRICT`, already built), and perhaps receiving as a task.

| Ref | Question | Working default | Status |
|---|---|---|---|
| S12 | What should make stock work happen (enforcement)? | Later, after step 9 is in use: count tasks first, then decide on `STOCK_STRICT` in production and receiving tasks. | 📌 |

### R1.3 Modular locations (S3)

Today a location is a **room number**, and the format will change. So nothing should hard-code
"floor digit + 2 digits".

- **One place knows the format: the layout data**, served by `/v2/layout`, not the app or the
  backend code. It carries a **location rule** that maps a location string to a room:
  - `{"match": "exact"}`: the location **is** the room's name (`203` → room `203`), today's case;
  - `{"match": "prefix"}`: the longest room prefix wins (`A-01-02` → the room holding `A-01`),
    the chat spec's case;
  - plus an explicit `room-bins.json` override list, for exceptions.

  The app implements these two matchers. A new format is a data change, or at worst a new
  matcher, never a change spread over screens.
- **Normalisation** (trim, upper-case) is part of the rule, in one function, with tests for both
  matchers.
- **Validation:** when the layout is loaded, Stockkeeping can warn about a scanned location that
  matches no room ("203A isn't on the map. Use it anyway?"), without refusing it. Without a
  layout, any location is accepted, as today.
- **Map consequence:** with `exact`, today's locations land in their rooms with no
  `room-bins.json` at all. The chat spec's sample bins (`A-01`, …) are only test fixtures.
- **Same family as "barcode rules as configuration"** (V2_ORDERS_SPEC §12, after localization):
  the location rule is one more rule that lives in data. When that milestone comes, the
  location rule moves under it.

### R1.4 Consequences

- **Plan written:** IMPLEMENTATION_PLAN "Stock and map" in step 6 (T6.15e rebuilt as guided
  actions, T6.15d Finder round 1, T6.25 map backend, T6.26 Android map) and T7.13 (console Stock
  & finder round 1).
- **Files moved:** `docs/warehouse-map-spec.md` → `docs/WAREHOUSE_MAP_SPEC.md`; `Layout.xlsx`,
  `layout_to_json.py`, `warehouse-layout.json` → `tools/warehouse-layout/`, with a README. The
  script changes of SPEC §4 (findings 9, 10) are part of T6.25.
- `WAREHOUSE_MAP_SPEC.md` keeps its text. Where this delta differs (`/v2/layout`, the volume, the
  location rule, entry points, the flag, events), this delta wins, as a banner there says.

## Round 2 (2026-11-27)

| Ref | Decision | Status |
|---|---|---|
| K1–K4 | V2_UX §2.10 (guided Stockkeeping) reviewed. Every recommendation accepted: location first in every action, next item at the same location, *Use 201* / *Move it first* in single mode, the large-change warning at 50 %. | ✅ |
| F5–F8 | V2_UX §2.11 (console Stock & finder) reviewed. Every recommendation accepted: two tabs with a shared item card, Changes defaulting to 7 days, legacy rows shown as their message, links to orders and tasks. | ✅ |
| – | Go-ahead to build T6.15e and T7.13. Coordinate the shared count screen directly with the step 9 session. | ✅ |

## Round 3 (2026-12-04): the map reworked

The maintainer corrected the map spec. [FINDER_MAP_SPEC.md](FINDER_MAP_SPEC.md) reworks
[WAREHOUSE_MAP_SPEC.md](WAREHOUSE_MAP_SPEC.md) and wins over it. The maintainer also ran the
spec's §7 checks on production.

### Decisions

| Ref | Decision | Status |
|---|---|---|
| – | **The Finder's item tray is the map's entry point**: tapping an item shows its locations with quantities and, with the map on, its cluster highlighted. Revisits S10 (map after Finder round 1): the tray *is* Finder round 1. | ✅ ⚠️ |
| – | **No rooms and no walls.** The layout's bounded regions are **clusters** (racks and shelves); its lines are their outlines. Revisits R1.3's wording ("room" → "cluster"); the location rule itself is unchanged. | ✅ ⚠️ |
| MQ6 | **The Picking route is parked**, until locations are used extensively. It was a POC idea from chat brainstorming, and operations aren't expected to use it. | 📌 |
| MQ7 | **Production runs `single`.** Operations aren't ready for a `multi` workflow. | ✅ |
| MQ8 | **Settled by MQ7:** in `single`, a Count at a cluster moves the item's stock there and sets it, so placing and counting is already one step. The tray's *Catat lokasi* opens Count prefilled for the item. No server change. | ✅ |
| MQ11 | **Location ids stay** (`201`, `203`: stored, scanned, sent). People see a **readable label** (e.g. *L2 Cluster 3*, *L3 Rak 2*). Feasible with no v1 change and no database change; details are open (MQ11a–d below). | ✅ (details ❓) |

### Production data (2026-12-04)

- `pct_qty_located` = **100 %**: every in-stock row has a location. **No unlocated stock**, so
  the `multi` double-count risk of the spec's §6.1 doesn't arise.
- **53 SKUs** have stock.
- Locations in use (SKUs, quantity): `210` (21, 3,233,610), `209` (16, 1,634,373), `306` (1),
  `301` (10), `101` (1), `304` (2), `203` (1), `202` (1).
- All but `101` match a cluster on the drawing with the `exact` rule. Lantai 1 has only *Rak*
  named (MQ12).

### Consequences

- **"Low location usage" means few items are recorded at all, not unlocated stock.** The spec's
  phases (§6) are measured by the share of catalogue items with a stock record. A query for that
  is in the spec.
- In `single` mode an item has **one** location. The tray shows one location (and one highlighted
  cluster) per item; the floor chips for several floors only matter in `multi`.
- **Plan T6.15d, T6.25 and T6.26 stay on hold** until MQ1–MQ5, MQ9 and MQ11–MQ13 are answered.
  They are then re-planned as rounds F1–F3 (spec §5).
- The tray's no-location state is in practice "this item has no stock recorded" (spec §4.3).

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| MQ1 | Tray content; *Full map* screen in F3? | Locations with quantities, the floor with the cluster highlighted; *Full map* optional | before planning F1 | ❓ |
| MQ2 | Tray for an item with no stock recorded | *Stok belum dicatat*, *Catat lokasi* (opens Count); no empty map | before planning F1 | ❓ |
| MQ3 | Is the largest unnamed region per floor the walkable floor? | Yes; the converter marks it `floor` | before F2 | ❓ |
| MQ4 | Names for the unnamed clusters | Named before the trial; outlines only until then | before the trial | ❓ |
| MQ5 | Keep "Kamu disini" and the landmarks? | Yes | before F3 | ❓ |
| MQ9 | Coverage metric and thresholds | Share of catalogue items with a stock record; < 50 %, 50–80 %, > 80 % | before the trial | ❓ |
| MQ10 | Finer positions inside a cluster | Later, through `prefix` | later | 📌 |
| MQ11a | Labels written in the data or generated from the id? | Written in the data, with the converter's generated value as default (a generated rule would hard-code today's id format) | before F2 | ❓ |
| MQ11b | Show both during the switch-over (*L2 Cluster 3 · 203*)? | Yes, until workers know the names | before F3 | ❓ |
| MQ11c | Does typing a label work as input? | Yes: the app turns a typed label into its id before sending | before F3 | ❓ |
| MQ11d | Console: open `GET /v2/layout` to admins, or an `/admin/layout` copy? | Open `/v2/layout` to admins (one route, already planned "operator and admin") | before F2 | ❓ |
| MQ12 | Location `101` isn't on the drawing: is it Lantai 1's *Rak*? | Yes: the *Rak* cluster gets id `101` | before F2 | ❓ |
| MQ13 | Finder extras from V2_UX §3.1 (F1–F4) in this round? | Only F2 (the cluster sheet, already §4.4); F3 and recent searches later; F4 no | before planning F1 | ❓ |
| – | The Picking route | Parked (MQ6) | after extensive location use | 📌 |

## Round 4 (2026-12-04): coverage corrected

The maintainer: **don't trust the 100 %.** Operations see many SKUs still without a location.
`warehouse.items` has **1,319 rows**, including non-stock and discontinued items. The items
actually worked with are assumed to be **about 200 at most** (likely fewer).

### Decisions

| Ref | Decision | Status |
|---|---|---|
| – | **Round 3's "100 % located" only measured stock that is recorded.** It says nothing about items never recorded. Coverage is **53 of ~200 working items, about 25 % at best** (higher if the working set is smaller): the **Recording** phase (< 50 %), as the maintainer first said. Revisits round 3's production-data reading. | ✅ ⚠️ |
| MQ9 | **The metric counts working items, not the catalogue:** 1,319 catalogue rows would understate coverage, and the non-stock and discontinued items can never be located. Working default for "working item": touched in the last 90 days (a stock change or a pick). | ⚠️ (definition ❓) |

### Consequences

- The spec's §6.2 phases stand, measured against working items. Today's phase is **Recording**.
- Two things to check, because operations see SKUs "missing a location" that the in-stock query
  didn't show. They may be stock rows at 0 (with or without a location; the in-stock query left
  them out), or items with no row at all. The spec's §7 has the queries.
- No change to the `single`-mode flows: Count records location and quantity in one step.

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| MQ9 | What counts as a working item, and the thresholds | Touched in the last 90 days (stock change or pick); < 50 %, 50–80 %, > 80 % of those | before the trial | ❓ |
| MQ14 | Should the console list the working items with no stock recorded (a to-do for recording rounds)? | Yes, in Stock & finder, from the same query; small and additive | before planning F1 | ❓ |

## Round 5 (2026-12-04): working items, and BOM headers in the item list

The maintainer corrected round 4: **about 200 of the 1,319 items are unused**, not 200 used.
Production also has a quirk: the item list holds **both assembled items and their parts**. Item
A has a BOM of X and Y, and A, X and Y are all rows.

### Decisions

| Ref | Decision | Status |
|---|---|---|
| – | **About 1,100 working items; 53 recorded; coverage about 5 %.** Still the Recording phase. Revisits round 4's "about 25 %". | ✅ ⚠️ |
| MQ9 | **Coverage counts physical items only**, and leaves out the unused ones. An assembled item (a standard BOM header) is put together at pick time: picks expand through the BOM and take stock from the parts (`order_payload.expand_lines`, T6.17). It is never located itself. | ✅ (MQ15 open) |

### Consequences

- The denominator is **items without a standard BOM, minus the unused ones**. How many of the
  1,319 are BOM headers is the next number to fetch: the spec's §7 query, updated.
- The console list of unrecorded items (MQ14) lists **parts and plain items only**, so a
  recording round never asks anyone to count a bundle.
- The Finder tray for an assembled item shows its parts and their locations, not "no stock
  recorded": picking A means finding X and Y (spec §4.3).

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| MQ15 | Is an assembled item (a BOM header) ever stocked as a finished, pre-packed item? | No: it's assembled at pick time and never located | before planning F1 | ❓ |
| MQ16 | How are the ~200 unused items told apart: a flag, a naming rule, or nothing yet? | Nothing yet: estimate for now; a later "inactive" flag would be additive (like Q43's disable) | before the trial | ❓ |

## Round 6 (2026-12-04): what "missing a location" is, and the marketplace BOM

The maintainer ran the spec's stock-row query:

| has_location | in_stock | rows | SKUs |
|---|---|---|---|
| no | no | 931 | 931 |
| yes | yes | 53 | 53 |

And the catalogue split by the standard BOM: **1,319 items, 97 assembled, 1,222 physical, 53 of
them located** (4.3 % of physical items, the unused ones included).

The standard BOM isn't used much. **The marketplace BOM** (Shopee listing → internal SKUs) is the
better way to find the items that matter.

### Decisions

| Ref | Decision | Status |
|---|---|---|
| – | **The SKUs operations see "missing a location" are 931 stock rows with no location and no stock** (0, or not positive). Together with the 53 located rows that's 984 SKUs with a row; the other ~335 items have no row at all. Since T4.3 a bin at 0 isn't supposed to exist (T11.6 stopped creating them), so these rows are probably left from the old imports. | ✅ |
| MQ9 | **The working set is the marketplace BOM's physical parts:** every `component_sku` of `bom_details_marketplace`, expanded through the standard BOM when a component is itself assembled, keeping only items without a standard BOM. Coverage = those with located stock. Replaces round 5's "catalogue minus unused". | ✅ (thresholds ❓) |

### Consequences

- The ~200 unused items (MQ16) drop out without a flag: an item no listing sells isn't in the
  working set. MQ16 can wait.
- MQ15 (is an assembled item ever stocked?) matters less, since the standard BOM is little used.
  The recursive expansion handles it either way.
- The 931 empty rows are what the Finder and the old screens show as "no location". They hold no
  stock and no location, so they carry no information. In `single` mode a Count with a location
  takes the row over, so they cause no wrong numbers, only noise (MQ17).

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| MQ9 | Thresholds over the marketplace working set | < 50 %, 50–80 %, > 80 % | before the trial | ❓ |
| MQ17 | Remove the 931 empty stock rows (no location, no stock)? | Yes, with a maintenance script: a dry run that counts, then `--confirm`, never touching a row with stock or a location, and logged. The Finder then shows "no stock recorded" for them, which is the truth | before planning F1 | ❓ |
| MQ16 | How are the unused items told apart? | Not needed now: the marketplace working set leaves them out | later | 📌 |

## Round 7 (2026-12-04): the marketplace BOM alone is too narrow

The maintainer ran round 6's query: **119 parts** in the marketplace BOM (none assembled), **3 of
them located** (2.5 %).

### Decisions

| Ref | Decision | Status |
|---|---|---|
| MQ9 | **The working set is the parts of what sells, the way orders resolve them** (`order_payload._components`). Each order line goes through the marketplace BOM of its listing when there is one; otherwise it goes through **the listing's own SKU**, expanded through the standard BOM. Taken over the orders of the last 90 days. Revisits round 6, which only took the marketplace BOM. 50 of the 53 located items aren't in it, so lines sold by their own SKU are left out. | ⚠️ (query to run) |

### Consequences

- Coverage stays very low by any measure: 4.3 % of physical items, 2.5 % of the marketplace
  parts. The phase is **Recording** whatever the exact number.
- The 50 located items outside the marketplace BOM are either sold by their own SKU (the
  order-based query counts them) or not sold through Shopee at all (supplies, packaging). The
  query separates the two.
- The spec's §7 has the query, tested on a scratch schema: a marketplace listing with a plain
  and an assembled part, a listing sold by its own SKU, and a SKU not in the catalogue.

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| MQ9 | The working-set query's result, and the thresholds | < 50 %, 50–80 %, > 80 % of the parts sold in 90 days | before the trial | ❓ |
| MQ18 | Should listings sold without a marketplace BOM get one? | Not part of this work. Worth a look when the query shows many lines resolved by SKU alone | later | 📌 |

## Round 8 (2026-12-04): the working set measured

The maintainer ran round 7's query: **355 parts sold in the last 90 days, all in the catalogue,
30 of them located: 8.5 %.** The maintainer considers this the realistic number. The rest of the
item data carries a lot of noise: it was copied raw from an Access database (`accdb`). That
database isn't an order checker, so it's out of scope here. Porting its functions is a very
distant goal, which is why its tables were copied as they are.

### Decisions

| Ref | Decision | Status |
|---|---|---|
| MQ9 | **The metric is round 7's: located parts of what sold in the last 90 days. Today 30 / 355 = 8.5 %**, the Recording phase. Catalogue-wide numbers (1,319 items, the 931 empty rows) are noise from the import and aren't used to measure progress. | ✅ (thresholds ❓) |

### Consequences

- **The recording to-do is 325 parts**, not ~1,200: the parts that sell and have no location.
  That's the list the console should show (MQ14) and that count tasks should draw from.
- 23 of the 53 located items haven't sold in 90 days: slow movers, supplies, or import noise.
  They stay on the map (they're located), but they don't count towards coverage.
- `not_in_catalogue` = 0: every listing's SKU or marketplace BOM resolves to known items.
- The accdb origin explains the 931 empty rows (MQ17) and the unused items (MQ16). Cleaning that
  data in general is out of scope; MQ17 only removes what is provably empty.

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| MQ9 | Thresholds | < 50 %, 50–80 %, > 80 % of the parts sold in 90 days | before the trial | ❓ |

## Round 9 (2026-12-04): FINDER_MAP_SPEC answered

### Decisions

| Ref | Decision | Status |
|---|---|---|
| MQ1, MQ2 | Tray as in spec §4.1–§4.3; no empty map; *Stok belum dicatat* + *Catat lokasi* (opens Count). | ✅ |
| MQ3 | The largest unnamed region per floor is the **walkable floor**; the converter marks it `floor`. | ✅ |
| MQ4 | Names for unnamed clusters: **pinned**. Asked: can admins rename labels in the console? See consequences. | 📌 |
| MQ5 | **No "Kamu disini" pin.** It existed because the map was printed and stuck on a wall; a handheld can't place itself on a floor. Per-floor positioning (e.g. through the TP-Link Deco Wi-Fi API) is backlog: it wouldn't give a position within a floor anyway. Landmarks (stairs, lift, toilet) stay as orientation (working default; the answer named the pin). | ✅ |
| MQ9 | Thresholds < 50 %, 50–80 %, > 80 % of the parts sold in 90 days. | ✅ |
| MQ10 | Finer positions: backlog, only once operators are used to locations. | 📌 |
| MQ11a–d | Written labels (generated default), shown with the id while people learn them, typed labels accepted (rules below), the console reads `GET /v2/layout`. | ✅ |
| MQ12 | `101` is Lantai 1's *Rak*. | ✅ |
| MQ13 | Only F2 (bin lookup through the cluster sheet) in this round. | ✅ |
| MQ14 | Console list of the parts that sell with no location. | ✅ |
| MQ15 | Assembled items are never stocked whole; their tray shows their parts. | ✅ |
| MQ17 | Remove the provably empty stock rows with a script (dry run, `--confirm`, logged). | ✅ |

### MQ11c: typed labels as input

One function per client, `locationFromInput(text)`, before anything is sent:

1. Trim, then compare case-insensitively with runs of spaces collapsed.
2. Equal to a cluster **id** → that id (today's scans keep working).
3. Else equal to a cluster **label** → that cluster's id.
4. Else the text as typed: an unknown location, as today, with the "not on the map" warning
   (R1.3).

An id wins over a label, so `203` always means cluster `203`. The layout validator refuses a
label that equals another cluster's id, or two clusters with the same label. With no cached
layout, input passes through unchanged. Used by Stockkeeping's location step, count tasks and
the console's search.

### Consequences

- **Label renaming in the console (MQ4 follow-up):** feasible, but not with labels kept only in
  the layout file, which is a read-only volume (S4). It needs a small additive table (location id
  → label) that overrides the layout's label, an admin edit page, and the audit log. Pinned with
  MQ4. Until then labels change by editing the data and redeploying.
- Plan rounds F1–F3 can now be written (spec §5), with F1 adding the 325-part to-do list (MQ14)
  and the empty-row script (MQ17).
