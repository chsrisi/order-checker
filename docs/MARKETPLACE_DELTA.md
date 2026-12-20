# Marketplace integration: decision delta

Decisions on [MARKETPLACE_REVIEW.md](archive/MARKETPLACE_REVIEW.md) and
[MARKETPLACE_SANDBOX_SPEC.md](archive/MARKETPLACE_SANDBOX_SPEC.md) §7. Evidence: "F" numbers are in
[MARKETPLACE_SANDBOX_FINDINGS.md](MARKETPLACE_SANDBOX_FINDINGS.md). Code checked on the branch
`docs/marketplace-sandbox-session`, with `dev` merged on 2026-12-11. One dated round per
maintainer reply; later rounds win; this file wins over the review and the spec.

✅ decided · ⚠️ revisit · ❓ open, with its working default · 📌 kept

## Round 1 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| D1 | **Tokopedia is the main focus** of the integration; TikTok Shop comes along with it | ✅ |
| D2 | Anything of Tokopedia's that falls into the unknown must be **logged loudly**, never skipped silently | ✅ |
| D3 | Split orders are deferred: operations never split, on either seller console (F25) | 📌 |
| D4 | Unpaid orders, bundles and Tokopedia orders can't be made in the sandbox: treated as unknown (F28) | ✅ |
| MQ6 | Partner Center registration: done, the developer approval is in (V2_DELTA Delta 18) | ✅ |

### Consequences

**"Loudly" (D2), as a requirement for the plan.** A line in a log file isn't loud: nobody at the
warehouse reads it. Proposed behaviour (LQ1 below):

| Case | What the sync does | Who sees it |
|---|---|---|
| Tokopedia order, all fields understood | Handles it normally. The first one ever is also logged at `WARNING` | Log |
| Unfamiliar `commerce_platform`, rest understood | **Still handles it**: skipping would lose exactly the orders that matter | Console banner + `ERROR` log |
| Unfamiliar status, a bundle or SKU we can't resolve, a missing required field | Keeps the order in a "needs attention" list; not pickable, never auto-closed; the other orders carry on | Console banner with a count, until resolved + `ERROR` log |
| `ON_HOLD`, `UNPAID` | Skips it quietly: expected, nothing to ship yet (F27) | – |
| **No Tokopedia order at all** for a set time while the sync is healthy | Nothing to handle | Console banner. Without this, the worst failure (Tokopedia never arriving) makes no noise |

Logs carry the order id and the reason, never buyer data. The stray-scan list should say when a
stray matches a "needs attention" order.

The sandbox tool does its part now: it prints `!!! UNKNOWN` on stderr for these cases.

**Corrections to earlier statements.**

- TikTok's docs do list `TOKOPEDIA` (and `TIKTOK_SHOP_APP`, both SEA only) as
  `commerce_platform` values ([Get Order List](external/tiktok-shop/get-order-list.md)). The
  value is documented; what else differs on a Tokopedia order is not.
- F20 called the `^\d{6}` scan rule a blocker. It only lets a scan through to the server, which
  looks up the exact order (`OpsController.kt` `claim`). Today a TikTok id costs a useless Shopee
  sync and ends in "not found"; it can't claim a wrong order. What truly blocks scanning is not
  knowing what the Tokopedia label's barcode holds.
- Review F4 is answered: a pick without an order **does** deduct stock
  (`create_pick_item_entry` → `deduct_for_pick`). If operators pick Tokopedia items loose today,
  those already deduct, so the cutover must not count them twice.

### Open questions

