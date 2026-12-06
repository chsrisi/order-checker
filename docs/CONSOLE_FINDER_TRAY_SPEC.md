# Console Finder tray: spec

> **Status: spec, step 1 of the planning flow (no code changes).** Checked against `dev` @
> `9982d88` (2026-12-06). Requested by the maintainer 2026-12-06 ([TODO.md](../TODO.md) §5).
> Replaces the backlog item "A map in the console" (S9). Every claim in §2 was checked in the
> code; where the code and an older doc disagree, the code is quoted.

## 1. The request

A tray like the Android one (T13.4/T13.8) in the console's **Warehouse → Stock & finder**.
Desktop layout:

```
+-------------------+-----------+
| tables            |           |
|                   |  info     |
+-------------------+  sidebar  |
| map               |           |
+-------------------+-----------+
```

The tables top left, the map below them, the info sidebar on the right for the full height.
Needs a phone layout below 768 px ([UX.md](UX.md) §1.3).

## 2. Current behaviour (verified)

### 2.1 The console's Stock & finder page

`frontend/admin-web/src/views/StockView.vue` (215 lines):

- Three tabs: **Stock**, **To record** (`UnrecordedParts`), **Changes** (`StockChanges`).
- Desktop: `.page.split` is a two-column grid (`minmax(0,1fr) 320px`) **only while an item is
  selected** (`!mobile && selected`). With nothing selected the table has the full width.
  The sidebar is `<aside class="side">` holding `ItemCard`.
- Phone (`useIsMobile`, below 768 px): the table becomes `.mcard` cards; `ItemCard` opens in a
  full-width `NDrawer`.
- `ItemCard` shows: SKU, name, barcode (if the item was found by barcode), each location with
  quantity (through `displayLocation`) and the total, *needed by* (orders from the live orders
  store, linking to `/orders?find=`), and the last 5 stock changes with *see all*.
- Search (`filterStock`) covers SKU, name, location (id **and** label) and barcode; a barcode
  that matches nothing locally is looked up once through `/items/find` (300 ms debounce).
- Data: `useStock` (`stocks_update` live frames), `useOrders`, `useLayout`.
- No map and no tray exist in the console. The map's switch (`warehouse_map`) is not read by the
  console anywhere (grep: only `lib/devices.ts`, which edits a device's switch).

### 2.2 The layout in the console

- `stores/layout.ts` loads `GET /v2/layout` with its ETag (5-minute revalidation) and
  `lib/locations.ts` builds a label index from it. **The `Layout` type there is deliberately
  partial** (`floors[].regions[]` with `id, kind, name, locations, label`); it has no `grid`,
  `outlines`, `cells` or `labelAt`. The map needs those, so the type grows.
- The endpoint is open to `Perm.CONSOLE`, not version-gated, and **always served** whatever
  `WAREHOUSE_MAP` says (`routers/v2/layout.py`, `config.warehouse_map()` docstring).
- Real data (`tools/warehouse-layout/warehouse-layout.json`, 20 KB): 4 floors, 12–15 regions
  each, 8/8/10/11 clusters. Small: no tiling or virtualisation concern.
- `GET /meta` (public) already carries `features.warehouse_map`.

### 2.3 How the Android tray works (T13.4, T13.8)

`ui/ops/FinderScreen.kt`, `ops/FinderLogic.kt`, `ui/ops/FloorMap.kt`, `ops/WarehouseLayout.kt`:

- **Not a modal**: a panel at the bottom of the Finder, half height, *Perbesar* to 80 %, ✕. A
  new scan goes to the field and replaces the tray's item. It survives leaving the Finder
  (`ops.tray` state holds `Tray.Item(sku, name)` or `Tray.Location(location)`).
- Opens on a result tap, or by itself when the search resolved exactly one item (P-82).
- **Item tray**: locations with quantity, most first; rows at 0 hidden; stock without location;
  total. No stock: *Stok belum dicatat* + **Catat lokasi** (a locked Count). An assembled item:
  *Dirakit dari* its parts, each with locations or its own *Catat lokasi* (`itemParts`).
- **Location tray** (*bin lookup*, P-83): a search equal to a location on record adds a row
  *📍 Lokasi 203 · n barang*; it opens the items stored there, each opening its item tray.
- **Map** (`MapSection`): shown when server `WAREHOUSE_MAP` **and** the device switch are on and
  a layout exists. `mapPlan` groups the item's located stock by floor (most stock first); floor
  chips when on several floors; the item's clusters are filled, outlined and labelled (never
  colour alone); *tidak ada di denah* for a location on no cluster; tapping a cluster opens its
  location tray; pinch/drag zoom 1–5×. Rendered on a Canvas from the layout's `grid`, `outlines`
  and region `cells` (runs `[row, firstCol, lastCol]`).
