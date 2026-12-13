# Console compact layout and order fixes: spec

> **Archived 2026-12-13.** Step 19 is built and accepted (IMPLEMENTATION_PLAN archive
> [2026-12-13](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md)); current behaviour is in
> [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) and [UX.md](../UX.md). A historical record, not
> maintained.


> **Decisions in [CONSOLE_COMPACT_DELTA.md](CONSOLE_COMPACT_DELTA.md), which wins over this file.**
> Round 1 (2026-12-12): the scale is 80 %, the phone changes too, and the real page is shorter
> than the 900 px measured here (header share about 50 % or more).

**For:** Claude Code and the maintainer. **Status:** spec (planning flow step 1): findings,
options and questions. No code changes. Decisions go to `CONSOLE_COMPACT_DELTA.md`.
**Checked against:** `dev` at `42b9b6f` (v1.0.0), plus the unmerged branch
`fix/console-frozen-lists` (`a5f8f8a`, frozen header/footer on every list page), which this
spec builds on. Measured in Firefox at 1600×900 (the operations monitor) and 1366×768, with a
mock API (fake data), on 2026-12-12.

The maintainer's request (2026-12-12), numbered as asked:

1. A compact layout, everything scaled (possibly text too): at 1600×900 the headers, the Orders
   tab most of all, look large next to the content. Baseline: the phone looks right; the
   operations monitor should look like it, only wider.
2. The sidebar doesn't scroll.
3. TikTok Shop mark in black.
4. Console texts that still say Tokopedia isn't integrated.
5. Does *Sync orders* also sync Tokopedia / TikTok Shop? Update its success message.
6. Can we tell when an order reached Shopee's *ready to ship* (or the other marketplace's
   equivalent), to show "our order created" on order cards?
7. The sidebar and top bar as one HTML file to experiment with. **Done:** §3.7.

---

## 1. Summary

