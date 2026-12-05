# Shopee claim delta: refresh fix, scan queue, claim holder and takeover

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Decisions on [SHOPEE_SYNC_REFRESH_REVIEW.md](SHOPEE_SYNC_REFRESH_REVIEW.md), one dated round per
maintainer reply. Precedence: **this delta > IMPLEMENTATION_PLAN step 12 > the review**. Related:
[SHOPEE_SYNC_REVIEW.md](../SHOPEE_SYNC_REVIEW.md) (Q25, parked for v3), V2_DELTA Delta 17,
KNOWN_LIMITATIONS #17 and #18.

## Round 1 (2026-12-04)

The maintainer read the review, ran the log checks on the server (review §7) and accepted the
recommended defaults of the five questions asked in the session (CQ1–CQ5 here; asked there as
Q1–Q5). Two scenarios from the operations admin were ruled out: an admin account on v2, and the
MT67 scanner (tested on device day 1).

### Decisions

| Ref | Decision | Status |
|---|---|---|
| CQ1 (RR1) | **Refresh fix (review option A) and one-order lookup on a missed claim (option B = SHOPEE_SYNC_REVIEW S5) in one task**, T12.1. | ✅ |
| CQ2 | **Scan queue** on the Picking order scan and Outbound, replacing the silent drop and "Still saving": orange "… queued" while waiting or sending, removed on success, red "… failed, please rescan" on failure. **Red lines stay** until the same value succeeds or the worker dismisses them; no timer. | ✅ |
| CQ3 | **Claim conflicts:** a 409 for an order held by someone else names the holder; **any worker can take the order over** after confirming, and it is logged. The console gets **release** and **reassign** for claimed orders. | ✅ |
| CQ4 | **Order:** T12.1 now (a live bug, backend only); T12.2–T12.4 after localization's current task. | ✅ |
| CQ5 | **Docs:** the review, this delta and step 12 on a `docs/` branch (with the `CLAUDE.md` dev-machine note). | ✅ |
| – | ⚠️ **Revisits V2_DELTA Delta 17 for S5 only.** The one-order lookup on claim leaves the parked sync refactor and ships in T12.1. The rest of SHOPEE_SYNC_REVIEW (S2 incremental list, S3, S4, S6, S10, S11) stays parked for v3; RR4 (option C with Q25) follows it. | ✅ ⚠️ |
| RR5 | Answered in part by the logs (review §7): no proof of R1 either way; a 404 → 200 shows the fallback working; one 502 on a refresh. | ✅ |

### Consequences

- **CQ5 branch:** `docs/shopee-claim-fixes` starts from `docs/dev-scope` (plan steps 10–11) and
  merges `docs/shopee-sync-review` (the Q25 review and Delta 17), because step 12 sits after step
  11 and refers to both. Merge those two first, or with it.
- **T12.1** changes `shopee_cache_manager.py`, `sync_shopee_orders` and `acquire_order` only.
  Plan T11.1 hooks `shopee_request` and `refresh_shopee_token`; whichever lands second rebases.
- **The 8 claim 409s** (review §7) can't come from the worker retrying their own claim, since a
  claim by the holder succeeds. Another account held those orders: a worker, or an admin account
  on v1 (v1 still lets admins claim, and v1 is frozen). T12.3's holder name will show which.
- **Takeover moves the picks.** Order picks are looked up by picker (`owner_user`), and nothing
  makes an (order, SKU) entry unique. Without moving them, the new holder couldn't remove the
  earlier picks and would start a second entry per SKU (plan P-66).
- **Outbound duplicates in the queue** (14 in the logs) are not failures: the label is recorded.
  The queue shows them as a neutral "already scanned" line, not red (plan P-61).
- No change to v1 (`client_v1.json` byte-identical); v2 grows additively (a 409 param, a
  takeover route). The console gains admin routes.

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| CQ6 | Did the 502 on a refresh coincide with an access-token expiry? Run on the server: `grep -E 'TOKEN\|shopee_fetch_failed\|"http_status":502' backend.log \| cut -c1-220` around that time. | Treat as KNOWN_LIMITATIONS #17's area; not part of step 12 | before deciding whether #17's fix moves out of v3 | ❓ |
| CQ7 | Should v1 keep letting admin accounts claim orders? | Yes: v1 is frozen (KNOWN_LIMITATIONS #8) and retires with Q8 | – | 📌 |
| CQ8 | What Shopee's `get_order_detail` returns for an unknown or mistyped SN | Checked during T12.1 on the server with a made-up SN (in its Accept); any error is mapped to 404 | T12.1 | ❓ |
| – | The rest of the sync refactor (SHOPEE_SYNC_REVIEW S2–S12) | Parked for v3 (Delta 17) | v3 | 📌 |

## Round 2 (2026-12-04)

The maintainer answered CQ6 and CQ7 from the server logs and operations, re-ran the review's
404 grep (RR5), and asked for a helper script for CQ8. PRs #22–#24 are merged into `dev` (the
Q25 review, per-worker language, step 11).

