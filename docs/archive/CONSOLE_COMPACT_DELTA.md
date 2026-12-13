# Console compact layout and order fixes: decisions

> **Archived 2026-12-13.** Step 19 is built and accepted (IMPLEMENTATION_PLAN archive
> [2026-12-13](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md)); current behaviour is in
> [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) and [UX.md](../UX.md). A historical record, not
> maintained.


Decisions on [CONSOLE_COMPACT_SPEC.md](CONSOLE_COMPACT_SPEC.md), one round per maintainer reply.
Later rounds win over earlier ones; this file wins over the spec (delta > plan > spec).

## Round 1 (2026-12-12): 80 % scale, the phone too

The maintainer checked the spec's §3.1 probe on the operations monitor and answered Q1 and Q2.

| # | Decision | Status |
|---|---|---|
| Q1 | **80 % is the scale.** The console at 100 % browser zoom should look like today's console at 80 %: every size (text, controls, menu items, top bar, tab bar, padding, gaps) is today's × 0.8, through the size tokens of the spec's option A | ✅ |
| Q2 | **The phone changes too.** The phone layout looks like the desktop one and is just as roomy; it gets the same tokens, not a separate scale | ✅ |
| Q10 | The browser's own bars take part of the monitor's 900 px, so the page is shorter than the spec measured. The share the header stack takes is **about 50 % or more**, not the spec's 30 % / 52 % | ✅ (fact) |

Consequences:

- **Tokens = today × 0.8.** Text 14 → 11.2 px (small 12 → 9.6, group titles 13 → 10.4), medium
  controls 34 → 27 px, small 28 → 22 px, tiny 22 → 18 px, menu items 42 → 34 px, top bar 48 →
  38 px, tab bar 42 → 34 px, content padding 20 → 16 px (phone 12 → 10 px), page titles 16 →
  13 px. Text keeps its fraction (the zoom the maintainer approved renders 11.2 px); heights round
  to whole pixels. Values the pages set by hand move to the tokens first, so nothing is left at
  the old size.
- **Until it ships:** the operations monitor can keep the browser's zoom for the console at 80 %
  (remembered per site). Set it back to 100 % when the compact release is deployed, or
  everything shrinks twice.
- **The scale alone is not the whole fix.** At 80 % the Orders header stack is still 213 px
  without banners and 375 px with the Shopee IP banner and one alert, on a page of roughly
  780 px. The spec's option C (two-row Orders head, one-line banners, the page title in the top
  bar on desktop) stays in scope, and the acceptance targets are measured on the real page height
  (Q11), not on 900 px.
- **Acceptance (replaces the spec's proposal):** at the monitor's real page size (Q11), 100 %
  zoom: the Orders header stack (top bar to first row) ≤ 20 % of the page height without
  banners and ≤ 25 % with one; the console at 100 % is at least as dense as today's at 80 %
  everywhere; phone checked at 390 px with the same tokens; `docs/UX.md` §1.3 (frozen lists, both
  widths) still holds.
- **Phone touch targets** get smaller with the scale (a 34 px button becomes 27 px). Q12 asks
  whether that is acceptable.
- `docs/UX.md` §1.3 gets the density rule (tokens, one scale for both widths) with the build;
  the phone part of §1.3 (cards below 768 px) is unchanged.

### Open questions

| # | Question | Working default | Status | Needed |
|---|---|---|---|---|
| Q3 | TikTok Shop mark: black in light, white in dark? | Yes | ❓ | With task (a) |
| Q4 | Texts (spec §3.4): "not synced yet" as the first reason for an unmatched scan? | As proposed | ❓ | With task (a) |
| Q5 | *Sync orders*: A (refresh + "Orders synced") or B (endpoint with a result per marketplace)? | B | ❓ | Before planning task (a) |
| Q6 | Run the timestamp probe on the server once it exists? | Yes | ❓ | Before planning item 6 |
| Q7 | "Our order created" = ready-to-ship time from the marketplace times, first seen kept beside it? | Yes | ❓ | Before planning item 6 |
| Q8 | Console only, or the operator app's order cards too? | Console first | ❓ | Before planning item 6 |
| Q9 | Ship 2–5 as a small patch before the compact pass, after `fix/console-frozen-lists` is merged? | Yes | ❓ | Now |
| Q11 | The monitor's real page size: at 100 % zoom, in the browser's console (F12), `innerWidth + 'x' + innerHeight` | 1600×780 | ❓ | Before planning item 1 |
| Q12 | On a phone, may buttons and rows shrink with the scale, or keep a minimum tap height (for example 32 px)? | Same scale, checked on a real phone; a floor only if taps miss | ❓ | Before planning item 1 |

## Round 2 (2026-12-12): the rest answered

| # | Decision | Status |
|---|---|---|
| Q11 | The monitor's page is **1600×750** at 100 % zoom (measured 839×750 with the browser's developer tools open beside it, which took the width) | ✅ |
| Q3 | TikTok Shop mark: black in the light theme, white in the dark theme | ✅ |
| Q4 | The texts of spec §3.4 as proposed | ✅ |
| Q5 | *Sync orders*: option B, `POST /admin/orders/sync` with a result per marketplace, and a message that says what happened | ✅ |
| Q6 | The timestamp probe is run on the server once it exists | ✅ |
| Q7 | "Our order created" = the ready-to-ship time from the marketplace times, our first-seen time kept beside it. For now it only tells whether an order is still inside the day's operating hours or is carried over to the next day; first seen would do for that too, since an order after 21:00 is next-day work anyway | ✅ |
| Q8 | Console only; the operator app doesn't show it | ✅ |
| Q9 | Items 2–5 are built first, committed locally; everything (frozen lists, this spec, all of step 19) goes to `dev` as **one PR** | ✅ |
| Q12 | Phone: the same scale, checked on a real phone; a minimum tap height only if taps miss | ✅ |