| # | Finding | Recommendation | Size |
|---|---|---|---|
| 1 | Header stack before the first order row at 1600×900: **266 px (30 %)** without banners, **469 px (52 %)** with the Shopee IP banner and one marketplace alert. Naive UI defaults (14 px text, 34 px controls) and hand-set sizes (48 px top bar, 20 px padding, 3-row Orders head) | A density pass, not a rewrite: one set of size tokens (Naive `themeOverrides` + our own CSS variables), compact banners, the Orders head on two rows. Pick the scale on the real monitor first (Q1) | Large (console only) |
| 2 | The sidebar menu shrinks to the space above the version line and clips its last items; the sidebar itself never overflows, so it can't scroll | `flex-shrink: 0` on the menu (one line), with a test | Small |
| 3 | TikTok Shop mark is `#fe2c55` (pink-red, close to Shopee's `#ee4d2d`) | Black in the light theme; white in the dark theme, where black would vanish (Q3) | Small |
| 4 | Four messages (English and Indonesian) still say an unmatched scan is "most often a Tokopedia package (no integration yet)" | New wording, §3.4 (Q4) | Small |
| 5 | **No.** The console calls `GET /orders` without `refresh=true`: TikTok Shop / Tokopedia never syncs from the button, and Shopee may answer from its 2-minute cache. The message says "Synced with Shopee". `docs/UX.md` §3.4 claims the button syncs both | Call it with `refresh=true` now; better, an admin sync endpoint that reports each marketplace's outcome, so the message can say what happened (Q5) | Small / medium |
| 6 | We store no creation, payment or status-change time. Both APIs give timestamps; neither gives "entered ready-to-ship" directly | Store the marketplace times we get plus our own first-seen time, and derive `ready_at`; first check real samples (§3.6, Q6–Q8) | Medium (backend, migration, console) |
| 7 | — | `docs/mockups/console-shell.html` | Done |

A spec is warranted: 1 and 6 are design decisions; 2–5 are small and could ship first as a
patch (Q9).

---

## 2. What this touches

- **Console** (`frontend/admin-web`): `App.vue` (`NConfigProvider`, no `themeOverrides` today),
  `components/AppShell.vue` (top bar, sidebar), `ShopeeIpBanner.vue`, `orders/*` (Orders head,
  `PairedBoard`, `SyncActions`, `MarketplaceMark`, `OrderCard`), `stores/orders.ts` (`sync()`),
  `i18n/en.ts` + `id.ts`, and every page through the size tokens. `FrozenPage` (unmerged
  branch) carries the frozen-list layout the compact pass keeps.
- **Backend** (6, and 5 if the endpoint option is taken): `marketplace.orders` (new nullable
  columns), `shopee_service` (detail fields), `services/tiktok/mapping.py` + `queries/
  tiktok_orders.py`, order responses and frames (additive: KNOWN_LIMITATIONS #8),
  `scripts/shopee_order_probe.py`.
- **Not touched:** the operator app, unless Q8 says it shows the new time too.

---

## 3. Findings

### 3.1 Compact layout (1)

**Measured, Orders → Ongoing, 1600×900, current `dev`:**

| Part | Height | Note |
|---|---|---|
| Top bar | 48 | |
| Content padding | 20 | top; 20 again at the bottom |
| Shopee IP banner | 127 + 16 | only while Shopee refuses the IP; title, two lines of text, IP row |
| Marketplace alert (attention) | 48 + 12 | one per warning, devs only |
| Tab bar | 42 + 12 | |
| Paired head (`phead`) | **144** | three rows per column: title + *Sync orders*; search + type chips; couriers + toggle + counts. Right column: title, chip row, select-all row |
| Paired foot (`pfoot`) | 45 | counts + *Close all…* |
| **Before the first row** | **266** without banners, **469** with both | 30 % / 52 % of the screen |

With the banner, `dev`'s board (`calc(100vh − 140px)`) also pushed its foot to 1040–1085 px,
off a 900 px screen. `fix/console-frozen-lists` fixes that part (the board fills what is left);
the proportions stay.

**Why it looks large:** nothing sets sizes centrally. Naive's defaults are a comfortable
desktop density (14 px text, 22.4 px line, 34 px medium controls, 42 px menu items, 42 px tab
bar), and pages add their own px (16 px titles, 20 px padding, 12–16 px gaps). On a phone the
same sizes read as compact because each screen shows one column with fewer controls.

**Options:**

- **A. Size tokens (recommended).** One place for density: Naive `themeOverrides` (`common`:
  `fontSize`, `fontSizeSmall/Medium/Large`, `heightTiny/Small/Medium`, `borderRadius`; `Menu`
  `itemHeight`; `Tabs` tab padding; `DataTable` cell padding; `Tag` and `Button` sizes) plus our
  own CSS variables for what Naive doesn't own (top bar height, content padding, page title
  size, gaps). Every hand-set px in the pages moves to a variable. Text scales with it.
- **B. One zoom factor** (`zoom` on the app root). Fast and exact in proportion, but the floor
  map, `useFillHeight` and anything reading `getBoundingClientRect` see zoomed and unzoomed
  numbers mixed; popovers and teleported dialogs sit outside the root and don't zoom. Not
  recommended as the build; fine as a probe (below).
- **C. Rearrange the heavy headers** (with A, not instead of it): Orders head to two rows (title,
  *Sync orders*, search and chips on one line; couriers, toggle, counts on the next); banners as
  one-line strips with *Details* (Shopee IP 127 → about 36 px); the page title moves into the
  top bar on desktop as it already does on a phone; the tab bar at the token height.

**Finding the scale before building (recommended, costs nothing):** on the operations monitor,
set the browser's zoom for the console to 90 % and 80 % (Ctrl −; the browser remembers it per
site) and keep the one that looks right for a day. That number is the token scale (for example
80 % ≈ 12 px text, 28 px controls, 34 px menu items). The sandbox in §3.7 has a *Scale all*
slider for the shell.

**Acceptance targets (proposal):** at 1600×900 without banners, the Orders header stack (top
bar to first row) ≤ 20 % of the height; with one banner ≤ 25 %; a 1600-wide paired board shows
at least 8 collapsed order cards; phone unchanged, or scaled by the same tokens if Q2 says so;
every page still passes `docs/UX.md` §1.3 at both widths.

### 3.2 Sidebar doesn't scroll (2)

Verified at 1366×768: the sidebar's scroll container is 720 px tall and reports
`scrollHeight` 720, yet the last menu item ends at 792 px. Cause: `AppShell.vue` lays the
sidebar out as a flex column (`content-style="display: flex; flex-direction: column;
min-height: 100%"`) so the version line sits at the bottom; the menu is a flex item with
`overflow: hidden`, so it shrinks to the 677 px left above the version line and clips its
750 px of items. Nothing overflows, so nothing scrolls. At 1600×900 it just fits, which is why
it shows on smaller windows and with browser zoom.

Fix: `flex-shrink: 0` on the menu (the version line keeps `margin-top: auto`); the sidebar then
scrolls. The same applies to the phone drawer. Test: a short window (for example 500 px) where
the last item can be scrolled to.

### 3.3 TikTok Shop mark (3)

