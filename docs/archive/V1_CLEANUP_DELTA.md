# v1 clean-up: decisions

> **Archived 2026-12-19**: step 21 (the v1 clean-up) is closed (round 3 below; IMPLEMENTATION_PLAN
> archives 2026-12-13 and 2026-12-19). A historical record, not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md).

Decisions on [V1_CLEANUP_SPEC.md](V1_CLEANUP_SPEC.md), one round per maintainer reply. Later
rounds win over earlier ones; this file wins over the spec (delta > plan > spec).

## Round 1 (2026-12-13): every question answered

| # | Decision | Status |
|---|---|---|
| Q1 | **v1.0.0 is deployed and stage 6 of the v3 switch-on is done** (scanner app 3.0.0 published) | ✅ (fact) |
| Q2 | No v1 handheld is in use | ✅ (fact) |
| Q3 | The root routes the console uses **stay where they are** (`/auth/admin`, refresh, logout, ws-token, `/meta`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/ws`) | ✅ |
| Q4 | Nobody uses the Flutter admin | ✅ (fact) |
| Q5 | The Cloudflare Access application is scoped to `/`: moving the console needs no Access change | ✅ (fact) |
| Q6 | **Not every scanner runs 3.0.0 yet: wave C waits** until they do | ✅ ⏳ |
| Q7 | The release script counts **0** pool picks: wave D's migration has nothing to release | ✅ (fact) |
| Q8 | `api_version` **stays** in `/meta` and `/v2/meta` as a permanent alias of `server_version`; the scanner app switches to `server_version`; `config.API_VERSION` and the `API_VERSION` env name go | ✅ |
| Q9 | JWKS (`/.well-known/jwks.json`) is removed with wave A; the smoke test drops its probe | ✅ |
| Q10 | The picking table and frame become `order_picks` and `order_picks_update` | ✅ |

Consequences:

- **Waves A, B, D and E go now**, as one release: backend 2.0.0 (routes removed), console 0.5.0
  (it moves to `/`, reads the renamed frame), scanner app 3.1.0 (reads `server_version`; E).
- **Wave C waits** for Q6: it is planned as its own task, started once the Devices page shows
  every scanner on 3.0.0 or later; it ships in a later backend release.
- `/ws` for console accounts only (the second half of Q3's recommendation, not answered
  explicitly): planned as default P-299, which you can veto; operators use `/v2/ws`.
- Wave D runs `scripts.release_unassigned_picks` no more (0 left): the migration checks that no
  `order_sn` is NULL and fails loudly otherwise; the script goes with the wave.
- The console's old links: `/console/*` redirects to `/*` for a release (bookmarks, the TikTok
  Redirect URL hint), then the redirect can go.
- `TODO.md` §1: the v1.0.0 release and stages 0–6 are done and leave it.

## Open questions

None. Wave C waits for a fact (Q6), not a decision.

## Round 2 (2026-12-13): the picks renames

Found while building T21.3 (IMPLEMENTATION_PLAN P-301, revised): `order_sn NOT NULL` can't hold,
because task picks (T9.1) have no order; the table holds task picks too; and the scanner app
3.0.0 reads `pick_item_entries_update` on `/v2/ws` (contract v2).

| # | Decision | Status |
|---|---|---|
| R2.1 | Instead of `order_sn NOT NULL`: CHECK exactly one of `order_sn` / `task_line_id`, and a partial unique index on `(order_sn, sku)` (built, migration `c4a7e2f9d1b6`) | ✅ |
| R2.2 | The frame keeps its name `pick_item_entries_update` (replaces Q10 for the frame) | ✅ |
| R2.3 | The table keeps its name `pick_item_entries`: no rename migration (replaces Q10 for the table) | ✅ |

Consequences: T21.3 is complete as built; V2_PICKING_DELTA R1.4 items 2 and 4 are settled by
R2.1–R2.3. No open questions.

## Round 3 (2026-12-19): wave C, and the step closed

The maintainer (2026-12-19): v2.0.0 is deployed, app 3.1.0 is published, and every scanner runs
3.0.0 or later. That is P-302's check (Q6), so T21.5 ran.

| # | Decision | Status |
|---|---|---|
| R3.1 | T21.5 removes the old names: `routers/old_names.py` and its routes (`/v2/shopee/orders…` ×5, `/admin/shopee/orders…` ×2, `/admin/history/shopee/orders`), the duplicate `shopee_orders_update` frame and the `/ws` command `get_shopee_orders` (now an unknown command). Backend 2.1.0 | ✅ |
| R3.2 | The one deliberate shrink of contract v2: `client_v2.json` loses the five `/v2/shopee/orders…` operations and the `shopee_orders_update` frame; nothing else changes (checked key by key) | ✅ |
| R3.3 | The `API_VERSION` fallback (P-303, "one release") goes in the same release: only `SERVER_VERSION` is read | ✅ |
| R3.4 | Step 21 is closed: its intro, P-298–P-303 and T21.5 to the plan archive 2026-12-19; this file and the spec to `docs/archive/` | ✅ |

Consequences: the console's types lose the admin old names (console 0.4.1). Still open from
P-300, moved to `TODO.md` §7: the `/console/*` → `/*` redirect, "for this release" in 2.0.0,
can go in a later one.

No open questions.