Consequences:

- **Acceptance page size: 1600×750** (replaces round 1's "real page size"). Today the Orders
  header stack takes 266 / 750 = 35 % without banners and 469 / 750 = 63 % with the Shopee IP
  banner and one alert; at 80 % alone 28 % / 50 %. The targets stay ≤ 20 % / ≤ 25 %, so the
  header rework (spec option C) is needed.
- **Q7's use sets the precision needed:** minutes don't matter, the day does. Where the rule from
  the marketplace times is unsure for an order, `ready_at` falls back to first seen. The card shows
  the time; nothing is carried over automatically (Q13).
- **One branch, one PR:** `feat/console-compact`, off `fix/console-frozen-lists`, with the spec
  and delta commits; step 19's tasks land on it one by one, each on the maintainer's go-ahead.
- The backend changes (sync endpoint, order times) bump the backend to **1.1.0**; the console
  is already at 0.2.1 on this branch and moves to **0.3.0** with the compact pass (a visible
  change to every page).

### Open questions

| # | Question | Working default | Status | Needed |
|---|---|---|---|---|
| Q13 | Should the card or the list also *mark* carried-over orders (ready after the day's cut-off), and what is the cut-off? | No mark yet; the card shows the time only. Cut-off, if wanted later: the start of the sync's night pause (21:00) | ❓ | Before T19.3's card part |

## Round 3 (2026-12-12): a 17:00 cut-off mark, a size switch

| # | Decision | Status |
|---|---|---|
| Q13 | **Mark carried-over orders, cut-off 17:00** (business time). An order that became ready to ship at or after 17:00 is next-day work and carries a mark on its card | ✅ |
| Q14 | **The size is a setting**, like the theme switch: the account menu gets *Size* beside *Theme*, the default is 80 % (round 1's scale), kept per browser | ✅ |

Consequences:

- **The cut-off is the server's** (working default, Q15): a setting `ORDER_DAY_CUTOFF` (default
  `17:00`, business time, `BUSINESS_UTC_OFFSET`) and an `after_cutoff` flag computed from
  `ready_at` in the order payload, so the console and the setting never disagree about the
  timezone. An order without `ready_at` has no mark. The card shows a tag *After 17:00* (*Lewat
  17:00*) beside *Our order created*; the time in the tag follows the setting.
- **Tokens become a function of one factor.** T19.4 builds the `themeOverrides` and the CSS
  variables from the chosen size instead of fixed 80 % numbers; round 1's values are what 80 %
  produces. Choices (working default, Q16): 70 %, 80 % (default), 90 %, 100 % (today's sizes).
  Stored like the theme (`oc.console.size` in `localStorage`); a browser that never chose gets
  80 %. The acceptance of rounds 1–2 is checked at the default.
- The operations monitor's browser zoom goes back to 100 % once this ships (round 1).

### Open questions

| # | Question | Working default | Status | Needed |
|---|---|---|---|---|
| Q15 | The cut-off as a server setting (`ORDER_DAY_CUTOFF`) rather than fixed in the console? | Yes, default 17:00 | ❓ | Before T19.3's card part |
| Q16 | The size choices: 70 / 80 / 90 / 100 %? | Yes, 80 % default | ❓ | With T19.4 |

## Round 4 (2026-12-12): sizes named, cut-off on the server

| # | Decision | Status |
|---|---|---|
| Q15 | The cut-off is a server setting, `ORDER_DAY_CUTOFF`, default 17:00 (round 3's working default) | ✅ |
| Q16 | Three sizes: **Small (80 %)**, **Medium (90 %)**, **Large (100 %)**; the default is Small | ✅ |

Consequences: *Size* in the account menu lists Small, Medium and Large (*Kecil*, *Sedang*,
*Besar*); 70 % is gone, and a browser that stored it reads as Small. Large is the console's size
before step 19. No questions open.

## Round 5 (2026-12-12): T19.2 samples, ready time rule confirmed

The maintainer ran both probes on the server (12 Dec, evening). No buyer data in them.

**Shopee** (one order, prepaid with ShopeePay Balance, `READY_TO_SHIP`): `create_time` 17:29:48,
`pay_time` 17:29:59 (11 s later), `update_time` 18:43:46, `pickup_done_time` 0 (not picked up),
`ship_by_date` 14 Dec 08:45, `days_to_ship` 2, `cod` false. A prepaid order becomes ready to
ship when it is paid, so `pay_time` is the ready time. The shop takes no (or almost no) COD on
Shopee, so no COD sample: for a COD order the rule keeps `create_time` (a COD order is ready
when it is placed), unverified and rare. This order would carry the *After 17:00* mark.

The run also showed a probe bug: with `--times` the probe stopped asking for the sync's own
optional fields, so the answer failed `ShopeeResponse` validation (`parsed: false`; the raw body
was complete). Fixed: `--times` asks for the sync's fields too.

**TikTok Shop** (`--awaiting 5`, all `TIKTOK_SHOP`, all *Standard shipping*): four COD orders
with no `paid_time`, one prepaid with `paid_time` 33 s after `create_time`. On every order
`update_time` is 502–507 s after `paid_time` (prepaid) or `create_time` (COD): TikTok holds an
order for about 8½ minutes before it moves to `AWAITING_SHIPMENT`, and that move is the last
update. `rts_time` is not set yet (it comes when the order is shipped); `rts_sla_time` is the
deadline (16:00 on day 3 or 4). No Tokopedia order was in the sample; it is the same API and
the same statuses, so the same rule applies.

| # | Decision | Status |
|---|---|---|
| R5.1 | Shopee ready time: `pay_time`, else `create_time` (COD) | ✅ (prepaid sample) |
| R5.2 | TikTok Shop / Tokopedia ready time: the order's `update_time` when our sync first sees it in `AWAITING_SHIPMENT` (the hold ends with that update); if that is before `paid_time` (or `create_time` for COD), or the order is first seen later than that, `paid_time`, else `create_time` | ✅ |
| R5.3 | A Tokopedia sample when one comes in is welcome but doesn't block T19.3 | 📌 |

P-290 is kept with R5.2's wording for COD orders.

## Round 6 (2026-12-13): accepted, closed

The maintainer accepted step 19 (T19.3, T19.5, T19.6 and the later T19.7, the title bar with the
app switcher) on the operations monitor and a phone.

| # | Decision | Status |
|---|---|---|
| R6.1 | Step 19 accepted; spec and delta to the archive, step 19 closed (IMPLEMENTATION_PLAN archive 2026-12-13) | ✅ |
| R6.2 | T19.3's check against Seller Centre after the deploy stays open as a server check (TODO.md §3) | 📌 |
| R5.3 | A Tokopedia sample is still welcome; it blocks nothing | 📌 |

Open questions: none.
