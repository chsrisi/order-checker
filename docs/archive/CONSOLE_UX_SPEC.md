# Console UX follow-ups: worker colours and order jump (spec)

> **Archived 2026-12-06**: step 15 closed (CONSOLE_UX_DELTA round 2), released in v0.9.0. A
> historical record, not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md)
> and [V2_UX.md](../V2_UX.md) §2.5, §2.12.

Status: **decided** (CONSOLE_UX_DELTA round 1, 2026-12-05); planned as step 15. Checked against `dev` at `d533752`.
Answers go into a `CONSOLE_UX_DELTA.md` round; after that, a plan step (step 15) in
`docs/IMPLEMENTATION_PLAN.md`.

Two features, both in the admin console (`frontend/admin-web`):

- **WC** worker colours: every worker gets a colour, and the order card shows who claimed it
  as a colour line (TODO.md §5).
- **OJ** order jump: clicking an order number on the Tasks page opens Orders → Ongoing,
  scrolls to that order and highlights it, instead of only opening the Orders page.

Neither needs a backend change, an API change or a migration. The operator client contract is
not touched.

---

## 1. Current behaviour (verified in the code)

### Where a worker name is shown today

| Place | Code | Shows |
|---|---|---|
| Ongoing order card | `components/orders/OrderCard.vue:68` | `owner_user`, or *Unclaimed*; unclaimed cards get `.card.unclaimed` (grey background, `:106`) |
| Outbound scan row | `components/orders/ScanRow.vue:40` | the scan's `owner_user` |
| History day group | `components/orders/DayGroup.vue:85,93,107` | order owner and scan owner, as search-highlighted text |
| Tasks page | `views/TasksView.vue` | one section per worker (header), with tasks and claimed orders |
| Workers page | `views/WorkersView.vue:145,179` | the username |
| Android app | `frontend/client/lib/models.dart` (`ownerUser`) | an operator sees only their own orders (HTTP order scoping, A-9), so other workers' names barely appear |

A worker is identified by `username` only (no display name, no stored colour). The card border
is `1px solid var(--n-border-color)` with `border-radius: 6px` (`OrderCard.vue:101-104`). The
console has a light and a dark theme (`lib/theme.ts`, Naive UI `darkTheme`).

### How the Tasks page links to an order

- Desktop: the *Order* column renders `<a class="link" onClick="router.push('/orders')">`
  (`views/TasksView.vue:115`). The order number is **not passed**, so the link only opens the
  Orders page on its last tab.
- Mobile: the claimed-order cards (`TasksView.vue:160-163`) have **no link at all**.
- The rows come from `GET /admin/order-tasks` (`backend/src/routers/admin_tasks.py:162`,
  `task_service.order_tasks`): claimed, active orders that are not *Picked* yet. Such an order
  is normally on the Ongoing board, but it can be hidden there.

### What can hide an order on Ongoing

`stores/ordersBoard.ts` holds the board state, shared by the three layouts (paired, split,
mobile):

- **filters** (`matchesFilter`, `lib/orders.ts:231`): category (instant/regular), courier,
  *hide done*, the search box, and the scan tag;
- **collapsed status groups** (`collapsed`, `toggleGroup`);
- **collapsed cards**: packed and hand-ticked orders start collapsed (`isOpen`, `:86`);
- **tab**: on mobile, Ongoing and Outbound are separate tabs; History is its own tab.

The one deep link Orders has today is `?find=<order or label>`: it switches to **History** with
that search (`views/OrdersView.vue:24-33`, used by Stock & finder and the Changes tab).

No order card has a DOM id or a `data-sn` attribute to scroll to.

---

## 2. WC: worker colours

### Proposal

- **Colour from the username, nothing stored.** `lib/workerColor.ts`:
  `workerColor(username, theme) → { line, soft }`. A stable string hash (FNV-1a) picks one of
  a fixed palette. The same worker gets the same colour on every page, browser and admin.
- **Palette: 12 colours, light and dark variants**, chosen to differ in lightness as well as
  hue and to stay clear of the status colours the console already uses (error red, warning
  amber, success green on tags). Each passes 3:1 against the card background (a non-text
  graphic, WCAG 1.4.11).
- **Order card:** a 4 px line on the left edge in the owner's colour (`box-shadow: inset 4px 0`
  so the layout does not shift). Unclaimed cards keep the grey background and get no line.
  The owner name stays as text next to a small dot in the same colour: the colour is a quick
  cue, the name stays the source of truth (colour-blind users, collisions).
