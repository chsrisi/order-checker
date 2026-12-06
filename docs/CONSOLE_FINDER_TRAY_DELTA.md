# Console Finder tray: decision delta

Decisions on [CONSOLE_FINDER_TRAY_SPEC.md](CONSOLE_FINDER_TRAY_SPEC.md) (checked against `dev`
@ `9982d88`). One dated round per maintainer reply; later rounds win; this file wins over the
spec.

## Round 1 (2026-12-06)

| # | Decision | Status |
|---|---|---|
| Q1 | The map follows the server's `WAREHOUSE_MAP` (read from `/meta`) | ✅ |
| Q2 | The map is **optional**: collapsed by default, with a slim "head" bar at the bottom of the tables area (*Peta ▸*, floor name when open). Clicking the head expands the map; clicking again collapses it. Phone: see below | ✅ (phone ✅ by working default, veto open) |
| Q3 | Map and sidebar on the Stock tab only | ✅ |
| Q4 | Phone: a non-modal bottom panel for the item and location tray | ✅ |
| Q5 | Location tray and bin lookup in the console | ✅ |
| Q6 | Assembled-item parts: not in the first version; pinned in TODO.md (additive `/admin` route needed) | 📌 |
| Q7 | No trial events from the console | ✅ |
| Q8 | The map replaces the backlog row "A map in the console" and the UX.md "Requested, not planned" line when it ships | ✅ |
| Q9 | Table height fixed (about 45 vh, internal scroll), no splitter | ✅ |
| Q10 | Version / PR split | ❓ working default below; being coordinated with the maintainer's other session |

### Consequences of Q2 (the head)

- **Desktop:** the grid keeps its two rows on the left. Collapsed, the second row is only the
  head (about 36 px) and the tables use the freed height; expanded, the table area is about
  45 vh and the map takes the rest. The sidebar still spans the full height.
- Selecting something (a row, a bin result, a cluster) does **not** force the map open; the
  head shows the selected item's floor and cluster label (*Peta · L2 Cluster 3*) so the
  highlight is discoverable. The open/closed state is remembered for the session (a store,
  not `localStorage`).
- The head is a real `button` (`aria-expanded`), reachable by keyboard.
- With `WAREHOUSE_MAP` off or no layout: no head, one row, as today.

### Phone (decided, veto open)

- The same head, full width, directly under the toolbar and above the cards; collapsed by
  default. Expanded, the map is inline at the width of the screen (about 50 vh at most) with the
  floor chips above it; pinch/drag, plus ＋ − buttons. The cards scroll below it.
- The tray is the bottom panel of Q4 (half height, *Perbesar* to 80 %, ✕). A cluster tap while
  the panel is open replaces its content with the location list. The panel and the open map
  never need to be on screen together at full size: opening the panel at 80 % hides the map's
  controls only by covering them, so the map auto-collapses when the panel is expanded.
- Checked at 390 px.

### Q10: working default (until agreed)

Two PRs, as for v0.4/v0.5 and v2: a **docs PR** (this spec, this delta, the plan step and the
UX brief, §7 tracker rows) merged first, then an **implementation PR** (map logic, component,
page layout, tests, SYSTEM_REFERENCE/UX §3.6 as built, TODO and tracker closed). The feature
ships in the **release after v0.10.0** (v0.11.0), as a normal feature (no `V2_` prefix).

### Open questions

| # | Question | Status |
|---|---|---|
| Q10 | Version and PR split | ❓ default above |
| Q11 | Phone map: the default above (same head, inline when open), or a full-screen map page? | ❓ default: inline |