`MarketplaceMark.vue`: outlined tag, text and border in the marketplace colour, transparent
fill: Shopee `#ee4d2d`, Tokopedia `#03ac0e`, TikTok Shop `#fe2c55`. Pure black text is
unreadable in the dark theme (body `rgb(16,16,20)`). Recommendation: black (`#000`) in the
light theme and white (`#fff`) in the dark one, chosen from the resolved theme (TikTok's own
brand is black on white, white on black).

### 3.4 Tokopedia texts (4)

Tokopedia orders arrive through the TikTok Shop connection since v1.0.0. Still saying
otherwise:

| Key | English now | Proposed English | Proposed Indonesian |
|---|---|---|---|
| `paired.strayNote` | No ongoing order for this label. Most often a Tokopedia package (no integration yet); also a return, a typo, or an order already done. | No ongoing order for this label: not synced yet, a return, a typo, or an order already done. | Tidak ada pesanan berjalan untuk label ini: belum tersinkron, retur, salah ketik, atau pesanan yang sudah selesai. |
| `close.strays` | … with no ongoing order is included (most often a Tokopedia package). | … with no ongoing order is included. | … tanpa pesanan berjalan ikut ditutup. |
| `day.straysNote` | (most often a Tokopedia package) | removed (the line keeps its count) | dihapus |
| `history.scanLeft` | … It matched no order, most often a Tokopedia package. | … It matched no order. | … Tidak cocok dengan pesanan mana pun. |

Comments saying the same (`lib/orders.ts:153`, `lib/history.ts:31`) change with them. Still
correct and kept: `attention.warning.tiktok_not_connected` ("no Tokopedia or TikTok Shop
orders arrive"), `attention.warning.no_tokopedia_orders`, `devImport.issue.unknown_marketplace`,
and the *Reset sync state* texts, which really are Shopee-only (`POST
/shopee/reset-cache-state`).

### 3.5 *Sync orders* (5)

- `stores/orders.ts` `sync()` calls `GET /orders` with **no `refresh`**.
- `routers/orders.py`: only `refresh=true` runs `tiktok_sync.sync_from_button()` (skipped when
  `TIKTOK_SYNC` is off, or a run finished in the last 30 s; never raises) and invalidates
  Shopee's 2-minute cache. Without it, Shopee answers from the database if it synced in the last
  120 s (SYSTEM_REFERENCE §7.1 step 1).
- So the console button never syncs TikTok Shop / Tokopedia, and often doesn't reach Shopee
  either. The operator app sends `refresh=true` (`/v2/orders?refresh=true`). `docs/UX.md` §3.4
  says the button syncs both: the doc describes the intent, not the code.
- The message `orders.sync.done` is "Synced with Shopee" / its Indonesian; the response is only
  the order list, so the console can't tell what each marketplace did. A TikTok failure is only
  logged; a Shopee failure is a 502/503 and shows `orders.sync.failed`.

**Options:**

- **A.** Send `refresh=true` and say "Orders synced" ("Pesanan tersinkron"). One line plus a
  text; honest only in general (a skipped or failed TikTok run still says synced).
- **B (recommended).** A console endpoint, `POST /admin/orders/sync`, that runs the TikTok
  sync (same 30 s guard) then Shopee with `refresh`, and answers per marketplace: `{shopee:
  "ok" | "failed", tiktok: "ok" | "recent" | "off" | "failed", orders: n}`. The message then
  says what happened: "Synced Shopee and TikTok Shop / Tokopedia", "Synced Shopee; TikTok Shop
  synced 20 s ago", "Synced Shopee; TikTok Shop / Tokopedia failed, see the log". Additive, admin
  only; v1 and v2 untouched.

### 3.6 "Our order created": when an order became ready to ship (6)

The wanted time: when the order reached Shopee's `READY_TO_SHIP` or its equivalent, TikTok
Shop / Tokopedia's `AWAITING_SHIPMENT` (the mapping in `tiktok/mapping.py` already treats them
as equal).

**What we store today:** nothing usable. `marketplace.orders` keeps `ship_by` (a deadline) and
`done_at`; no created, paid, first-seen or status-change time. The TikTok mapper reads
`create_time` but only uses it for the "no Tokopedia orders" alert, and does not store it.

**What the marketplaces give:**

