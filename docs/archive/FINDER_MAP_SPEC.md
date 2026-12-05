# Finder tray and cluster map: reworked map spec

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

> **Status: spec, planned as IMPLEMENTATION_PLAN step 13 (T13.1–T13.8, 2026-12-04).** Checked against `dev` @ `6a21190`. Reworks
> [WAREHOUSE_MAP_SPEC.md](WAREHOUSE_MAP_SPEC.md) (the chat POC) after the maintainer's corrections
> of 2026-12-04. Decisions: [V2_STOCK_DELTA.md](V2_STOCK_DELTA.md) S3–S10, R1.3 and **round 3**
> (MQ6–MQ8 and MQ11 decided, production data), which win over this file. Plan tasks T6.15d, T6.25
> and T6.26 are on hold until the open questions in §8 are answered.

## 1. What changed

The maintainer's corrections:

1. **The entry point is the Finder.** On the Finder screen, tapping an item opens a **bottom
   tray**. The tray shows the region of the map where the item is stored, highlighted. When the
   item has no location, the tray shows something else (§4.3). Today only a few dozen items
   have stock recorded at all (§2).
2. **The layout has no rooms and no walls.** The bounded regions in `Layout.xlsx` are
   **clusters**: racks and shelves. The lines are the clusters' outlines, not walls.
3. **Related, about stock flows:** with so little location data, what should a count task (and
   Stockkeeping) do for now? Is "use Receive until location usage reaches 50–80 %" the right
   approach? See §6.

What this does to the POC:

- **Gone:**
  - Walls, the wall-crossing penalty and the "routes through a wall into a room without a door"
    rule (M7).
  - The word "room" in the data and in the app.
- **Kept:**
  - Native Compose rendering (M1).
  - The layout as data served by the backend (M2), generated offline from `Layout.xlsx` (M3).
  - The location rule `exact`/`prefix` (R1.3).
  - The flag plus the per-device switch (S5).
  - Trial events as log lines (S6).
- **Moves:** the main entry point moves from Picking to the Finder. The Picking route is
  **parked** until locations are used extensively (MQ6, decided).

## 2. What the code and data show today

**Finder (Android):**
- `ui/ops/FinderScreen.kt` is still the v1 copy (Q31): a scan field and a list of results.
- Each row shows the SKU, the name and `📍 location`. A tap does nothing.
- The data comes from `GET /v2/items/find`: an exact SKU or barcode hit, otherwise a substring
  search, at most 50 results.
- Each result has `sku`, `item_name` and `location`. `location` is the item's bins joined into
  one string, **without quantities**.
- The app already holds the stock snapshot (`repo.stocks`: one row per SKU and location, with
  quantity, live over the socket). The tray can therefore show each location's quantity
  **without a new endpoint**.
- Finder round 1 (T6.15d: item card, bin lookup) is planned but not built. The proposal in
  V2_UX §3.1 (F1–F4) is still open (Q84).

**Layout (`tools/warehouse-layout/warehouse-layout.json`, schema v1, sample bins):**

| Floor | Grid | Named regions | Landmarks | Unnamed regions (largest first, in cells) |
|---|---|---|---|---|
| Lantai 1 | 71×18 | `Rak` | Tangga, Lift, Kamar mandi | 518, 180, 170, 18, 8, 6, 4, 4 |
| Lantai 2 | 49×21 | `201` `202` `203` `204` `206` `208` `209` `210` | 2 stairs, Lift, Kamar Mandi | 190 |
| Lantai 3 | 63×22 | `301` `303` `304` `305` `306` `307` | 2 stairs, Lift, Kamar Mandi | 350, 170, 90, 28, 16 |
| Lantai 4 | 61×21 | none | Tangga, Lift | 343, 91, 68, 56, 50, 48, 40, 24, 21, 14, 8, 3 |

- **Every cell inside the building belongs to some region.** A flood fill leaves no free floor
  cell on any floor.
- The converter treats any area enclosed by lines as a region. So the **open floor between
  clusters is itself one or more "unnamed regions"**, very likely the largest one on each floor
  (518, 190, 350 and 343 cells). This needs checking against the drawing (MQ3).