- Trial events (`finder_tray_opened`, `map_floor_switched`, `cluster_tapped`,
  `bin_lookup`, …) through `POST /v2/events`. The console has no events client.

### 2.4 What the console already has that the tray would reuse

| Need | Already there |
|---|---|
| Stock per item, live | `useStock` (`items`, `rows`) |
| Item content (locations, needed by, last changes) | `ItemCard` |
| Labels and layout | `useLayout` |
| Bin lookup match | `filterStock` matches location id and label |
| Phone detection | `useIsMobile` |

| Missing | Notes |
|---|---|
| Layout grid/cells types and a renderer | New `FloorMap.vue` (SVG) |
| Pure map logic (`mapPlan`, `clusterFor`, `regionAt`) | Port `LocationIndex` rules of `WarehouseLayout.kt` into `lib/locations.ts` or a new `lib/floorMap.ts` |
| Parts of an assembled item | `GET /v2/items/{sku}/parts` is version-gated (`require_client_version`, `routers/v2/items.py`), and the console has no `versionCode`: it needs an additive `/admin` route |
| Location tray | New small component |

## 3. Findings

1. **The layout (a tray plus a map) is mostly a rearrangement.** The data, labels, live stock
   and the item card exist. New work is the map renderer, the pure map logic and the page
   layout.
2. **The console is not a scanner.** *Catat lokasi* starts a Count on a device; the console
   does not change stock ([UX.md](UX.md) §1.3: admins look). The tray therefore drops that
   button. The *Stok belum dicatat* state still shows, and the console already has the
   **To record** tab for the same job.
3. **"Tray" is a different thing on desktop.** On Android it is a bottom sheet over a list. In
   the requested desktop layout the sidebar *is* the tray; there is no bottom panel. On a phone
   the tray can be the same bottom-panel pattern as Android (or the existing full drawer).
4. **The sidebar at full height changes the page's grid**: today the grid has one row (and
   exists only with a selection). It becomes two rows on the left, one tall cell on the right.
   The map needs an empty state before anything is selected.
5. **Tabs.** The tables sit inside the *Stock* tab. A map under *To record* or *Changes* has
   nothing to show unless an item is selected. Recommendation in Q3.
6. **Flag.** The Android map is behind `WAREHOUSE_MAP` plus a per-device switch (P-91). The
   console has no device. It should follow the server flag (from `/meta`), since a layout is
   served either way.
7. **Client contract v1 is untouched.** Everything here reads `/v2/layout`, `/meta`,
   `/admin/*` and the stock websocket the console already uses. `client_v1.json` doesn't change.
   A parts call for the console would be an additive admin route (needs your OK: it changes the
   OpenAPI snapshots, not the operator client).

## 4. Proposed design

### 4.1 Desktop (≥ 768 px)

```
+--------------------------------------------+------------------+
| Tabs: Stock | To record | Changes           |  Item sidebar    |
| toolbar (search, chips, location, CSV)      |  (ItemCard,      |
| table (page 50), fixed ~ 40 % of height     |   full height)   |
+---------------------------------------------+                  |
| Map: floor chips · FloorMap (SVG)           |                  |
|                                             |                  |
+---------------------------------------------+------------------+
```

- Grid: `minmax(0,1fr) 320px`, left column two rows (`tables`, `map`), right column one
  spanning cell (`grid-row: 1 / span 2`). The table area scrolls inside its own region so the
  map stays visible (a bounded height, e.g. `min(45vh, 420px)`; to settle in the UX brief).
- Selecting a row, a cluster, a bin result or a barcode hit sets one `selection`
  (`{kind:'item', sku}` or `{kind:'location', location}`); the sidebar, the map highlight and
  the table row all follow it.
- Item selected: the sidebar shows `ItemCard`; the map shows the floor of the item's
  highest-stock location, with the item's clusters highlighted; floor chips for several floors;
  *tidak ada di denah* beside a location on no cluster.
- Location selected (tapped cluster, or the bin-lookup row): the sidebar shows
  *Lokasi 203 · n barang*, listing the items stored there with quantities, each opening its
  item. The table filter is not changed.
- No selection: the map shows the first floor with no highlight; tapping a cluster selects it.
- No layout, or `warehouse_map` off: the map area is not rendered (a plain table and sidebar,
  as today). The layout of the grid collapses to one row.

### 4.2 Phone (< 768 px)