- **TikTok Shop** (`docs/external/tiktok-shop/get-order-detail.md`, verified): `create_time`,
  `paid_time`, `update_time` ("time of order status changes"), `rts_time` (when the *seller*
  submitted for shipment: Shopee's `PROCESSED`, too late), `collection_time`, `cancel_time`, and
  deadlines. No "entered `AWAITING_SHIPMENT`" field. `UNPAID` and `ON_HOLD` orders are skipped
  by our sync (`SKIPPED_STATUSES`), so the first time we store one it is already
  `AWAITING_SHIPMENT` or later. Webhook 1 (order status change, in `docs/external/`) would give
  the exact moment; we don't receive webhooks today.
- **Shopee** (`get_order_detail`; no Shopee docs in the repo, **to verify on samples**):
  `create_time` and `update_time` always, `pay_time` as an optional field we don't request
  today (we ask for `recipient_address,note,item_list,split_up,shipping_carrier,package_list`).
  A prepaid order becomes `READY_TO_SHIP` when paid; a COD order is ready to ship from
  creation. Shopee's order push (status change) would be exact; not used.

**Approaches:**

| | How | Good | Bad |
|---|---|---|---|
| A. First seen | Our clock when a sync first stores the order in a processable status | No API change; same for both | Late by up to the sync interval (5 min for both); **nightly pause 21:00–06:00**: an evening order reads 06:00. No backfill |
| B. Marketplace times (recommended) | Shopee: `pay_time`, else `create_time` (COD). TikTok: `update_time` the first time we see `AWAITING_SHIPMENT` (if not before `paid_time`), else `paid_time` | Correct overnight; open orders backfill on the next sync | Rules to confirm on real samples; TikTok `update_time` may also move for non-status edits (hence "first time we see it") |
| C. Webhooks / push | Receive the status-change events | Exact | Public endpoint, signatures, retries, a new moving part; later if B is not good enough |

**Recommendation:** B, and record A beside it. Columns on `marketplace.orders`, all nullable:
`marketplace_created_at`, `paid_at`, `ready_at` (the derived "our order created"),
`first_seen_at`. `ready_at` is set once and never moved back by a later sync. Open orders get
B's values on the next sync; finished orders stay empty. The card shows *Our order created
14:05* (date when not today) next to ship-by; empty shows nothing.

**Before deciding, samples (Q6):** the probe prints only number and status. Step 1 of the plan
would add a `--times` flag to `scripts/shopee_order_probe.py` (read-only, prints
`order_status`, `create_time`, `update_time`, `pay_time`, `cod`; no buyer data) and the same
for one TikTok order. The maintainer runs it on the server for one prepaid and one COD Shopee
order and one Tokopedia / TikTok order seen moving to *awaiting shipment*, and compares with
what Seller Centre shows.

### 3.7 Shell sandbox (7)

`docs/mockups/console-shell.html`: one file, no build. The top bar (title, login-request
button, live tag, account menu) and the sidebar (groups, items, active item, version line) with
the sizes and colours measured from the console, light and dark; pages with tabs (Orders,
Stock & finder) show their tab bar; content is placeholder text; below 768 px the sidebar is
the ☰ drawer. A *Tweak* panel changes text size, top bar, sidebar width, menu item height,
gaps, padding and tab bar (or all at once with *Scale all*) and prints the values as CSS to copy
back here. Its sidebar scrolls (§3.2's fix).

---

## 4. Questions

| # | Question | Recommendation | Needed |
|---|---|---|---|
| Q1 | Which scale looks right on the monitor (browser zoom 90 % or 80 %, or sandbox values)? | Try 80 % for a day; that sets the tokens | Before planning 1 |
| Q2 | Does the phone change too, or only ≥ 768 px? | Same tokens on both, phone at today's scale (factor 1) unless it also looks large | Before planning 1 |
| Q3 | TikTok Shop mark: black in light, white in dark? | Yes | With 3 |
| Q4 | Texts in §3.4: is "not synced yet" the right first reason for an unmatched scan now? | Yes, as proposed | With 4 |
| Q5 | *Sync orders*: A (refresh + "Orders synced") or B (endpoint with per-marketplace result)? | B; or A now and B with the compact pass | With 5 |
| Q6 | Run the timestamp probe (§3.6) on the server once it exists? | Yes, before choosing the rule | Before planning 6 |
| Q7 | "Our order created" = ready-to-ship time by approach B, with first seen kept beside it? | Yes | Before planning 6 |
| Q8 | Console only, or the operator app's order cards too? | Console first; the field is additive, the app can follow | Before planning 6 |
| Q9 | Ship 2–5 as a small patch before the compact pass? | Yes, after `fix/console-frozen-lists` is merged | Now |

## 5. Next

After the answers: `CONSOLE_COMPACT_DELTA.md` round 1, then a plan step (next id 19) with tasks
roughly: (a) sidebar, TikTok mark, texts, sync (2–5); (b) timestamp probe; (c) order times
backend + card; (d) size tokens and shell; (e) Orders head and banners; (f) the other pages at
the new density, each checked at 1600×900 and 390 px.