- The outer border is the building's outline: cells beyond it are outside.

**Locations and stock (production, 2026-12-04):**
- **`STOCK_LOCATION_MODE=single`** (MQ7): an item has stock in at most one location.
- Every in-stock row has a location (100 % of the **recorded** quantity). This says nothing
  about items nobody has recorded: see the coverage below (V2_STOCK_DELTA round 4).
- **53 SKUs** have stock, in 8 locations:

  | Location | SKUs | Quantity |
  |---|---|---|
  | `210` | 21 | 3,233,610 |
  | `209` | 16 | 1,634,373 |
  | `301` | 10 | 26,975 |
  | `304` | 2 | 8,200 |
  | `306` | 1 | 31,900 |
  | `101` | 1 | 9,078 |
  | `203` | 1 | 2,000 |
  | `202` | 1 | 350 |

- A location is a cluster name (S3). With the `exact` rule, every location in use matches a
  cluster on the drawing **except `101`**: Lantai 1 has only *Rak* named (MQ12). The `A-01`-style
  bins of the POC are test fixtures only.
- **Coverage:** `warehouse.items` has 1,319 rows. About 200 are unused, so about 1,100 are
  working items. **53 recorded items is about 5 %.** Operations also see many SKUs without a
  location. So **"low location usage" means most working items aren't recorded at all**
  (V2_STOCK_DELTA rounds 4–5).
- **By the standard BOM** (2026-12-04): 1,319 items, 97 assembled, 1,222 physical, **53
  located (4.3 %)**. The marketplace working set (§7) gives the sharper number.
- **What "missing a location" is:** 931 stock rows with no location and no stock. With the 53
  located rows that's 984 SKUs with a row; the other ~335 items have none. A bin at 0 isn't
  supposed to exist since T4.3, so these rows are probably left from old imports (MQ17).
- **The item list mixes assembled items and their parts:** item A with a BOM of X and Y, and A,
  X and Y each have a row. A pick of A takes stock from X and Y (the BOM expansion), so **A itself
  is never located**. Coverage counts parts and plain items only (MQ9, MQ15). §7 has the
  queries.

## 3. The model: clusters, landmarks, floor

| Term | What it is | In the data |
|---|---|---|
| **Cluster** | A rack or a group of shelves that holds stock. It has a name, and the location rule maps locations to it. | `kind: "cluster"` (was `room` and `rack`) |
| **Landmark** | Stairs, lift, toilet: drawn and labelled to help people find their way; holds no stock. | `kind: "stairs" \| "lift" \| "wc"` (unchanged) |
| **Floor** | Everything walkable: the space between clusters inside the building. | `kind: "floor"`, or simply the inside cells that belong to no cluster or landmark (MQ3) |
| **Unnamed cluster** | An outlined region with no name (many on Lantai 4). | `kind: "cluster", name: null`. Drawn, but no stock can map to it until it has a name (MQ4) |

**Schema v2 (converter changes, all in `layout_to_json.py`):**
- `rooms` → `regions`.
- Kinds: `cluster`, `stairs`, `lift`, `wc`, `floor`.
- `walls` → `outlines`: the same edges, drawn as cluster outlines, never used for routing.
- `version: 2`.
- Ids stay as slugs (`L2-203`).
- The location rule and `room-bins.json` (renamed `cluster-locations.json`) work as in R1.3,
  with "room" read as "cluster".
- `layout_to_json.py` keeps its quirk handling (spec §5.1).

**Location ids and labels (MQ11, decided in principle):**
- The **id** is what's stored, scanned and sent: `201`, `203`, as today. It's the cluster's
  location value in the data. Nothing on the server or in v1 changes: in the v1 contract
  `location` is free text in six places (`/items/find`, the order items in `/shopee/orders` and
  `shopee_orders_update`, `/stocks/update` both ways, `stocks_update`), and no format is checked.
  v1 keeps showing the id.
- The **label** is what people read: *L2 Cluster 3*, *L3 Rak 2*. Each cluster in the layout
  data carries one. It's additive in the layout and needs no database change.