- **Elsewhere, the same colour as a dot before the name:** Tasks section headers, Outbound scan
  rows, Workers list. History: the dot only, no line (rows are dense and searched).
- **Android app: no change** (operators see only their own orders).

### Collisions

With 12 colours, two of 5 workers share a colour with about 62% probability; with 8 workers,
about 95%. A pure hash cannot avoid that. Options, cheapest first:

1. **Accept it**: the name is always shown next to the colour. Cheap, stateless.
2. **Hash with a deterministic tie-break over the current worker list**: sort workers by
   username, give each the hashed colour, and move a later collision to the next free colour.
   No storage, no collisions while there are ≤12 workers, but **a worker's colour can change
   when a worker is added or deleted**.
3. **Stored colour per worker** (a column, picked on create, editable on Workers). Stable and
   collision-free, but a migration, an API change and a picker.

**Recommendation: 2.** The console already loads the worker list (`stores/workers.ts`). A
colour that shifts only when the worker list changes is acceptable; a store-and-pick UI is not
worth a migration yet. If operators want to choose colours later, option 3 can take over with
option 2 as its default.

### Questions

| Ref | Question | Recommendation |
|---|---|---|
| WC1 | Collision handling (above) | **2**: hash plus tie-break over the worker list |
| WC2 | Palette size | **12**, light and dark variants; more colours blur together |
| WC3 | Where the colour appears | Card line plus a dot by the name on Orders, Tasks, Outbound, Workers; History a dot only |
| WC4 | Unclaimed cards | No line, keep the grey background |
| WC5 | Android app | No change |
| WC6 | An owner not in the worker list (deleted worker, old rows in History) | Plain hash, no tie-break |

---

## 3. OJ: order jump from Tasks

### Proposal

- **Link:** `/orders?sn=<order_sn>` (new query parameter; `find` keeps its History meaning).
  Desktop: the *Order* cell. Mobile: the whole claimed-order card becomes a link (today it has
  none).
- **On arrival** (`OrdersView` watches `route.query.sn`, like `find`):
  1. Switch to **Ongoing** (on mobile, the Orders tab).
  2. If the order is in the loaded orders but **hidden**, make it visible: clear the filters
     that hide it (a toast says *Filters cleared to show 260101ABC*), open its status group,
     and open the card if it starts collapsed.
  3. **Scroll** it into view (`scrollIntoView({ block: 'center', behavior: 'smooth' })`), in
     every layout: the card in split and mobile, the paired row (card + its scans) in paired.
     Cards get `data-sn` for this.
  4. **Highlight**: an outline in the primary colour that fades out over about 2 s (the same
     treatment for paired rows). Respect `prefers-reduced-motion` (no smooth scroll, no fade).
  5. Remove `sn` from the URL (`router.replace`) so a reload or a later live update does not
     jump again.
- **Not found** on Ongoing (picked meanwhile, closed, or not loaded yet): wait for the first
  orders load; if it is still not there, fall back to History with that search (today's `find`
  behaviour) and a short message *Not ongoing any more, showing it in History*.
- **Other links that could use it later:** the Dashboard and the Changes tab's order links
  open History today; they stay as they are unless asked (OJ4).

### Questions

| Ref | Question | Recommendation |
|---|---|---|
| OJ1 | Clear the filters that hide the order, or show it despite them? | **Clear them, with a toast**: one rule, and the board then shows what it says it shows |
| OJ2 | Highlight style and length | Primary-colour outline, fades over ~2 s |
| OJ3 | Order not on Ongoing | Fall back to History with that search, plus a message |
| OJ4 | Use the same jump from other order links (Dashboard, Changes tab)? | **No, not now**: those point to finished orders, History is right |
| OJ5 | Mobile Tasks cards | Make the whole card a link |

---

## 4. Tests and docs (for the plan)

- Unit (vitest): `workerColor` is stable, uses only palette entries, and the tie-break gives
  distinct colours for ≤12 workers; `OrdersView` with `?sn=` switches tab, clears hiding
  filters, opens the group and card, calls `scrollIntoView`, and drops the query; the History
  fallback; the Tasks link carries the order number on desktop and mobile.
- Docs: `docs/V2_UX.md` §2.12 (Tasks) and the Orders section, `docs/SYSTEM_REFERENCE.md` (the
  `?sn=` deep link), `TODO.md` §5.
