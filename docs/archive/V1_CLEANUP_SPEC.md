# v1 clean-up: spec

> **Archived 2026-12-19**: step 21 (the v1 clean-up) is closed ([V1_CLEANUP_DELTA](V1_CLEANUP_DELTA.md)
> round 3; IMPLEMENTATION_PLAN archives 2026-12-13 and 2026-12-19). A historical record, not
> maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md).

**For:** Claude Code and the maintainer. **Status:** spec (planning flow step 1): what v1 still
leaves in the code, who calls it, the order it can go in, and questions. No code changes.
Decisions go to `V1_CLEANUP_DELTA.md` (created with the first reply), which then wins over this
file.
**Checked against:** `dev` at `9a59472` (PR #83 merged, 2026-12-13); `master` at `20136e1`,
tagged `v1.0.0` (v3). Every claim below about current behaviour was checked in that code.

The request (2026-12-13): prepare the v1 clean-up. Already decided:

- **MARKETPLACE_DELTA Round 10, MQ1:** operations left v1 and use only v2; v1 is removed and
  cleaned up **after the v3 release**. Because of that, v3 kept the old API names beside the new
  ones (P-283, T18.3) so that no app had to change at release time.
- **V2_DELTA Delta 15 / Q8:** the clean-up covers the root (v1) operator routes and their contract
  tests, the Flutter operator client, the versioning leftovers (KNOWN_LIMITATIONS #8 "Cleanup when
  v1 is sunset"), then the Flutter admin (T7.11) and the console moving from `/console/` to `/`.
- **V2_PICKING_DELTA R1.4:** the picking clean-up at v1 retirement, step by step.
- **TODO.md §6:** the same list, plus the old order names (T18.3).

---

## 1. Summary

v1 is four things that go at different times: the **v1 operator API and its Flutter client**
(nothing uses them), the **Flutter admin** with the console's `/console/` path, the **old v3
names** that installed scanners older than 3.0.0 still call, and the **picking table** that v1's
pool model shaped. Two findings change the order the decisions assumed:

- **The console uses the v1 socket and some root routes** (F1). `/ws`, `/auth/refresh`,
  `/auth/logout`, `/auth/ws-token`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`
  and `/meta` stay; only what v1 alone uses goes.
- **The scanner app 3.0.0 needs `api_version` in `/v2/meta`** (F5): its generated model has it as
  a required field. Removing it (KNOWN_LIMITATIONS #8) would break the app's meta read until an
  app that doesn't need it is on every device.

Recommended: five waves, each its own task, the first two right away (nothing calls them), the
other three each after a check on the server.

## 2. Who calls what today

| Caller | Calls | Source |
|---|---|---|
| **v1 Flutter operator client** (`frontend/client/`, out of use) | `/auth/login`, `/auth/register`, `/auth/refresh`, `/auth/logout`, `/auth/ws-token`, `/.well-known/jwks.json`, `GET /items/find`, `GET /shopee/orders`, `POST /shopee/orders/acquire`, `POST /outbound`, `POST /stocks/update`, `/pick-items` (create, assign, unassign, delete); `/ws` frames `orders_update`, `shopee_orders_update`, `outbound_update`, `pick_item_entries_update`, `stocks_update` | `tests/contracts/client_v1.json` |
| **Flutter admin** ("Classic admin" at `/`) | `/auth/admin`, refresh, logout, ws-token, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/admin/*` incl. the old name `/admin/history/shopee/orders`; `/ws` incl. `pick_item_entries_update` | `frontend/admin/lib` |
| **Vue console** (`/console/`) | `/auth/admin`, `/auth/refresh`, `/auth/logout`, `/auth/ws-token`, `/meta`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/admin/*` (new names only); `/ws` with `get_users`, `get_items`, `get_orders`, `get_stocks` and the frames `orders_update`, `outbound_update`, `pick_item_entries_update`, `stocks_update`, `users_update`, `devices_update`, `tasks_update`, `shopee_ip_update` | `frontend/admin-web/src` |
| **Scanner app 3.0.0** (versionCode 11) | `/v2/*` only, new names (`/v2/orders`, …); reads `api_version` from `/v2/meta` (info row) | `frontend/client-android` |
| **Scanner apps older than 3.0.0** | the old names `/v2/shopee/orders*` and the frame name `shopee_orders_update` (P-283) | `routers/old_names.py`, `OLD_FRAME_NAMES` |
| **CI smoke test** | `/meta`, `/v2/meta`, JWKS, … | `backend/tests/smoke/` |

Root routes nobody calls: `GET /orders`, `GET /outbound`, `GET /pick-items`, `GET /stocks`.

## 3. Findings

- **F1 The console is a v1-socket client.** `api/ws.ts` opens `/ws` with a ticket from
  `/auth/ws-token`, sends the v1 commands and reads v1 frames. `/ws` stays (it serves admins),
  and so does every root route the console uses (§2). They aren't v1 any more; whether they move
  under `/admin` is Q3.
- **F2 What v1 alone uses** (route-roles snapshot and the three clients compared):
  `POST /auth/login`, `POST /auth/register`, `GET /.well-known/jwks.json` (also probed by the
  smoke test), `GET|POST /orders` + `/orders/acquire`, `GET /shopee/orders` + `/shopee/orders/acquire`
  (old names), `GET|POST /outbound` (not `/outbound/close`), `GET /stocks`, `POST /stocks/update`,
  the five `/pick-items` routes; the frame name `shopee_orders_update` and the command
  `get_shopee_orders` on `/ws`. Their tests: `test_client_contract_v1.py`,
  `tests/contracts/client_v1.json`, `test_ws_contract_v1.py`.
- **F3 The Flutter admin is served at `/`** by the same image (`frontend/admin/Dockerfile`: a
  Flutter build stage, the console built into `/console/`; `nginx.conf.template`: `location /`
  → the Flutter app). The console links to it (*Classic admin* in the account menu,
  `shell.classic`). The console's `/console/` base is in `vite.config.ts` (`base`), the router
  (`BASE_URL`), nginx, OPERATIONS (`/console/` section; the TikTok Redirect URL hint
  `…/console/dev/marketplaces`) and the Cloudflare Access application path, if it names one.
- **F4 Old v3 names** (T18.3, P-283): `routers/old_names.py` makes 10 routes (`/v2/shopee/orders*`,
  `/shopee/orders*`, `/admin/shopee/orders/*`, `/admin/history/shopee/orders`);
  `connection_manager.OLD_FRAME_NAMES` sends every `orders_update` twice, once as
  `shopee_orders_update`; `get_shopee_orders` on `/ws`. Neither the console nor the current
  Android source calls any of them; installed apps before 3.0.0 do. Whether all scanners run
  3.0.0 shows in the console's Devices page (`app_version_code`); TODO.md §1 has 3.0.0 published at
  stage 6 of the v3 switch-on.
- **F5 `api_version`:** `/meta` and `/v2/meta` return it as a copy of `server_version`
  (`routers/meta.py`); `config.API_VERSION` is an alias; `API_VERSION` is the dev override's
  environment name. The scanner app 3.0.0 builds its API models from `contracts/v2.json`, where
  the field is **required**, and shows it on the Home info row (`MainActivity.kt`): a `/v2/meta`
  without it fails to parse there. Removing it needs an app release that reads `server_version`,
  installed everywhere, first.
- **F6 Picking** (V2_PICKING_DELTA R1.4): `pick_item_entries` still allows `order_sn NULL` (v1's
  pool) and duplicates per `(order_sn, sku)`; `move_pick_quantity` (v1 assign/unassign) is only
  called by `/pick-items`; `scripts.release_unassigned_picks` releases pool rows (count only
  without `--confirm`). The table and its frame `pick_item_entries_update` keep their names
  because the Flutter admin reads the frame; the console reads it too (`orders` store) and changes
  in the same release as the rename. Q74 (admins on root order routes) is answered by the route
  removal itself: after wave A no root order route is left.
- **F7 Versions:** removing routes is a breaking API change: backend **2.0.0**. The console
  moving to `/` changes every bookmark: console **0.5.0** (pre-1.0 minor). The scanner app only
  changes for F5.
- **F8 Docs and CI touched:** KNOWN_LIMITATIONS #8 (rewritten: no frozen contract left) and #10
  (v1 debug builds: removed), #7 (Flutter web socket: removed with the Flutter admin);
  SYSTEM_REFERENCE §10 (contract inventory), OPERATIONS, TESTING (Flutter commands), DEPLOY_RUNBOOK;
  CI's `flutter (admin|client)` matrix; the PR template's "contract v1 unchanged" line; CLAUDE.md's
  "client_v1.json must stay unchanged" rule and KNOWN_LIMITATIONS #8 pointer.

## 4. Proposal: five waves

| Wave | What goes | Precondition |
|---|---|---|
| **A. v1 operator API** | The F2 routes, frame name aside; `frontend/client/`; the v1 contract tests and snapshot; KNOWN_LIMITATIONS #8 rewritten, #10 gone; CI's Flutter client job; nginx's root route list trimmed | No v1 handheld in use (MQ1 says so); Q1 |
| **B. Flutter admin, console to `/`** | `frontend/admin/` Flutter code and its build stage (the image keeps nginx and the console); the console at `/` (Vite `base`, nginx, a redirect from `/console/*` to `/*` for bookmarks and the marketplace Redirect URL); *Classic admin* menu item; CI's Flutter admin job; KNOWN_LIMITATIONS #7 | Nobody uses the Flutter admin (Q4); Cloudflare Access path checked (Q5) |
| **C. Old v3 names** | `routers/old_names.py` and its 10 routes, `OLD_FRAME_NAMES`, `get_shopee_orders` | Every scanner on 3.0.0 or later (Q6) |
| **D. Picking** (R1.4) | Run the release script on the server; migration: `order_sn NOT NULL`, merge duplicates, unique `(order_sn, sku)`; `move_pick_quantity`; table and frame renamed (`order_picks`, `order_picks_update`), the console in the same change; the release script and the v1 lock caveat | Wave B done (the Flutter admin reads the frame); the script's count on the server (Q7); a migration that changes data: the maintainer's go-ahead |
| **E. Versioning** | The app reads `server_version` (next app release); later `api_version` out of `/meta` and `/v2/meta`, `config.API_VERSION`, `API_VERSION` renamed `SERVER_VERSION` | The new app on every device (Q8) |

Release grouping (recommended): **A + B + C + D as one release** (backend 2.0.0, console
0.5.0) when Q6's check passes; otherwise A + B first and C + D in the next. E's app change rides
on the next scanner release; the field removal waits until no older app is left, or never (Q8).

## 5. Questions

| # | Question | Recommendation | Needed |
|---|---|---|---|
| Q1 | Is v1.0.0 deployed and are its stages done? TODO.md §1 still has the release checklist and stages 0–6 open. | Clean-up starts after stage 1 at least; the waves that need the server (C, D) after stage 6. Please update TODO.md §1 or tell me where it stands. | before planning |
| Q2 | Is any v1 handheld (Flutter debug APK) still installed or logging in? | Logins aren't audited; a v1 session is a row in `auth.sessions` with no `device_id` for an operator account (v2 sessions carry their device). You check for such rows created in the last 2 weeks (I can give you the read-only query); if none, wave A goes. | before planning |
| Q3 | The root routes the console uses (`/auth/admin`, refresh, logout, ws-token, `/meta`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/ws`): keep where they are, or move under `/admin` (and `/ws` → `/admin/ws`)? | Keep them. Moving costs a console change and nginx rules for no gain. Restrict `/ws` to console accounts (operators use `/v2/ws`). | before planning |
| Q4 | Does anybody still open the Flutter admin ("Classic admin")? | Retire it in wave B; the console covers it since T7.11's check (2026-12-01). | before planning |
| Q5 | Console at `/`: is the Cloudflare Access application for the console host scoped to a path (`/console`)? Bookmarks? | Move it, with `/console/*` → `/*` redirects kept for a release; you check the Access path. | before wave B |
| Q6 | Are all scanners on 3.0.0 (versionCode 11) or later? | You check the Devices page; wave C waits until yes. | before wave C |
| Q7 | How many v1 pool picks are left? Run `docker compose … exec server python -m scripts.release_unassigned_picks` (count only, changes nothing). | If 0, wave D's migration has nothing to release; otherwise run with `--confirm` first. | before wave D |
| Q8 | `api_version`: remove after a new app is everywhere, or keep it as a permanent alias of `server_version`? | Keep it in the API (it costs nothing and protects older apps); the app switches to `server_version`; only `config.API_VERSION` and the `API_VERSION` env name go. | before planning |
| Q9 | JWKS (`/.well-known/jwks.json`): only v1 and the smoke test use it. Remove, or keep as a public key endpoint? | Remove with wave A; the smoke test drops the probe. | before planning |
| Q10 | The picking rename: `order_picks` / `order_picks_update`, or other names? | `order_picks` and `order_picks_update` (the v2 routes are already `/v2/orders/{sn}/picks`). | before wave D |

## 6. Steps (once answered)

One step (step 21, agreed with the label-printing session, which takes the next one):
A, B, C, D and E as five tasks in that order, each on the maintainer's go-ahead; C and D wait for
their server checks. Close: SYSTEM_REFERENCE §10 and the guides, then this spec and its delta to the
archive.