- One function per client, `displayLocation(id)`, used by every screen that shows a location:
  the label when the id is a cluster in the layout, otherwise the raw id (a typo, an undrawn
  cluster, no layout cached yet). Android: Finder and tray, Stockkeeping steps and confirm,
  count tasks, Picking lines. Console: Stock, Tasks, Orders; search matches both; CSV keeps the
  id and adds a label column.
- Open details:
  - **MQ11a:** written labels in the data, with the converter's generated value as default.
    Generating them from the id would hard-code today's format.
  - **MQ11b:** show *L2 Cluster 3 · 203* while people learn the names.
  - **MQ11c:** a typed label is turned into its id before sending.
  - **MQ11d:** the console reads `GET /v2/layout`, opened to admin accounts.
- Printed labels keep the id in the barcode or QR, and show the label as text.

**Drawing:**
- Clusters: light grey with a thin outline.
- Landmarks: hatched, as before.
- Floor: the background.
- Unnamed clusters: outline only.
- **Never colour alone:** a highlighted cluster gets a strong fill, a thicker outline and its
  label in bold. Light and dark themes come from the app theme.

## 4. The Finder tray

### 4.1 Flow

1. The Finder works as today: scan or type, then results.
2. **Tapping a result opens a bottom tray** (a Material bottom sheet, half height, which can be
   dragged to full height):
   - the name, SKU and total quantity;
   - **each location with its quantity**, from the stock snapshot;
   - the **map area** (§4.2), or the no-location state (§4.3).
3. An exact scan (a SKU or barcode hit with one result) opens the tray directly. This saves a tap
   and matches the V2_UX §3.1 proposal.
4. The scan field keeps the focus while the tray is open. A new scan replaces the tray's item.

### 4.2 Map area (the item has a location on the map)

- It shows the **floor** of the item's location, fitted to the tray's width, with the cluster
  highlighted and its name.
- The "Kamu disini" pin stays as a reference point (MQ5).
- **One location per item** in `single` mode (production). The component still handles several
  (`multi`): each is highlighted, and floor chips above the map (*Lantai 2 · 1*, *Lantai 3 · 2*)
  switch floors, starting with the location that holds the most stock.
- **A location that matches no cluster** (`203A`, a typo, a cluster not drawn yet) is listed
  under the map as *not on the map*. If nothing matches, it shows the §4.3 state with that
  wording.
- In the tray, the map supports pinch-zoom and pan. A *Full map* button opens the whole map on
  its own screen (the same component, with all floors and cluster tap). That screen is optional
  for round 1 (MQ1).
- The tray works **without the map**: with the flag off, the device switch off, or no cached
  layout and no network, it shows the item and its locations as text. The Finder tray can
  therefore ship before the map (§5).

### 4.3 No stock recorded (the common case today)

In production, stock always has a location (§2). An item without one is an item **with no stock
recorded at all**.

**Recommendation (MQ2): no empty map.** A map with nothing highlighted reads as "it's nowhere"
or as a bug. Instead the tray shows:

- **Stok belum dicatat** (*No stock recorded yet*);
- its last stock change, if the per-item history (S8) is cheap to reach: who and when (*Dihitung
  oleh eko · 2 hari lalu*). Otherwise leave this line out;
- **Catat lokasi** (*Record location*): opens Stockkeeping's **Count**, prefilled for this item.
  In `single` mode that records the location and the quantity in one step (§6), so finding an
  unrecorded item turns into recording it.

A location that matches no cluster (`101` today, or a typo) shows the location as text with *not
on the map*.

**An assembled item** (a standard BOM header) has no stock of its own: picking it means finding
its parts. Its tray lists **the parts with their locations and quantities**. It needs the item's
BOM from the server: the app only receives BOM lines already expanded inside orders. One
additive read does it: either `components` on assembled results of `/v2/items/find`, or a
`GET /v2/items/{sku}/parts`; v1 is unchanged. It highlights the parts' clusters on the map, and puts
*Catat lokasi* on each part that has no stock recorded. It never says "no stock recorded" for
the bundle itself (MQ15).

Alternatives considered:

- **(b) The floor map with nothing highlighted and a banner.** It suggests a location that
  doesn't exist and costs drawing time.
- **(c) Hide the tray, keep today's `📍 -` row.** It's honest, but it hides the "record
  location" prompt where it's most useful.

