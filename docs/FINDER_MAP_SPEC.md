# Finder tray and cluster map: reworked map spec

> **Status: spec, no code changes (2026-12-04).** Checked against `dev` @ `6a21190`. Reworks
> [WAREHOUSE_MAP_SPEC.md](WAREHOUSE_MAP_SPEC.md) (the chat POC) after the maintainer's corrections
> of 2026-12-04. Decisions so far: [V2_STOCK_DELTA.md](V2_STOCK_DELTA.md) S3–S10 and R1.3. The
> answers to §8 go into a new round of that delta. Until then, plan tasks T6.25 and T6.26 are on
> hold.

## 1. What changed

The maintainer's corrections:

1. **The entry point is the Finder.** On the Finder screen, tapping an item opens a **bottom
   tray**. The tray shows the region of the map where the item is stored, highlighted. When the
   item has no location, the tray shows something else (§4.3). Today well under half of the
   stock has a location.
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
  proposed to wait (§5, MQ6).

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

**Locations and stock:**
- Today a location is a cluster name such as `203` (S3). The `exact` rule therefore puts
  today's locations on the map with no extra mapping. The `A-01`-style bins in the spec are test
  fixtures only.
- `warehouse.stocks` has one row per (SKU, location). `location` NULL means **unlocated**.
- `STOCK_LOCATION_MODE` decides what a count does (§6). This machine can't tell which mode
  production runs. The handheld's Device info shows it, and the commands are in §7.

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
- **Several locations:** each is highlighted. When they're on different floors, chips above the
  map (*Lantai 2 · 1*, *Lantai 3 · 2*) switch floors. The chip of the location with the most
  stock is chosen first.
- **A location that matches no cluster** (`203A`, a typo, a cluster not drawn yet) is listed
  under the map as *not on the map*. If nothing matches, it shows the §4.3 state with that
  wording.
- In the tray, the map supports pinch-zoom and pan. A *Full map* button opens the whole map on
  its own screen (the same component, with all floors and cluster tap). That screen is optional
  for round 1 (MQ1).
- The tray works **without the map**: with the flag off, the device switch off, or no cached
  layout and no network, it shows the item and its locations as text. The Finder tray can
  therefore ship before the map (§5).

### 4.3 No location (the common case today)

**Recommendation (MQ2): no empty map.** A map with nothing highlighted reads as "it's nowhere"
or as a bug. Instead the tray shows:

- **Lokasi belum dicatat** (*No location recorded yet*), with the total quantity, so the worker
  still learns whether there is stock;
- where it was last seen moving, if that's cheap to show: the last stock change from
  `stocks_log`, with who and when ("Diterima oleh eko · 2 hari lalu"). This needs the per-item
  history endpoint (S8). Without it, leave this line out.
- **Catat lokasi** (*Record location*): opens Stockkeeping prefilled for this item, in the
  placement flow of §6.3, so finding an item without a location turns into recording one.

Alternatives considered:

- **(b) The floor map with nothing highlighted and a banner.** It suggests a location that
  doesn't exist and costs drawing time.
- **(c) Hide the tray, keep today's `📍 -` row.** It's honest, but it hides the "record
  location" prompt where it's most useful.

### 4.4 Cluster tap (full map, and the tray's map)

Tapping a cluster opens a small sheet: its name, the floor, and **what's stored there** with
quantities, from the stock snapshot filtered by the cluster's locations. This is the "bin
lookup" of Finder round 1 (F2), and the stocktaking view for §6.

## 5. Scope and order

| Round | What | Needs |
|---|---|---|
| **F1: Finder tray** (replaces T6.15d) | Tray with locations and quantities, no-location state, *Catat lokasi*. **No map.** | Nothing new on the server |
| **F2: cluster map** (T6.25 reworked) | Converter v2, `GET /v2/layout` (ETag), `/v2/meta` flag, `POST /v2/events` | MQ3, MQ4 |
| **F3: map in the tray** (T6.26 reworked) | Layout cache, matchers, floor drawing, highlight, floor chips, cluster tap; *Full map* screen optional | F1, F2 |
| Later (MQ6) | Picking route over the floor | The trial's answer to "is the map used?" |

**The Picking route (MQ6), if it comes back:**
- Without walls the model is simpler. Walk over floor cells (4 neighbours, cost 1). Clusters and
  landmarks are obstacles.
- A stop is reached at **any floor cell next to the cluster**.
- Stairs and lift work as before.
- The spec's three reference routes have to be recomputed with these rules; they were computed
  with the wall penalty.

**Trial events (S6):** `finder_tray_opened` (with `on_map: true|false|none`), `map_floor_switched`,
`cluster_tapped`, `full_map_opened`, `record_location_tapped`. They answer two questions: do
workers look at the map, and how often does an item have no location?

## 6. Stock flows while locations are sparse

### 6.1 What a count does today (verified in `queries/stocks.apply_stock_update`)

A count is a **set** at a scanned location. Receive is an **add**.

| | `single` mode | `multi` mode |
|---|---|---|
| Count at cluster `203`, item unlocated (10) | All the item's stock, the unlocated 10 included, **moves to `203`**, then is set to the count. Placing and counting in one step. ✅ | **Only the `203` row** is set to the count. The unlocated 10 stays. **Total = 10 + count**: overstated if those were the same goods. ⚠️ |
| Receive 5 at `203`, item unlocated (10) | Everything moves to `203`, +5 → 15 at `203`. ✅ for a delivery | `203` +5, unlocated still 10 → total 15. ✅ for a delivery |
| Receive used to *place* existing stock | ❌ adds: the goods are counted twice | ❌ adds: the goods are counted twice |
| Move from "no location" | No need: Count places it | Not possible on Android: Move starts by scanning a source location, and unlocated stock has none to scan |