| Ref | Question | Recommendation (working default) | When | Status |
|---|---|---|---|---|
| MQ7 | **New.** Connect the real shop read-only, before building, to see real Tokopedia orders? | **Yes, this is the next step.** Only real orders can settle D4, and Tokopedia is the focus. Run the probe on a trusted machine, share field shapes only. First check in Partner Center whether the app may be authorized by a real shop yet (F3) | before planning | ❓ |
| MQ8 | **New.** Can you photograph one real Tokopedia label (buyer data and digits masked), and note what its barcodes scan as? | Yes: it decides claiming, outbound matching and the barcode rules. A Tokopedia label and a TikTok Shop label may differ | before planning | ❓ |
| LQ1 | Is the "loudly" table right, and how long without a Tokopedia order is suspicious? | As above; 2 operating days | before planning | ❓ |
| MQ1 | Can v1 clients stay Shopee-only? | Yes. v1 retires with the v3 release (Delta 18), the same release as this | before planning | ❓ |
| MQ2 | Migrate `shopee.orders` and `pick_item_entries` to a marketplace-neutral key (review F1a)? | Yes, in stages: add and fill the new columns, switch the code, drop the old ones in a later release. Dropping needs your approval then | before planning | ❓ |
| MQ3 | Do Tokopedia / TikTok orders deduct stock through picking, like Shopee's? | Yes, same rules; plan the cutover for loose picks (above) | before planning | ❓ |
| MQ4 | Barcode rules as configuration first? | Keep "first" (Delta 13), but decide its size after MQ8: a small rule may be enough | before planning | ❓ |
| MQ5 / SQ3 | Polling or webhooks? | Polling by `update_time` (F9). Alarm ourselves before the refresh token's fixed ~90-day end (F17). No webhooks at first | before planning | ❓ |
| SQ1 | Keep the sandbox tool? | Yes, as the reference for the adapter; delete `out/` when the sessions end | later | ❓ |
| SQ2 | Drop the order-detail step? | Yes: search returned the same data (F21) | before planning | ❓ |
| SQ4 | Where do the findings go? | Here; label facts into the barcode-rules spec; archive at the close | later | ❓ |
| SQ5 | First token pair by a manual script? | Yes, then the server refreshes | before planning | ❓ |
| SQ6 | Where does the tracking number come from? | From the order itself; it's there at `AWAITING_COLLECTION` (findings §4) | before planning | ❓ |
| – | Still in v3 (Delta 17)? | Yes, with the Shopee sync refactor | before planning | ❓ |

## Round 2 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| MQ7 | The maintainer is checking whether the app can be authorized by the real shop | ❓ check ongoing |
| MQ8 | The label photo and scan wait for another device day | ❓ waiting |
| LQ1 | The "loudly" table and the 2 operating days are accepted, but **everything it shows in the console is for the `dev` role only**, so the admin view isn't cluttered with things that aren't operations | ✅ |

### Consequences

- The banners, the "needs attention" list and the stray-scan hint of Round 1 sit behind a
  dev-only permission (`backend/src/permissions.py`), checked by the server and not only hidden
  in the console.
- An admin therefore isn't told that an order is stuck in "needs attention": the dev has to pass
  it on, before the order's shipping deadline.
- The `ERROR` / `WARNING` log lines need no change: the log viewer is dev-only already.

### Open questions

Every other Round 1 question (MQ1–MQ5, SQ1–SQ6, "still v3?") stays ❓ with its working default.
Planning waits for MQ7, MQ8 and the ones marked "before planning".

## Round 3 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| MQ7 | Go-ahead to build the read-only real-shop mode of the sandbox tool | ✅ built, not run |
| MQ7 | Whether the real shop can authorize the app | ❓ check ongoing |

### Consequences