- The tab content stays a list of `.mcard` cards. The map is a **collapsible section** under
  the toolbar (*Peta*), closed by default, so the list is not pushed off screen; the floor chips
  stack/scroll horizontally; pinch/drag works on touch.
- The tray is the same bottom panel pattern as Android: a panel pinned to the bottom, half the
  viewport, *Perbesar* to 80 %, ✕ — **not** a modal, so the search field stays usable. Its
  content is `ItemCard` or the location list. (The existing full-width `NDrawer` is the
  alternative; see Q4.)
- Checked at 390 px.

### 4.3 The map component

- `FloorMap.vue`: one `<svg viewBox>` per floor from `grid.colX/rowY`; cells as `<rect>`/path
  per run; outlines from `outlines.below/right`; labels as `<text>`; highlighted clusters
  filled, thick outlined and bold-labelled (not colour alone); wheel/pinch zoom 1–5× and drag,
  plus ＋ − reset buttons for mouse users; a cluster `<g>` is a focusable button with
  `aria-label` (label · locations) so the map works from the keyboard.
- No new runtime dependency (SVG + pointer events); no map library.
- Pure logic in a tested module (`lib/floorMap.ts`): `clusterFor(location)` using the layout's
  `locationRule` (`exact`/`prefix`), `mapPlan(locations)`, `regionAt(floor, x, y)`; the same
  rules as `WarehouseLayout.kt` and the server's `layout_data.py` (the existing
  `locations.ts` header already promises that parity).

### 4.4 Tests (when built)

- Vitest: `floorMap` pure logic (exact and prefix rules, a location on no cluster, several
  floors ordered by stock); selection state (item ↔ location); `StockView` at both layouts
  (matchMedia stub): grid areas, empty state, no-layout fallback, row tap → highlight.
- Stock logic touched? No (read-only), but any filter test runs in both
  `STOCK_LOCATION_MODE`s if it reaches the server.
- Checked in a browser at desktop width and 390 px before done (UX §1.3).

## 5. Out of scope

- Changing stock from the console, *Catat lokasi*.
- Routes, picking paths, a full-map page ([archive/FINDER_MAP_SPEC.md](archive/FINDER_MAP_SPEC.md) decisions stand).
- Editing labels/layout in the console (backlog MQ4).
- Android changes.

## 6. Questions (each with a recommendation)

| # | Question | Recommendation |
|---|---|---|
| Q1 | Does the **map** render only when the server's `WAREHOUSE_MAP` is on (read from `/meta`), or whenever a layout exists? | Follow `WAREHOUSE_MAP`: one switch for the trial; the layout stays served for labels either way. |
| Q2 | Does the map show **before any selection** (an empty floor, tap a cluster to start), or only once something is selected? | Show it always when enabled: tapping a cluster is a useful way in, and the page does not jump. |
| Q3 | Do the map and sidebar belong to the **Stock tab only**, or the whole page? | Stock tab only. *To record* and *Changes* keep their current layout; opening an item from them still opens the sidebar/panel (no map). |
| Q4 | On a phone, the tray is a **bottom panel** like Android (non-modal) or the existing **full-width drawer**? | The bottom panel, to match the scanner and keep search usable; the drawer remains for opening an item from To record / Changes. |
| Q5 | **Bin lookup** and a **location tray** in the console (a cluster tap / a location search opens "items at 203")? | Yes. It is what makes the map useful and costs one small component; the data is in the stock snapshot. |
| Q6 | The tray's **assembled item parts** (*Dirakit dari*): does the console show them? This needs an additive admin route (`/v2/items/{sku}/parts` is version-gated, so the console can't call it). | Not in the first version: ship the map and the location tray, add parts later if operators ask (new TODO row). Avoids an API change now. |
| Q7 | **Trial events** (`POST /v2/events`) from the console? | No. The events measure scanner use; the console is an admin view. |
| Q8 | Does the map **replace** the "A map in the console" backlog row and the UX.md "Requested, not planned" lines? | Yes, when this ships: delete the TODO row and the UX line, and write §3.6 as built. |
| Q9 | Table height on desktop: fixed share of the viewport, or a draggable splitter? | Fixed (about 45 vh, internal scroll). A splitter is extra work for little gain. |
| Q10 | Version: a normal feature of the next release (v0.11.0 candidate), no `V2_` prefix? | Yes (per CLAUDE.md). |

## 7. Next step

On your answers: a decision delta (`CONSOLE_FINDER_TRAY_DELTA.md`), then a plan step (14+,
following T13.x's Goal/Refs/Change/Tests/Docs/Accept format) with a UX brief for the two layouts
before any code. Nothing here is built.