- Count tasks: a `multi` task requires a bin when it's created, while a `single` task takes none
  and the worker scans where the item is (P-29).
- **"Use Receive for now" doesn't work for stock already on the shelves:** it adds, so every
  placed item would be counted twice. Receive is right only for **new deliveries**, and there it
  already records a location.

### 6.2 Recommended flows by phase

The metric is the **share of on-hand quantity with a location** (§7 has the query). The share
of SKUs is the second number.

| Phase | Coverage | Flows |
|---|---|---|
| **Placing** | < 50 % | **Deliveries:** Receive at the cluster they go to (adds, records the location). **Existing stock:** *place and count* (§6.3) whenever someone touches an item: from the Finder's *Catat lokasi*, from a count task, or from a tidy-up round by cluster. **Count tasks:** per item, not per cluster; the worker scans where they find it. **Finder:** the no-location tray (§4.3) is the common case. |
| **Filling** | 50–80 % | As above, plus **cluster rounds:** a count task per cluster, using the cluster sheet's list (§4.4) of what should be there. Items found that aren't on the list are placed. Unlocated leftovers are reviewed in the console: "unlocated stock, by item". |
| **Located** | > 80 % | Counts by cluster are the norm. A pick from an item with no location warns. The map is worth its weight; the Picking route (MQ6) can be tried. |

### 6.3 *Place and count*: one change, two modes (MQ8)

**Goal:** a worker at cluster `203` with item X in hand records "X is here, and there are N",
and the item's unlocated stock never double-counts.

- **`single`:** today's Count already does this. No change.
- **`multi`, recommended (a):**
  1. After the count's quantity, when the item has unlocated stock, ask *"Is there more of X
     somewhere else?"*
  2. **No** (the usual answer while placing): the unlocated row goes to 0 in the same
     transaction, logged with a new reason `place_unlocated` (the stock log shows what happened).
  3. **Yes:** the unlocated row stays as it is.

  Server: an additive flag on the count, `absorb_unlocated: true` (v2 and tasks only; v1 is
  unchanged). Android: one more question on the confirm step, only when the item has unlocated
  stock.
- **(b) Switch production to `single` until coverage passes 80 %.** Going from `single` to
  `multi` later needs no data change; going from `multi` to `single` now needs the merge script.
  This is simplest if the warehouse rarely splits one item over several clusters. It's a
  business decision, so it's listed here, not recommended blind.
- **(c) A Move from "no location" on Android.** It places the goods, but doesn't count them:
  two steps where (a) takes one.

## 7. Server checks to answer before deciding (this machine has no production data)

Stock mode: the handheld's **Device info** shows it. On the server:

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec server printenv STOCK_LOCATION_MODE   # empty = multi
```

Location coverage (adjust `-U`/`-d` if production uses other names than `compose.yaml`):

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec db psql -U postgres -d bakingholic -c "
SELECT round(100.0 * sum(stock) FILTER (WHERE nullif(trim(location), '') IS NOT NULL) / nullif(sum(stock), 0), 1) AS pct_qty_located,
       count(DISTINCT sku) FILTER (WHERE nullif(trim(location), '') IS NOT NULL) AS skus_located,
       count(DISTINCT sku) AS skus_in_stock
FROM warehouse.stocks WHERE stock > 0;"
```

Which locations are in use (to check them against the cluster names, `exact` rule):

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec db psql -U postgres -d bakingholic -c "
SELECT location, count(*) AS skus, sum(stock) AS qty FROM warehouse.stocks
WHERE stock > 0 AND nullif(trim(location), '') IS NOT NULL GROUP BY 1 ORDER BY 3 DESC LIMIT 40;"
```

## 8. Questions

| Ref | Question | Recommendation | Needed |
|---|---|---|---|
| MQ1 | What does the tray show, and is the *Full map* screen in round F3? | §4.1–§4.2: locations with quantities and the floor map highlighted; *Full map* optional, first if it's cheap | before planning F1 |
| MQ2 | What does the tray show for an item with no location? | §4.3: *Lokasi belum dicatat*, the total, *Catat lokasi*; no empty map | before planning F1 |
| MQ3 | Is the largest unnamed region on each floor the walkable floor? Are the other unnamed regions clusters? | Confirm against the drawing. The converter then marks the largest inside region as `floor` (or `Layout.xlsx` gets a marker, e.g. the name *Lantai*) | before F2 |
| MQ4 | Do the unnamed clusters (Lantai 1: 7, Lantai 3: 4, Lantai 4: 11) get names in `Layout.xlsx`? | Yes, before the trial. Until then they're drawn as outlines and hold no stock | before the trial |
| MQ5 | Keep the "Kamu disini" pin and the landmarks? | Yes: they're how people find their way on a plan | before F3 |
| MQ6 | The Picking route: drop, or park until the trial shows the map is used? | Park (§5) | before planning F3 |
| MQ7 | Production stock mode and coverage (§7 commands) | – | before deciding MQ8 |
| MQ8 | *Place and count* in `multi`: (a) ask "more elsewhere?" and absorb the unlocated row, (b) switch to `single` for now, (c) a Move from "no location" | (a), unless MQ7 shows `single` already | before planning F1 (its *Catat lokasi* action) |
| MQ9 | Coverage thresholds and the metric | Quantity share; phases < 50 %, 50–80 %, > 80 % (§6.2) | before the trial |
| MQ10 | Finer positions (a shelf inside a cluster) now? | No: locations stay cluster names. A later format like `203-2` maps with `prefix` (R1.3), with no app change | later |
