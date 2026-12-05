# Shopee claim and refresh review: "order not found" after a refresh

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

> **Status: review, no code changes.** Written 2026-12-03, checked against `feat/worker-language`
> @ `fa1c048` (v0.7.0 + localization work; the sync code is the same as on `v0.7.0`). Decisions:
> [SHOPEE_CLAIM_DELTA.md](SHOPEE_CLAIM_DELTA.md) (round 1, 2026-12-04); plan step 12.
> Claims about the Shopee API marked **verify** come from memory, not from the docs or a live call.
>
> **Relation to [SHOPEE_SYNC_REVIEW.md](../SHOPEE_SYNC_REVIEW.md) (Q25, parked for v3 by V2_DELTA
> Delta 17).** That review was written a day earlier and this one did not know it. Options B and C
> below are its **S5** (one-order lookup on claim) and **S2** (incremental list by `update_time`).
> New here: the skipped refresh **R1** (not in that review), the client side (R3, the silent drop
> on the Picking order scan, a scan queue) and the claim conflicts (holder name, takeover). The
> questions are numbered **RR1–RR5** so they don't clash with that review's SR1–SR7.

## 1. The problem

Workers scan an order label in Order mode and get *"Order not found"*. Both clients do the same
thing (v1 `orders_view.dart`, v2 `OpsController.acquire`):

1. `POST …/shopee/orders/acquire` → 404 (the order is not in our database).
2. `GET …/shopee/orders?refresh=true` (a full Shopee sync).
3. Claim again. Another 404 → *"Order not found"*.

Step 3 can still fail for an order that exists on Shopee, for three reasons:

| # | Cause | Since | Evidence |
|---|---|---|---|
| R1 | **Refresh skipped.** `refresh=true` clears the cache, then waits on `cache_mgr.lock`. If a sync is already running, it finishes and calls `mark_synced()`. The waiting refresh sees a valid cache inside the lock and returns without asking Shopee. The running sync took its order list before the new order existed. | v0.7.0: the 300 s `auto_sync_task` makes a running sync much more likely. Removing the ship-by cutoff (F4) makes syncs longer when old open orders pile up. | Reproduced with a unit test (asyncio, mocked Shopee calls). |
| R2 | **Window gap.** The list asks for `create_time` within the last `SHOPEE_SYNC_WINDOW_DAYS` (2) days, per status. An order created earlier that we never stored is never listed. Examples: paid late, pre-order, created while syncs were failing (token down, server down). | Always (July). | Code reading (`fetch_sns_for_status`). |
| R3 | **Failed sync hidden.** If step 2 fails (502 Shopee, rate limit, partial chunk), both clients skip the retry and show *"Order not found"*. | Always. | Code reading (both clients). |

`local_active_order_sns` (F-M2) only re-fetches orders **already** in our database, so it does not
help R2.

## 2. The fix first suggested (option A)

**Sync generations.** Record when each sync *started*. `refresh=true` notes the time it was
requested. Inside the lock it returns early only if the last successful sync started after that
time. Otherwise it runs its own sync.

- Fixes R1 for every caller: the client fallback, the console *Sync Shopee* button and v1.
- Small: `shopee_cache_manager.py` and `sync_shopee_orders`, plus the regression test.
- No contract change.
- Does **not** fix R2 or R3, and it keeps a full sync (4–5 s, ~5+ Shopee calls) on the claim
  path.

## 3. What the marketplace work offers

The marketplace work is about a second channel (TikTok Shop / Tokopedia), but it makes us describe
a sync as a few **adapter primitives**: list changes, fetch orders by id, and optionally receive
push events (MARKETPLACE_REVIEW F1a, MQ5; SANDBOX §3, §5.2, SQ2, SQ3). Each primitive has a Shopee
form that addresses one of the quirks above.

### B. Fetch by id on a missed claim (Shopee `get_order_detail` for one SN; SHOPEE_SYNC_REVIEW S5)

The adapter needs "fetch these ids" (TikTok `GET /order/202309/orders?ids=`; ours is
`fetch_chunk_details`). Use it on the server when a claim misses:

1. `acquire_order` finds no row.
2. If the token circuit is closed: `fetch_chunk_details([order_sn])` (one detail call, plus a
   tracking call if the order is past `READY_TO_SHIP`).