### 4.4 Cluster tap (full map, and the tray's map)

Tapping a cluster opens a small sheet: its name, the floor, and **what's stored there** with
quantities, from the stock snapshot filtered by the cluster's locations. This is the "bin
lookup" of Finder round 1 (F2), and the stocktaking view for §6.

### 4.5 The other Finder ideas (V2_UX §3.1, MQ13)

V2_UX §3.1 proposed a Finder round 1 with four questions:

| # | Idea | What it would look like | In this round? |
|---|---|---|---|
| F1 | Which situations really happen (find for a pick, put away, unknown label, shelf check) | Not a feature: a question for operations | **No**. The trial events (§5) count tray opens, with or without a location; ask operations on the device day |
| F2 | Bin lookup: scan a location, see what should be there | Scanning `203` in the Finder opens the cluster sheet (§4.4) instead of searching items | **Yes**: it's the cluster sheet, already in F3. Without the map, F1 can do it as a text list |
| F3 | Recognise order labels and SNs | Scanning an SN or tracking number says *Label pesanan 2512… → buka di Picking* instead of "no items found" | **Later**: small, but not about locations |
| F4 | Prices on the scanner | – | **No** (already decided: operators don't need them) |

Also proposed there: live search while typing, and recent searches on the device. Both are
**later**. They change how searching feels, which this round doesn't need, and the tray already
removes the second lookup after a search.

**Verdict:** only F2 belongs here, and it comes free with the cluster sheet. The rest would
widen the round without serving its question (does the map help find things?).

## 5. Scope and order

| Round | What | Needs |
|---|---|---|
| **F1: Finder tray** (replaces T6.15d) | Tray with locations and quantities, no-location state, *Catat lokasi*, an assembled item's parts. **No map.** | One additive `/v2` read for an assembled item's parts (§4.3); the rest from the stock snapshot |
| **F2: cluster map** (T6.25 reworked) | Converter v2, `GET /v2/layout` (ETag), `/v2/meta` flag, `POST /v2/events` | MQ3, MQ4 |
| **F3: map in the tray** (T6.26 reworked) | Layout cache, matchers, floor drawing, highlight, floor chips, cluster tap; *Full map* screen optional | F1, F2 |
| Parked (MQ6) | Picking route over the floor | Locations used extensively |

**The Picking route (MQ6, parked), if it comes back:**
- Without walls the model is simpler. Walk over floor cells (4 neighbours, cost 1). Clusters and
  landmarks are obstacles.
- A stop is reached at **any floor cell next to the cluster**.
- Stairs and lift work as before.
- The spec's three reference routes have to be recomputed with these rules; they were computed
  with the wall penalty.

**Trial events (S6):** `finder_tray_opened` (with `on_map: true|false|none`), `map_floor_switched`,
`cluster_tapped`, `full_map_opened`, `record_location_tapped`, `bin_lookup` (F2). They answer
two questions: do workers look at the map, and how often does an item have no stock recorded?

## 6. Stock flows while few items are recorded

### 6.1 What Count and Receive do (verified in `queries/stocks.apply_stock_update`)

Production runs `single` (MQ7). A count is a **set**; Receive is an **add**.

| | `single` (production) | `multi` (not used) |
|---|---|---|
| Count at cluster `203`, item recorded nowhere | Creates the stock at `203` with the count. ✅ | Same. ✅ |
| Count at `203`, item recorded at `210` | Moves all of it to `203`, then sets it. Placing and counting in one step; *Use 210* / *Move it first* ask first (K3). ✅ | Sets only `203`; `210` stays. |
| Receive 5 at `203` | Adds 5, at `203` (stock moves there first). ✅ for a delivery | Adds 5 at `203`. ✅ for a delivery |
| Receive used to *record* goods already on the shelf | ❌ when the item already has stock: it adds, so the goods count twice | ❌ the same |

- **"Use Receive for now" isn't needed.** In `single`, Count already records an item's location
  and quantity in one step. Receive stays for **new deliveries**, where adding is right. Receive
  on an item with no stock yet gives the same result as a Count, but it reads as a delivery in
  the stock log.
- The double-count risk the first version of this spec found applies only to `multi`, and
  production has no unlocated stock. Nothing to change (MQ8).
- Count tasks in `single` take no location when they're created, and the worker scans where they
  find the item (P-29). So they already work for items recorded nowhere.

### 6.2 Recommended flows by phase

The metric (MQ9, V2_STOCK_DELTA round 7) is the **share of the parts of what sells that have
located stock**:
- **What sells:** the order lines of the last 90 days, resolved the way orders are
  (`order_payload._components`). An order line uses its listing's marketplace BOM when there is
  one; otherwise it uses the listing's own SKU.
- **Parts only:** an assembled item is expanded through the standard BOM until only parts remain.
  Assembled items are never located themselves.
- Unused items drop out on their own: nothing sells them (MQ16 can wait).
- **Measured 2026-12-04: 30 of 355 parts sold in 90 days are located, 8.5 %.** The Recording
  phase. The recording to-do (MQ14) is the 325 others.
- The catalogue numbers (1,319 items, 931 empty rows) come from a raw copy of an Access database
  and are mostly noise, so they don't measure progress (V2_STOCK_DELTA round 8).

Today it's about 5 %, the **Recording** phase. §7 has the queries. A console list of physical
working items with no stock recorded (MQ14) would give the recording rounds their to-do list,
with no bundles on it.

| Phase | Coverage | Flows |
|---|---|---|
| **Recording** | < 50 % | **Deliveries:** Receive at the cluster they go to. **Items already on the shelf:** a Count wherever someone meets them: from the tray's *Catat lokasi*, from a count task per item (the admin picks items; the worker scans where they are), or a walk through one cluster at a time counting what's there. **Finder:** the "no stock recorded" tray (§4.3) is the common case. |
| **Filling** | 50–80 % | As above, plus **cluster rounds:** a count task per cluster against the cluster sheet's list (§4.4). Items found that aren't on the list get counted there. The console lists items still recorded nowhere. |
| **Recorded** | > 80 % | Counts by cluster are the norm. A pick of an item recorded nowhere could warn. Then the Picking route (MQ6) can be reconsidered. |

## 7. Server checks

Done on 2026-12-04: the stock mode (`single`), the locations in use (§2) and the catalogue size
(1,319 items). The "100 % located" figure only covered recorded stock (V2_STOCK_DELTA round 4).
Adjust `-U`/`-d` if production uses other names than `compose.yaml`.

**Where operations' "SKUs without a location" come from**: every stock row, by whether it has a
location and whether it holds stock (rows at 0 were left out of the first query):

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec db psql -U postgres -d bakingholic -c "
SELECT nullif(trim(location), '') IS NOT NULL AS has_location, stock > 0 AS in_stock,
       count(*) AS rows, count(DISTINCT sku) AS skus
FROM warehouse.stocks GROUP BY 1, 2 ORDER BY 1, 2;"
```

**Coverage of the parts that sell** (MQ9): the order lines of the last 90 days, resolved the
way orders are (marketplace BOM, else the listing's own SKU), expanded through the standard BOM
to parts. `not_in_catalogue` counts SKUs on listings that match no item. Tested on a scratch
schema with a marketplace listing (a plain part and an assembled one), a listing sold by its own
SKU, and an unknown SKU.

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec -T db psql -U postgres -d bakingholic <<'SQL'
WITH RECURSIVE lines AS (
  SELECT coalesce(l.model_id, l.item_id) AS shopee_id,
         coalesce(nullif(trim(l.model_sku), ''), nullif(trim(l.item_sku), '')) AS sku
  FROM shopee.order_item_list l JOIN shopee.orders o ON o.order_sn = l.order_sn
  WHERE o.ship_by > now() - interval '90 days'
), seeds AS (
  SELECT d.component_sku AS sku FROM lines JOIN warehouse.bom_details_marketplace d ON d.shopee_id = lines.shopee_id
  UNION
  SELECT lines.sku FROM lines WHERE lines.sku IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM warehouse.bom_headers_marketplace m WHERE m.shopee_id = lines.shopee_id)
), parts(sku) AS (
  SELECT sku FROM seeds
  UNION
  SELECT d.component_sku FROM parts JOIN warehouse.bom_headers h ON h.sku = parts.sku
  JOIN warehouse.bom_details d ON d.bom_header_id = h.id
)
SELECT count(*) AS parts_sold,
       count(*) FILTER (WHERE i.sku IS NULL) AS not_in_catalogue,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM warehouse.stocks s WHERE s.sku = p.sku AND s.stock > 0
                                        AND nullif(trim(s.location), '') IS NOT NULL)) AS parts_located
FROM parts p LEFT JOIN warehouse.items i ON i.sku = p.sku
WHERE NOT EXISTS (SELECT 1 FROM warehouse.bom_headers h WHERE h.sku = p.sku);
SQL
```

## 8. Questions

**All answered in V2_STOCK_DELTA rounds 3–9** (2026-12-04), which win over this file where they
differ. Notably: no "Kamu disini" pin (MQ5); the typed-label rules (MQ11c, round 9); label
renaming in the console and finer positions are pinned (MQ4, MQ10). The table below is the
question list as asked.

Decided in V2_STOCK_DELTA round 3: MQ6 (Picking route parked), MQ7 (`single`), MQ8 (no change),
MQ11 in principle (ids stay, labels for display).

| Ref | Question | Recommendation | Needed |
|---|---|---|---|
| MQ1 | What does the tray show, and is the *Full map* screen in round F3? | §4.1–§4.2: locations with quantities and the floor map highlighted; *Full map* optional, first if it's cheap | before planning F1 |
| MQ2 | What does the tray show for an item with no stock recorded? | §4.3: *Stok belum dicatat*, *Catat lokasi* (opens Count); no empty map | before planning F1 |
| MQ3 | Is the largest unnamed region on each floor the walkable floor? Are the other unnamed regions clusters? | Confirm against the drawing. The converter then marks the largest inside region as `floor` (or `Layout.xlsx` gets a marker, e.g. the name *Lantai*) | before F2 |
| MQ4 | Do the unnamed clusters (Lantai 1: 7, Lantai 3: 4, Lantai 4: 11) get names in `Layout.xlsx`? | Yes, before the trial. Until then they're drawn as outlines and hold no stock | before the trial |
| MQ5 | Keep the "Kamu disini" pin and the landmarks? | Yes: they're how people find their way on a plan | before F3 |
| MQ9 | Thresholds (metric decided in round 8: located parts of what sold in 90 days, today 8.5 %) | < 50 %, 50–80 %, > 80 % (§6.2, §7) | before the trial |
| MQ17 | Remove the 931 empty stock rows (no location, no stock)? | Yes: a maintenance script, dry run then `--confirm`, never touching a row with stock or a location, logged | before planning F1 |
| MQ15 | Is an assembled item (a BOM header) ever stocked as a finished, pre-packed item? | No: assembled at pick time; its tray shows its parts (§4.3) | before planning F1 |
| MQ16 | How are the ~200 unused items told apart? | Not needed now: the marketplace working set leaves them out | later |
| MQ10 | Finer positions (a shelf inside a cluster) now? | No: locations stay cluster names. A later format like `203-2` maps with `prefix` (R1.3), with no app change | later |
| MQ11a | Labels written in the data or generated from the id? | Written, with the converter's generated value as default | before F2 |
| MQ11b | Show both (*L2 Cluster 3 · 203*) while people learn the names? | Yes | before F3 |
| MQ11c | A typed label works as input? | Yes, turned into the id before sending | before F3 |
| MQ11d | Console layout: open `GET /v2/layout` to admins, or an `/admin/layout` copy? | Open `/v2/layout` to admins | before F2 |
| MQ12 | Location `101` isn't on the drawing: is it Lantai 1's *Rak*? | Yes: *Rak* gets id `101` | before F2 |
| MQ14 | A console list of the parts that sell with no location (325 today), as the to-do for recording rounds? | Yes, in Stock & finder, from the §7 query; parts only, never bundles | before planning F1 |
| MQ13 | Finder extras (V2_UX §3.1 F1–F4) in this round? | Only F2, through the cluster sheet (§4.5); F3, live search and recent searches later; F4 no | before planning F1 |
