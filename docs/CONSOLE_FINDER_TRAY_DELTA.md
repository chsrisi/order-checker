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
| Q10 | Version / PR split: docs PR first, then implementation PR; ships in v0.11.0 (the other session agrees; docs PR rebases onto `dev` after v0.10.0 merges, small TODO/plan edits) | ✅ (round 2) |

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
| Q10 | Version and PR split | ✅ round 2 |
| Q11 | Phone map: same head, inline when open | ✅ round 2 |

## Round 2 (2026-12-06)

| # | Decision | Status |
|---|---|---|
| Q10 | Docs PR first (spec, delta, plan step with the UX brief, tracker rows), then the implementation PR; release v0.11.0. Rebase the docs PR onto `dev` after the v0.10.0 release merged; keep TODO.md and plan edits small | ✅ |
| Q11 | Phone map inline under the head | ✅ |
| Q2 (refined) | **Selecting an item, a bin result or a cluster expands the map by default** and highlights it; the head is how it is collapsed again (no map, no highlight). With nothing selected the map stays collapsed (head only) | ✅ |

Round 1's "selecting does not force the map open" is replaced by the Q2 refinement above.

### Rule for a manual collapse (working default, veto open)

If the user collapses the map by hand, it stays collapsed for the rest of the session: later
selections update the head's text (*Peta · L2 Cluster 3*) but do not reopen it. Opening it by
hand makes the default (open on selection) apply again. State lives in a store, not
`localStorage`. The same on the phone; there the 80 % panel still collapses the map while it is
expanded.

## Round 3 (2026-12-07): map gestures, after the review of the step 17 code

The review found that the built map swallowed every touch (`touch-action: none`), so a swipe
over the phone's inline map never scrolled the page; pinch (Phone, round 1) was not built; and
the desktop wheel always zoomed, so the page did not scroll with the pointer over the map.

| # | Decision | Status |
|---|---|---|
| Q12 | At 1× a one-finger swipe over the map scrolls the page; zoomed in, a drag pans the map | ✅ |
| Q13 | Two-finger pinch zooms the map (1–5×) at any zoom, as round 1's Phone section said | ✅ |
| Q14 | The mouse wheel zooms only once the map is zoomed in, or with Ctrl; at 1× it scrolls the page. ＋ − ⟲ unchanged | ✅ |

Consequence: round 1's "pinch/drag, plus ＋ − buttons" (Phone) now holds as built; T17.3's
"zoom by wheel" is narrowed by Q14.

## Round 4 (2026-12-07): frozen header and footer, a 25 % map

Found on the built page: the whole Stock & finder content scrolled, toolbar and map included,
and the table area was a fixed 45 vh box.

| # | Decision | Status |
|---|---|---|
| Q15 | Desktop Stock tab: the page fills the window and never scrolls as a whole. Frozen header = the tabs, the toolbar and the table header; frozen footer = the table's pagination; only the table body scrolls. The map sits below the table. Replaces round 1's Q9 (about 45 vh with internal scroll) | ✅ |
| Q16 | The expanded desktop map is 25 % of the window height, its head included | ✅ |
| Q17 | Phone: the toolbar sticks under the app bar while the cards scroll (there is no table header on a phone) | ✅ |

Consequences: the drawing letterboxes inside the 25 % strip, so the map's zoom, drag and label
sizes are computed from the drawn size, not the width; labels never go below the phone's sizes;
the *not on the map* note sits on the chips' line in the strip. Found while checking it in a
browser: on a phone with the tray open, the page itself took the bottom panel's class and turned
into a fixed box over the app bar (T17.5 defect, fixed with it).

## Round 5 (2026-12-07): a location selection is the location filter

| # | Decision | Status |
|---|---|---|
| Q18 | One linked state: a cluster click, the bin row and the toolbar's location dropdown set both the location selection (sidebar list, map highlight) and the table's location filter. Cleared together by the sidebar ✕, a click on the same cluster, or the filter's own ×. Opening an item from the filtered table keeps the filter | ✅ |
| Q19 | The location dropdown is multi-select; a cluster with several locations fills in all of them | ✅ |
| Q20 | The bin row works like a cluster click and clears the search text, so the filter alone applies | ✅ |
| Q21 | Desktop map strip: 25 vh as round 4, or 33 vh (compared side by side 2026-12-07) | ❓ working default 25 vh |

Detail (working default, veto open): the ✕ of an item opened from a filtered table goes back
to the location list (with the cluster's title); the next ✕ clears the selection and the
filter. The dropdown shows the first location and *+N*.

## Round 6 (2026-12-07)

| # | Decision | Status |
|---|---|---|
| Q21 | The open desktop map strip is **30 vh** (head included); replaces round 4's 25 % (Q16) | ✅ |
| Q22 | Clearing the selection (its filter's ×, the ✕, the same cluster again) keeps the map on the floor that was showing, not the first floor | ✅ |

## Round 7 (2026-12-19): phone tray, after checking it at phone size

Found on a phone: the bottom panel left the app bar, the toolbar, the search and half the map
above it, and the map was cut by the panel.

| # | Decision | Status |
|---|---|---|
| Q23 | Phone, no tray open: the map (head, and the drawing when open) is pinned with the toolbar under the app bar while the cards scroll | ✅ |
| Q24 | Phone, a tray opened from a stock row: the map shows inside the tray, right under the item's location lines | ✅ |
| Q25 | Rule for every mobile tray (docs/UX.md §1.1): it fills the whole view (no page, toolbar or search left above it), has a close button and no larger/smaller switch. Replaces round 1's phone panel (half height, *Perbesar* to 80 %, ✕) and its collapse of the map at 80 % | ✅ |
| Q26 | The scanner app's Finder tray follows Q25, as a patch release (3.1.1) | ✅ |
| Q27 | The console's default size on a phone is Medium (90 %); Small (80 %) stays the desktop default | ✅ |

Consequences: the store's `collapseForPanel` (the 80 % panel hiding the map) is gone; a tray
opened from a cluster lists the location's items with the map under them; the pinned open map
keeps at most a third of the screen for its drawing so the cards still show. In the scanner app
the tray is a popup that never takes focus, so the scan field keeps the scanner's keystrokes;
Back closes the tray.

## Round 8 (2026-12-19): one tray component, under the top bar

| # | Decision | Status |
|---|---|---|
| Q28 | A mobile tray keeps the app's top bar visible and covers the view under it; replaces round 7's "fills the whole view" (Q25), the rest of Q25 stands (no page, toolbar or search showing, ✕, no size switch) | ✅ |
| Q29 | One tray component draws every tray, the view inside it: console `components/TrayPanel.vue` (Stock & finder on every tab, History's order view; a right-hand drawer on a desktop), scanner app `ui/ops/TrayPanel.kt` (the Finder) | ✅ |
| Q30 | The scanner app gets Compose UI tests (Robolectric and Compose ui-test, run with the unit tests; dependencies accepted) | ✅ |

Consequences: the History and tray-fix branches are merged and released together (backend
2.1.0, console 0.5.0, scanner app 3.1.1). The scanner app's tray is no longer a popup: it is
drawn over the Finder's content, so the shell's top bar and footer stay; the scan field keeps
the focus under it.