3. Shopee returns nothing → 404 as today. Returns the order → upsert it, then claim.

- **Fixes R1 and R2 for the scan path.** Fetching by SN has no time window and does not depend on
  the cache or a running sync.
- **No client or contract change.** v1 and v2 benefit at once. The clients' refresh fallback then
  becomes a rarely used second try.
- **Cheaper than the fallback:** 1–2 Shopee calls instead of a full sync.
- **Care needed.** The upsert must not race a running sync that inserts the same new order,
  because that is a real duplicate-key risk on `shopee.orders`. Either take `cache_mgr.lock` and
  re-check the row first (waits up to one sync, ~5 s), or upsert with `ON CONFLICT`. The lock is
  simpler and reuses `sync_shopee_orders_to_db` unchanged.
- If Shopee fails in step 2, answer 404 as today and log it. A new 502 on `acquire` would change
  v1 behaviour (KNOWN_LIMITATIONS #8). R3 then stays a client-side wording issue.
- **Verify:** what `get_order_detail` returns for an unknown or mistyped SN (an empty
  `order_list`, or an error such as `error_param`). A scan that is not an order must not open the
  breaker or count as `shopee_fetch_failed`.
- The SN shape (`^\d{6}`) is a client rule today. Barcode rules as configuration (V2_DELTA,
  next after localization) is where a server-side check belongs. Until then, any authenticated
  scan can cost one detail call, which is acceptable at this volume.

### C. Incremental list by `update_time` (list changes since T; SHOPEE_SYNC_REVIEW S2)

The adapter needs "what changed since the last sync" (TikTok search has `update_time_ge/lt`,
**verify** in the sandbox, V6). Shopee's `get_order_list` takes `time_range_field=update_time`
(**verify**: range limit, believed to be 15 days, and whether `order_status` can be left out to
get all statuses in one list).

- Replace "2 days of `create_time` × 5 statuses" with "`update_time` from the last successful
  sync's start, minus an overlap (for example 10 min)".
- **Fixes R2 for the background sync:** a late-paid or pre-order order changes when it becomes
  `READY_TO_SHIP`, so it is listed.
- Fewer calls (one list instead of five) and a shorter sync, so a shorter R1 window (Q25).
- Makes `local_active_order_sns` mostly redundant. Keep it, at a slower rate, as a reconcile pass
  for anything missed.
- **Care needed:** the first run, and any gap longer than the range limit, needs a bounded
  backfill. Paging while orders change can skip one, which the overlap covers on the next run.
  "Last successful sync" must survive restarts (Redis or a DB row), unlike today's in-memory
  `_last_sync`.
- A larger change to the sync core. Best done with Q25 and shaped as the Shopee side of the
  adapter interface, so the TikTok adapter (MQ5: polling first) reuses it.

### D. Push (Shopee Push Mechanism, order status push)

MQ5 / SQ3 ask about webhooks for TikTok. Shopee has a push mechanism too. **Verify:** an order
status push with `ordersn`, `status` and `update_time`, signed with the partner key over URL and
body, and retried by Shopee when we don't answer 2xx.

- New orders would arrive within seconds. A push handler calls B for that SN.
- Needs a public HTTPS route. The Cloudflare tunnel (`compose.tunnel.yaml`) already exposes the
  server, so this is a route and signature check, not new infrastructure.
- Push is not guaranteed, so polling (C or today's) stays as the reconcile.
- Most moving parts, and it depends on MQ5. Not needed to fix this bug.

### Other marketplace items: no help here

The `(marketplace, external_id)` key (F1a), barcode rules and the BOM key don't touch R1–R3.
Barcode rules only matter for the SN check in B.

## 4. Comparison

| | A generations | B fetch on miss | C `update_time` | D push |
|---|---|---|---|---|
| R1 refresh skipped | ✅ all callers | ✅ scan path | shorter window only | ✅ mostly |
| R2 window gap | ❌ | ✅ scan path | ✅ background sync | ✅ |
| R3 hidden failure | ❌ | ❌ (wording, client) | ❌ | ❌ |
| Contract change | none | none | none | new public route (not client contract) |
| Size | small | small–medium | medium–large | large |
| Shopee calls | same | fewer on a miss | fewer per sync | more routes, fewer polls |
| Fits the adapter design | no | yes ("fetch by ids") | yes ("changes since T") | yes (MQ5) |
| Needs a Shopee fact checked | no | unknown-SN response | range limit, status-free list | push format, signature |

## 5. Recommendation

1. **Now, one change: A + B.** A is the regression fix: it is small and the repro becomes the
   test. B is what workers actually feel: it fixes the scan path for both causes, with no client
   change. Order: A first (test first), then B with PostgreSQL tests for the upsert-vs-sync race
   and the unknown-SN case.
2. **With Q25 (sync review), before the marketplace adapter: C.** Design it as the Shopee side of
   the adapter's "changes since T", so the TikTok adapter follows the same shape.
3. **D after MQ5 / sandbox SQ3** answer polling vs push for both marketplaces.
4. **R3 (client wording):** when the refresh fails, say the sync failed, not "not found". v2
   Android only. v1 stays as it is (frozen). Can join the localization work, since it is a
   message change.

## 6. Questions

| Ref | Question | Recommendation |
|---|---|---|
| RR1 | A + B as one task now, ahead of localization? | Yes. It is a live regression, and both are backend only. |
| RR2 | B: lock or `ON CONFLICT` for the upsert? | The lock. It reuses the sync's upsert, costs at most one sync's wait on a rare path, and avoids a second write path. |
| RR3 | B: when Shopee fails during the fetch, 404 as today or a new 502? | 404 + log. A new status on `acquire` would change v1 behaviour. |
| RR4 | C: schedule with Q25, as the Shopee half of the adapter interface? | Yes. |
| RR5 | Can you check, on the server, how often R1 vs R2 happens? | Commands below: claims that 404 twice, and their order's create time. |

**For RR5 (run on the server; the output is order numbers and times only):**

```sh
cd backend/logs   # on the server; backend.log rotates into backend.log.1 … .3
# Claims that missed (the two 404s of one fallback show up a few seconds apart)
cat backend.log.3 backend.log.2 backend.log.1 backend.log 2>/dev/null \
  | grep '"http.request.completed"' | grep 'orders/acquire' | grep '"http_status":404' \
  | cut -c1-40
# Syncs running or failing around those times
cat backend.log.3 backend.log.2 backend.log.1 backend.log 2>/dev/null \
  | grep -E '"shopee.sync.partial"|"shopee.auto_sync.failed"|"shopee.order.acquire_requested"' \
  | cut -c1-200
```

The acquire log lines carry no SN, so the SNs come from the operations admin.

For a few missed SNs: if the order's Shopee create time is more than 2 days before the scan,
that is R2. Otherwise, a sync running at the scan time points to R1.

## 7. Evidence from production (2026-12-04)

The maintainer ran the commands on the server (this machine holds no production data):

- **Since Dec 3, the only Shopee API error is `invalid_acceess_token` (20 lines).** Dec 1–2 are
  full of `source_ip_undeclared` auto-sync failures (now fixed, plan T11.1 adds a banner).
  Expired tokens are refreshed and the call retried, so these should not fail a sync; a 502 on
  a refresh was still seen. Open: whether it coincides with a token expiry (KNOWN_LIMITATIONS
  #17's area). Either way the app turns that 502 into "Order not found" (R3).
- **A 404 → 200 claim exists:** the fallback refresh found the order. R1 is not proven in the
  logs. Successful syncs are not logged, so a skipped refresh can only be inferred
  (SHOPEE_SYNC_REVIEW S10 would add the log line).
- **409s:** 14 `Duplicate scan detected` (12 on `/v2/outbound`, 2 on `/outbound`) and 8 claims
  answered `Order is already assigned to another operator`, 5 of them at 07:00 UTC on Dec 3.
  A claim by the **same** account always succeeds (`acquire_order` accepts the owner), so those
  8 came from a **different** account holding the order: another worker, or an admin account on
  v1, which still lets admins claim (v2 doesn't). Operators fell back to v1 and retried on v2,
  which explains the outbound duplicates (same worker, same open label).
- **Fails on v2, works on v1:** an admin account on v2 and the scanner were ruled out by the
  maintainer. The timing comparison (v2 first, v1 minutes later after a sync) is accepted.