### Decisions

| Ref | Decision | Status |
|---|---|---|
| CQ6 | **The 502 on a refresh did not coincide with an access-token expiry.** KNOWN_LIMITATIONS #17 stays parked for v3; step 12 is unchanged. | ✅ |
| CQ7 | **Ruled out:** no admin account has claimed orders in operations. v1 stays as it is (frozen). | ✅ |
| CQ8 | **A helper script asks Shopee now**, before T12.1: `python -m scripts.shopee_order_probe` (read-only, made-up SN by default; prints the error envelope and, for real SNs, only number and status). | ✅ (answer ❓) |
| RR5 | **The production 404s are explained:** two came from the `source_ip_undeclared` event (Dec 1–2), one was the fallback that found the order (404 → 200). No unexplained "not found" since. | ✅ |

### Consequences

- **R1 has not been seen in production.** T12.1 stays as planned (CQ1): it is a precaution for
  the race and the 2-day window (R1, R2), not the fix for an observed outage.
- **The 8 claim 409s were worker against worker** (CQ7 removes the admin-on-v1 case). T12.3's
  holder name and T12.4's takeover address them; nothing on the server was wrong.
- **The 502's cause is unknown.** It wasn't the token. T12.1's lookup logs its own failures with
  the Shopee error, and the probe script shows what Shopee answers, so a repeat can be read
  directly. Not a step 12 change.
- **CQ8's answer** decides nothing in P-57 (any error or an empty list answers 404); it tells the
  T12.1 tests which shape to fake for "unknown SN" and confirms the SN shape check is enough.
- **Rebase:** `docs/shopee-claim-fixes` moves onto the merged `dev`. T12.4 uses step 11's
  `require(Perm.…)` and regenerates `tests/contracts/route_roles.json` (plan updated).

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| CQ8 | What `get_order_detail` returns for an unknown SN: run `docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.shopee_order_probe` on the server and paste the output | Any error or an empty `order_list` → 404 | before T12.1's tests are final | ❓ |
| – | The rest of the sync refactor (SHOPEE_SYNC_REVIEW S2–S12) | Parked for v3 (Delta 17) | v3 | 📌 |

## Round 3 (2026-12-04)

The maintainer ran `scripts.shopee_order_probe` on the server with the made-up SN and gave the
go-ahead for all of step 12.

### Decisions

| Ref | Decision | Status |
|---|---|---|
| CQ8 | **Shopee answers an unknown SN with an error for the whole request**: `error_not_found`, "Wrong parameters, detail: the order is not found.", `response: null`. Today's `fetch_chunk_details` turns that into 502 `shopee_fetch_failed`. T12.1's lookup reads it as "not found" (404, `shopee.claim_lookup` `found: false`), and any other error as a failure. | ✅ |
| CQ4 | **Go-ahead for step 12** (T12.1–T12.4), replacing "T12.2–T12.4 after localization's current task". Still one task at a time, in plan order. | ✅ ⚠️ |

### Consequences

- **A possible cause of the 502 (CQ6).** If Shopee rejects a whole `get_order_detail` call when
  *one* of its SNs is unknown, a single order the database holds as open but Shopee no longer
  knows would fail its chunk of 50 on every sync: those 50 never refresh and every refresh
  answers 502. The probe only asked for one SN, so this is unproven (CQ9). T12.1 now logs
  Shopee's error on every failed chunk, so the next 502 shows its reason.
- T12.1's lookup asks for one SN at a time, so CQ9 doesn't affect it.

### Open questions

| Ref | Question | Working default | Needed | Status |
|---|---|---|---|---|
| CQ9 | Does one unknown SN fail a whole detail request? Run on the server: `python -m scripts.shopee_order_probe <a real open SN> 991231ZZZZZZZZ`. If the answer is `error_not_found` with no order list, yes. | Unknown; no change until answered. If yes, the fix (retry a failed chunk without the unknown SN, or SN by SN) is a sync change outside step 12, for its own small task | before the next 502 is investigated | ❓ |
| – | The rest of the sync refactor (SHOPEE_SYNC_REVIEW S2–S12) | Parked for v3 (Delta 17) | v3 | 📌 |
