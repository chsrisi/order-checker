# v1 clean-up: decisions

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