- `tools/marketplace-sandbox/real_shop.py` is that mode (steps in the tool's README). The
  maintainer runs it; only its masked output is shared.
- It needs only `seller.order.info` and `seller.authorization.info`, and stops if the shop grants
  more. The app also has `seller.fulfillment.basic` and `seller.logistics` today: remove both in
  Partner Center before the run.
- Tokens stay in memory, so each run needs a new authorization.

## Round 4 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| MQ7 | The app is published and authorized, so the real-shop run can go ahead | ✅ run pending |
| MQ7 | `seller.fulfillment.basic` and `seller.logistics` can't be removed from a published app | 📌 |

### Consequences

- `real_shop.py` accepts those two scopes and still stops at any other (changes Round 3). What
  keeps the run read-only is the script's own list of two allowed calls, not TikTok's permissions.

## Round 5 (2026-12-11): the real-shop run

### Received

| Ref | Result | Status |
|---|---|---|
| MQ7 | The maintainer ran `real_shop.py` over 30 days of real orders: findings F29–F34 | ✅ done |
| D4 | Tokopedia orders are no longer unknown; unpaid and bundle orders still are | ✅ |
| SQ6 | The tracking number comes from the order itself: no shipped order lacked one | ✅ |

### Consequences

- **One shop connection and one adapter** serve Tokopedia and TikTok Shop.
- The sandbox tool no longer calls an ordinary Tokopedia order unknown. The "loudly" rules (LQ1)
  stand for everything else.
- The two-day "no Tokopedia orders" alarm fits: they arrive daily at today's rate.
- An order without a deadline (F33) can't be stored as `ship_by` is today. Skip it when it's
  cancelled; otherwise it goes to "needs attention".

### Open questions

| Ref | Question | Recommendation (working default) | When | Status |
|---|---|---|---|---|
| MQ9 | **New.** How do we resolve the 37% of lines without a SKU (F30)? | Fill them in Seller Center, and keep a mapping by `sku_id` (as the marketplace BOM does) for listings made of several items. First count how many listings it is | before planning | ❓ |
| MQ10 | **New.** How fresh must same-day and instant orders be (F31)? | Poll every 5 minutes, as the Shopee sync does, plus the sync button; shorter if operators need it | before planning | ❓ |
| MQ11 | **New.** Are combined parcels normal in operations (F34)? | Support them: one scan claims every order in the parcel | before planning | ❓ |
| MQ8 | The label photo | Still needed. Ideally one per courier, J&T Cargo first: its tracking number looks like an order id | next device day | ❓ |

The other open questions of Round 1 stand.

## Round 6 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| MQ9 | Not checked in depth. Listings, BOMs and item rows need cleaning up either way: propose an ideal data form | ⚠️ proposed |
| MQ10 | Syncing every 5 minutes is fine | ✅ |
| MQ11 | Combined and split orders aren't normal and are largely unchecked; operations most likely pack each order as one and ship it. The marketplace's mark may mean as little as Shopee's `split_up` | ✅ |
| – | Make the same analysis for Shopee: every id, the SN, tracking number formats | ✅ built, not run |

### Consequences

- The data form is proposed in [CATALOG_DATA_DISCUSSION.md](CATALOG_DATA_DISCUSSION.md) (CD1–CD4).
- **No combined or split handling**: each order is one parcel, whatever `split_or_combine_tag`
  says (this drops the MQ11 recommendation of Round 5). The sync logs a tagged order, dev only, so
  it can be checked when one turns up. Combined orders may share a tracking number: a scan of it
  must not close one order silently, so the matching has to allow several.
- `backend/scripts/shopee_format_report.py` is the Shopee analysis (OPERATIONS). It also looks at
  **outbound scans that match no Shopee order**, which are probably Tokopedia labels and may
  answer much of MQ8, and at the state of the item and BOM data.

### Open questions

CD1–CD4; MQ8 (after the report); MQ1–MQ4, SQ1–SQ5 and "still v3?" as before.

## Round 7 (2026-12-11): the Shopee report

### Received

| Ref | Result | Status |
|---|---|---|
| – | The maintainer ran `shopee_format_report.py` on the server: findings F35–F40 | ✅ |
| MQ11 | Confirmed: `split_up` never meant a real split (F38) | ✅ |
| MQ8 | Half answered: outbound scans are plain tracking numbers (F36). Left: can an operator **claim** from a Tokopedia label, that is, does it carry the order number as a barcode? | ⚠️ |

### Recommendations changed

- **MQ4: no configurable barcode rules first.** A small fixed rule is enough: 14 characters
  starting with a date is a Shopee order, 18 digits a TikTok Shop / Tokopedia order, anything
  else is looked up as a tracking number in both. `ORDER_SN_SHAPE` and the app's `^\d{6}` then
  stop sending tracking numbers to Shopee.
- **MQ9: no new tables.** The data is cleaner than assumed, and TikTok's ids can't clash with
  Shopee's, so the listing BOM tables we have can hold both
  ([CATALOG_DATA_DISCUSSION.md](CATALOG_DATA_DISCUSSION.md) revision 2).
- **MQ3:** the cutover for loose picks matters little while only 55 items have stock.

### Open questions

| Ref | Question | Recommendation (working default) | When | Status |
|---|---|---|---|---|
| MQ12 | **New.** Do instant and same-day parcels skip the outbound scan on purpose (F37)? | Keep it: the marketplace's status closes them | before planning | ❓ |
| MQ13 | **New.** Should the sync respect partly cancelled lines (F40)? | Yes, with the Shopee sync refactor; first check whether it ever happens | later | ❓ |
| MQ9 | How many TikTok Shop / Tokopedia listings lack a SKU? | Run `real_shop.py` once more: it counts them now | before planning | ❓ |

CD1–CD3 (revision 2), MQ1–MQ4, SQ1–SQ5 and "still v3?" stand.

## Round 8 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| MQ12 | Instant and same-day parcels should be scanned at outbound, but in practice aren't. Outbound exists to find parcels that went missing after a closing day's drop-off at the courier. A missing instant parcel is noticed at once, when the rider asks for it; a missing regular one used to show only as a hanging order in the marketplace's console | ✅ |
| CD1, CD2 | The simpler data form (revision 2), with the Excel workbook as the master | ✅ |
| CD3 | Admins see unmapped listings. The dev-only rule (LQ1) is only there to keep clutter out of the admin view | ✅ |
| MQ9 | Second `real_shop.py` run: 12 TikTok Shop and 22 Tokopedia listings sold in 30 days have no SKU (one listing may be in both counts). 6 and 5 of them make 80% of the units without a SKU. Leaving out cancelled orders, 44% of TikTok Shop's and 20% of Tokopedia's orders have at least one | ✅ counted |

### Consequences

- **Outbound's job is finding missing regular parcels.** For Tokopedia that is mainly J&T
  Express and J&T Cargo, whose labels are scanned already (F36). An unscanned instant or
  same-day order is normal and must not be reported as missing; scanning one still works.
- **The console can't recognise Tokopedia's instant orders yet**: `isInstant`
  (`frontend/admin-web/src/lib/orders.ts`) reads the courier name, which on TikTok is only
  "Gojek" or "Anteraja". The delivery option says it instead ("Instant", "Same day economy",
  "Same-day delivery", "Same Day 8 hours"; the hyphen doesn't match today's rule either). The
  plan stores the delivery option and reads the category from it.
- **The clean-up is small**: at most 34 listings, the worst 11 first. Set the seller SKU in
  Seller Center, or add a listing BOM for a set.

### Open questions

| Ref | Question | Recommendation (working default) | When | Status |
|---|---|---|---|---|
| LQ2 | **New.** Should admins also see orders that "need attention" (LQ1)? CD3's reason fits them too: such an order won't ship until somebody acts | Yes: the list for admins, the technical banners and logs for dev only | before planning | ❓ |

MQ8 (claiming from a Tokopedia label) waits for device day and doesn't block planning: the plan
can keep claiming as its own task. MQ1–MQ4, SQ1–SQ5 and "still v3?" keep their working defaults.

## Round 9 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| LQ2 | Admins also see orders that need attention; technical warnings stay dev-only | ✅ |
| – | Go-ahead to write the plan with the working defaults of Round 8 | ✅ |

### Consequences

- The plan is step 18 of [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) (P-271 to P-284,
  T18.1–T18.11). No code until a go-ahead, task by task.
- **MQ2 turned out smaller than its default**: order ids can't clash (F35), so the orders share
  the existing tables, with added columns and nothing migrated or dropped (P-271).
- **The Shopee sync refactor is left out of it** (P-284): still v3, but nothing depends on it.
- Planning found a trap: an open TikTok order in the shared table would be sent to Shopee by
  today's sync, and might fail a whole request. T18.1 closes it first.

## Round 10 (2026-12-11)

### Decisions received

| Ref | Decision | Status |
|---|---|---|
| MQ2 | v3 is a major backend version: migrations and renaming are accepted. The renames proposed (P-271), without `order_sn` | ✅ |
| – | Ids issued by somebody else are strings, our own row numbers ints (P-285) | ✅ |
| – | `source` (the connection) and `platform` (where the buyer ordered) as two fields (P-286) | ✅ |
| CD4 | Drop `warehouse.shopee_items` | ✅ |
| MQ1 | Operations left v1 two weeks ago and use only v2. **v1 is officially removed and cleaned up after the v3 release** (was: with it) | ✅ |

### Consequences

- Step 18 is rewritten (13 tasks): the rename comes first and changes no behaviour. This replaces
  Round 9's "nothing migrated or dropped".
- Because v1 goes after v3, the old API names keep working in v3 beside the new ones, and no app
  has to be updated at the moment of release. The clean-up removes them.
- CATALOG_DATA_DISCUSSION revision 2 still stands; its key becomes `(source, listing_id)`, text.

## Round 11 (2026-12-19): what the shipping labels carry (MQ8, partly)

### Facts received (maintainer)

Shipping labels use only **QR and Code 128**:

| Label | Codes | What they hold |
|---|---|---|
| Shopee instant / same day | QR + Code 128 | both the order SN |
| Shopee regular | QR + two Code 128 | one Code 128 the SN; the other Code 128 and the QR the courier's tracking number |
| TikTok Shop / Tokopedia regular | QR + Code 128 | both the **courier's tracking number**; no order id at all |
| TikTok Shop / Tokopedia instant / same day | unknown | |

### Decisions

| Ref | Decision | Status |
|---|---|---|
| MQ8 | Regular labels: answered above. Instant / same-day TikTok Shop and Tokopedia labels stay open (device day 3) | ⚠️ |
| T18.11 | Built now ("fixed in this session"): a claim also accepts a stored package's tracking number and answers the order it claimed; the app drops its YYMMDD check | ✅ |

### Consequences

- A TikTok Shop / Tokopedia regular label could not be claimed by a scan before this: the app
  sent only values starting with six digits, the server claimed by order number only.
- Any code on any known label now claims its order, once the sync has stored the tracking
  number (a fresh label may need the app's one sync-and-retry).
- The barcode rules as configuration stay in the backlog: no label needs a rule so far.

