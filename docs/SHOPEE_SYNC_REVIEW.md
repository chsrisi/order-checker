# Shopee sync review (V2_DELTA Q25)

> **Parked, v3 (V2_DELTA Delta 17, 2026-12-02)** with the marketplace integration: both should
> share one sync loop (S12). Questions SR1–SR7 stay open until then.
>
> **2026-12-04:** S5 (one-order lookup on claim) is brought forward to plan step 12, T12.1
> ([SHOPEE_CLAIM_DELTA.md](archive/SHOPEE_CLAIM_DELTA.md) round 1); the rest stays parked. **Done**
> in T12.1 (2026-12-04).
>
> **Status: review, no code changes (2026-12-02).** Checked against `dev` @ `bf357d7`. Answers
> the pinned Q25 ("review the Shopee sync flow and its optimizations; 4–5 s today, on the request
> path"). Related: KNOWN_LIMITATIONS #17 and #18, the backlog item "move Shopee sync off the
> request path" (old IMPLEMENTATION_PLAN §5, now TODO.md §7), and the TikTok Shop sandbox findings
> (MARKETPLACE_SANDBOX_SPEC, `MARKETPLACE_SANDBOX_FINDINGS.md` on `feat/marketplace-sandbox`).
>
> No timings were measured: the agent has no Shopee credentials. Claims about Shopee's API
> marked **(verify)** come from memory and KNOWN_LIMITATIONS #18, not from saved official pages.

## 1. Summary

The sync is correct and already off the request path for routine work (auto-sync every 300 s).
Its cost is that **every run re-reads everything** in a 2-day window plus every open order: one
list per status, details for all of them, tracking numbers for all shipped packages, and a
delete-and-reinsert of every order's items. Most of that is unchanged from the previous run 5
minutes earlier.

Recommendations, in order of value:

1. **Measure first (S10):** one log line per run with counts and time per stage. Tiny change.
2. **Claim of an unknown order fetches that one order (S5):** the only place an operator waits
   for a full sync today. No client change.
3. **Incremental list by `update_time` (S2)** with a periodic full sweep: far fewer calls and
   writes, and it closes KNOWN_LIMITATIONS #18 (a)–(c). It is also the shape the TikTok Shop
   adapter would have (sandbox F9), so both marketplaces can share one sync loop.
4. Smaller wins: tracking only where it can change (S3), replace items only when they changed
   (S4), broadcast only on change (S6), and the KNOWN_LIMITATIONS #17 fix (S11).

Moving the whole sync to a worker is no longer needed once S5 is done: the remaining
request-path sync is the console's explicit *Sync* button, where waiting a few seconds is fine.

## 2. System map (as the code is today)

Entry points of `shopee_service.sync_shopee_orders` (SYSTEM_REFERENCE §7.1):

| Caller | When | Waits? |
|---|---|---|
| `auto_sync_task` | every `SHOPEE_AUTO_SYNC_SECONDS` (300), not 21:00–06:00, not while the circuit is open | background |
| Console *Sync* (`GET /shopee/orders`, admin-web `orders.sync`) | admin presses it | admin waits |
| Android claim fallback (`OpsController.acquire`): `POST /v2/shopee/orders/acquire` → 404 → `GET /v2/shopee/orders?refresh=true` → claim again | operator scans an order the database doesn't have yet | **operator waits**, behind a blocking "refreshing" message |
| Flutter v1 client, same fallback (`app_state.dart`) | as above | operator waits |

One run (cache TTL 120 s, `cache_mgr.lock`):

| Stage | Shopee calls | Notes |
|---|---|---|
| List | 5 statuses × pages of 100, in parallel | `create_time` in the last 2 days; any failed page fails the run (502) |
| Add local open orders | — | `local_active_order_sns`: `done = false`, status active, any age |
| Details | ⌈orders / 50⌉, ≤ 5 in parallel (`SHOPEE_SEMAPHORE`) | all listed orders, changed or not |
| Tracking | per detail chunk, after it: ⌈packages / 50⌉ | every package of every non-`READY_TO_SHIP` order, including `COMPLETED` and `CANCELLED` |
| Store | — | one transaction; existing orders: status, ship-by, carrier updated, **items deleted and reinserted**; packages updated |
| Close shipped outbound | — | whole-database match, with every run |
| Broadcast | — | `shopee_orders_update` to all admins (and the caller) **on every run** |

So a run costs roughly `5 + ⌈N/50⌉ + (tracking chunks)` calls for N orders, in about three
sequential waves (list → details → tracking). The 4–5 s observed (V2_DELTA Q6d) fits a few
waves of Shopee round trips.

## 3. Findings

| Ref | Finding | Evidence | Consequence |
|---|---|---|---|
| S1 | Every run re-reads the whole window: all orders created in 2 days in 5 statuses, plus every open order, then their details and tracking | `sync_shopee_orders`, `fetch_chunk_details` | Calls and writes grow with order volume, not with what changed. Every 5 min, 15 h a day |
| S2 | The list is by `create_time` per status. Shopee's order list can also filter by `update_time`, and `order_status` is optional **(verify)**; a window is at most 15 days **(verify, KL #18)** | `fetch_sns_for_status` | One status-free list of orders *changed since the last good run* would return only what changed, including statuses we never list (`RETRY_SHIP`, `IN_CANCEL`): this closes KL #18 (a) and (b), and (c) for outages up to 15 days |
| S3 | Tracking is fetched for every package of every non-`READY_TO_SHIP` order on every run, including `CANCELLED` (never matched) and packages whose number is already stored | `fetch_chunk_details` | Most tracking calls return what we have. Only packages without a stored number, or whose order status changed, need it |
| S4 | Existing orders' items are deleted and reinserted on every run | `sync_shopee_orders_to_db` | Row churn every 5 min (dead tuples, WAL) for items that almost never change after payment |
| S5 | An operator who scans a new order waits for a **full** sync, and also for a running auto-sync to finish (shared lock) | `OpsController.acquire`, `routers/shopee.py` | 4–5 s or more at the packing table. A one-order lookup (`get_order_detail` for that SN, plus tracking if not `READY_TO_SHIP`) is one or two calls |
| S6 | Every run broadcasts `shopee_orders_update` to all admins, changed or not | end of `sync_shopee_orders` | Each console reloads its order list every 5 min for nothing |
| S7 | Claims and outbound closes call `cache_mgr.invalidate()`. The only syncs that read the cache are the console button and the claim fallback, which already pass `refresh=true` or come long after the 120 s TTL | `shopee_service.acquire_order`, `outbound_service.close_outbound_items` | Harmless, no effect. Drop with S5 for clarity, or leave |
| S8 | A failed list page fails the whole run before any details are fetched | `fetch_sns_for_status` raises 502 | One status's hiccup blocks updates for all. With S2 there is a single list, so this mostly disappears |
| S9 | 429 backoff sleeps while holding the `SHOPEE_SEMAPHORE` slot (callers hold it around `shopee_request`) | `fetch_sns_for_status`, `fetch_chunk_details` | Under rate limiting the sync slows to a crawl rather than piling on. Acceptable; note only |
| S10 | No per-stage timing: `start_time` is set and never used | `sync_shopee_orders` line 484 | Q25 asks to "measure each stage"; nothing to read today |
| S11 | KL #17: any refresh failure (network, 5xx, non-JSON) trips the token circuit and stops syncing until an admin acts | `refresh_shopee_token` | Fix alongside: trip only on Shopee rejecting the refresh token; keep the rotation caveat in KL #17 |
| S12 | Same shape as TikTok Shop: its Search Orders filters by `update_time` and returns full orders with tracking (sandbox F8, F9) | sandbox findings | With S2, one loop fits both: *list changed since cursor → fetch what's missing → upsert → close shipped outbound*. Shopee needs the extra detail and tracking steps; TikTok doesn't |

## 4. Proposal (for planning, not decided)

**Step A: measure (S10).** One `shopee.sync.done` log per run: orders listed, local open added,
detail and tracking calls, packages tracked, rows written, ms per stage, total. Read a normal day
of logs before deciding B and C.

**Step B: one-order lookup on claim (S5).** In `acquire_order`, when the order isn't in the
database and the SN has the Shopee shape, fetch that SN (`get_order_detail`, plus tracking when
not `READY_TO_SHIP`), store it with the same upsert, then claim. Contract-neutral: same route,
same responses, only faster; the clients' fallback sync then rarely runs.

**Step C: incremental sync (S2, S3, S4, S6, S8).**

- Keep a cursor: the start time of the last fully successful run, in Redis (today
  `_last_sync` lives in process memory and is lost on restart).
- Each auto-sync lists orders with `update_time` from `cursor − overlap` (e.g. 10 min) to now,
  no status filter, then fetches details for those plus the local open orders; tracking only for
  packages without a stored number or whose status changed; items replaced only when they differ;
  broadcast only when something changed.
- A full sweep as a safety net (today's behaviour, perhaps hourly, and always after a restart or
  an outage longer than the cursor allows).
- After an outage longer than 15 days, split the window into 15-day lists.

**Step D: KL #17 (S11).** Tell "Shopee rejected the refresh token" apart from transient
failures; only the first trips the circuit.

## 5. Questions (with recommendations)

| Ref | Question | Recommendation | Needed |
|---|---|---|---|
| SR1 | Measure before changing anything? | Yes: Step A first, read a day of logs | before planning |
| SR2 | One-order lookup on claim (Step B)? | Yes, it's the operator-facing win and needs no client change | before planning |
| SR3 | Incremental by `update_time` with a periodic full sweep (Step C)? | Yes, once you've checked the Shopee pages below; how often to sweep (hourly?) is your call | before planning |
| SR4 | Fix KL #17 in the same step? | Yes, it's in the same code and is the likeliest real outage | before planning |
| SR5 | Typical volume: orders per day, and how many are open at once? | Decides whether C is worth it now or after TikTok; the Step A log answers it | after Step A |
| SR6 | Move the console's *Sync* button to the background? | No: it's an explicit admin action; a few seconds with a spinner is fine | — |
| SR7 | Should Shopee and TikTok share one sync loop (S12)? | Yes, as the target shape; design it with the marketplace adapter, not now | with the marketplace plan |

**Shopee pages to save** (like the TikTok ones, into `docs/external/shopee/`) to settle the
**(verify)** items: `v2.order.get_order_list` (does `time_range_field` accept `update_time`; is
`order_status` optional; max window; page size), `v2.order.get_order_detail` (max SNs),
`v2.logistics.get_mass_tracking_number` (max packages), and whether assigning a tracking number
changes an order's `update_time`.
