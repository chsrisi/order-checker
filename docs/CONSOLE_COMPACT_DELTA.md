# Console compact layout and order fixes: decisions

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
