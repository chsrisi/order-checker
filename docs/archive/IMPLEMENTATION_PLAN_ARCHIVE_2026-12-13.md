# Implementation plan archive: steps 19 and 20

> **Archived 2026-12-13** (IMPLEMENTATION_PLAN archive 2 of the new scheme, on
> `feat/console-compact`). Step 19 (compact console and order fixes: T19.3, T19.5, T19.6, T19.7;
> T19.1, T19.2 and T19.4 are in the [2026-12-12 archive](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md))
> and step 20 (overview pages and a new Dashboard: T20.1–T20.4), both accepted by the maintainer on
> 2026-12-13, with their planning defaults P-287–P-297. Text as it stood in the plan; the decisions
> are in [CONSOLE_COMPACT_DELTA.md](CONSOLE_COMPACT_DELTA.md) and
> [CONSOLE_ONBOARDING_DELTA.md](CONSOLE_ONBOARDING_DELTA.md). A historical record, not maintained.
> What is left after the deploy (T19.3's check against Seller Centre, the Shopee card) is in
> [TODO.md](../../TODO.md) §3. Appended the same day: T18.12 (the v3 switch-on), done.

## Tracker

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T19.3 | done (accepted 2026-12-13) | 2026-12-12 | `services/order_times.py`; migration `bf4a8c6d0e35` (four nullable columns); both syncs store the times, `ready_at` once; payload `marketplace_created_at`, `paid_at`, `first_seen_at`, `ready_at`, `after_cutoff`; `/meta` `order_day_cutoff`; `ORDER_DAY_CUTOFF` (17:00); card *Our order created 14:05* with *After 17:00*. Contracts grew only. Full pytest with PostgreSQL (1277), migration gate, 318 Vitest. Waits for the server check after deploy (card time vs Seller Centre). |
| T19.5 | done (accepted 2026-12-13) | 2026-12-12 | Orders head on two rows per column (title, search, chips, *Sync orders* / couriers, toggle, counts; scans: title, tags, Export / select all, count), phone heads without a title row, Orders font sizes on the scale, slim list tab bar and one-line alerts (`oc-strip`). Firefox at 1600×750, Small: stack 141 px = 18.8 % without banners (target 20 %), about 173 px = 23 % with one (target 25 %; two: 206 px). Accepted on the operations monitor together with T19.6. |
| T19.6 | done (accepted 2026-12-13) | 2026-12-12 | Every page's fixed lengths (text, widths, gaps, paddings, margins, offsets ≥ 3 px; 28 files) as `calc(Npx * var(--oc-scale, 1))`; the two map components keep their computed geometry. All 12 pages checked in Firefox at 1600×750 and 390 px, no page errors. 318 Vitest. Accepted with T19.5 on the operations monitor and a phone; the spec and delta move to the archive then (they take any acceptance round first). |
| T19.7 | done (accepted 2026-12-13) | 2026-12-13 | Title bar from the prototype: app switcher (four tiles, Lora names, strip in the app colour), centred page title, phone crumb; nav groups carry their app; CRM parked placeholder (Customers); browser title *Bakingholic Console* / *[page] · [app]* (+ *(dev)*). 338 Vitest; Firefox at 1600, 900 and 390 px, light and dark, no page errors. Waits for the acceptance with T19.5/T19.6. |
| T20.1 | done (accepted 2026-12-13) | 2026-12-13 | `OverviewPage` frame (*Needs you now*, *Numbers*, the app's block, *Pages*), `/overview/oc`, `/wms`, `/crm`, `/admin` first in each group, tiles open them, CRM holds its overview alone, Stock's `?tab=`, EN/ID page lines (drafts for the maintainer). |
| T20.2 | done (accepted 2026-12-13) | 2026-12-13 | Order Checker and Admin overviews from `lib/overview.ts`; the device grid with its actions moved to Admin's. |
| T20.3 | done (accepted 2026-12-13) | 2026-12-13 | WMS (the first five parts without a location, coverage, parts to record, items) and CRM (the parked note). |
| T20.4 | done (accepted 2026-12-13) | 2026-12-13 | The Dashboard: login requests, every app's alerts by rank, one card per app with *Open overview*; device grid and *Go to* removed. 348 Vitest, build, Firefox at 1600×750 and 390 px without page errors. Docs UX.md §3, SYSTEM_REFERENCE §12.3. Waits for the acceptance with step 19; then the spec and delta move to the archive. |

### Step 19: Compact console and order fixes

Planned 2026-12-12 from [CONSOLE_COMPACT_SPEC.md](CONSOLE_COMPACT_SPEC.md) and
[CONSOLE_COMPACT_DELTA.md](CONSOLE_COMPACT_DELTA.md) rounds 1–2, checked against `dev` at
`42b9b6f` plus `fix/console-frozen-lists`. Delivers a console at 80 % of today's sizes on both
widths, with a lighter Orders header, and four small fixes (sidebar scroll, TikTok Shop mark,
Tokopedia texts, *Sync orders*), plus the time an order became ready to ship. Everything lands
on `feat/console-compact` and goes to `dev` as **one PR** with the frozen-lists change and the
spec (delta Q9), each task on the maintainer's go-ahead. Backend 1.1.0, console 0.3.0. T19.1,
T19.2 and T19.4 are done and archived (2026-12-12).

Planning defaults:

- **P-287** Size tokens = today's sizes × 0.8 (delta Q1): Naive `themeOverrides` plus CSS
  variables for what Naive doesn't own; text keeps its fraction (11.2 px), heights round to whole
  pixels; one set for both widths (Q2, Q12).
- **P-288** `POST /admin/orders/sync` (console accounts, `require_admin`): runs the TikTok Shop
  sync with the button's 30 s guard, then Shopee with `refresh`, and answers `{shopee,
  shopee_error, tiktok, orders}`; `tiktok` is `ok`, `shadow` (ran in shadow mode), `recent` (a run
  finished < 30 s ago and went well), `running`, `off` or `failed` (this run, or the one < 30 s
  ago, failed). A Shopee 502/503 is reported as `shopee: failed` with its code, not as an error
  status, so the TikTok outcome still reaches the console. On its own router, so it gets no old
  `/shopee/` name.
- **P-289** TikTok Shop mark: `#000` in the light theme, `#fff` in the dark one, from the
  resolved theme (Q3).
- **P-290** Order times on `marketplace.orders`, all nullable: `marketplace_created_at`,
  `paid_at`, `first_seen_at` (our clock, set on insert), `ready_at` (set once, never moved by a
  later sync). Rule, confirmed by T19.2's samples: Shopee `pay_time`, else `create_time` (COD);
  TikTok `update_time` the first time we see `AWAITING_SHIPMENT`, if not before `paid_time`
  (`create_time` for COD, which has no `paid_time`), else that time; anything unsure falls back
  to `first_seen_at` (Q7). Confirmed by the samples (delta round 5). Additive in responses
  and frames; the operator app ignores it (Q8).
- **P-291** The acceptance page is 1600×750 at 100 % zoom (Q11); phone 390 px.
- **P-292** Carried-over orders are marked (delta round 3, Q13): `ORDER_DAY_CUTOFF` (default
  `17:00`, business time; delta round 4) and an `after_cutoff` flag from `ready_at` in the order
  payload; the card tag *After 17:00*.
- **P-293** The size is a per-browser setting like the theme (Q14): *Size* in the account menu,
  Small 80 % (default), Medium 90 %, Large 100 % (delta round 4), `oc.console.size`; the tokens
  are built from that factor.

**T19.3 Order times** (Q7, Q8, Q13)
- Goal: *Our order created* on the console's order card.
- Refs: P-290, P-292, delta round 3.
- Change: migration (four nullable columns, schema-qualified, downgrade); Shopee detail asks for
  `pay_time`, stores the times; the TikTok mapper and store keep `create_time`, `paid_time` and
  the first-seen `update_time`; `ready_at` set once; responses and frames gain the fields
  (additive; contract snapshots grow); `ORDER_DAY_CUTOFF` and `after_cutoff` (P-292); console card
  line *Our order created 14:05* (date when not today) with the *After 17:00* tag, nothing when
  empty. Backend 1.1.0 (already).
- Tests: both syncs set the times, `ready_at` is never moved, the fallback; contract snapshots
  grown only; migration gate; the card line, both languages.
- Docs: SYSTEM_REFERENCE (`marketplace.orders`, §7.1, §7.11), UX.md §3.4.
- Accept: definition of done; on the server after deploy, the card's time matches Seller Centre
  for a few orders.
- Built (2026-12-12): `services/order_times.py` (rules, `ORDER_DAY_CUTOFF`), migration
  `bf4a8c6d0e35`, `ShpOrderDetails.create_time`/`pay_time` (`pay_time` added to the sync's
  optional fields), `MappedOrder.paid_at`/`updated_at`, both stores via `apply_times`, the payload
  and `/meta` `order_day_cutoff` (additive; client_v1/v2 snapshots and OpenAPI regenerated, only
  additions). Console: `lib/orderDay.ts`, `formatClock`, the card line and tag. Tests:
  `test_order_times.py` (7), `test_sync_pg.py` (+3), `test_tiktok_store_pg.py` (+3),
  `test_meta.py`, `orderCard.test.ts` (5).

**T19.5 Orders header** (spec option C)
- Goal: the Orders header stack ≤ 20 % of 1600×750 without banners, ≤ 25 % with one.
- Change: the paired head on two rows (title, *Sync orders*, search and type chips; couriers,
  toggle, counts; the scans column the same), tab bar at the token height; the phone Orders and
  Outbound heads the same way. The Orders components' fixed sizes (16 px titles, 13 px count
  lines, the switch label) onto the tokens: at 80 % their head is still 130 px where today's at
  80 % zoom is 109 px (T19.4's measurement).
- Tests: the head's structure; measured in a browser at 1600×750.
- Accept: the measurements, and the maintainer on the operations monitor.
- Built (2026-12-12): `OrderFilters` is the two-row head with slots for the title and the
  actions; `ScanToolbar` two rows; `SyncActions` small; `--oc-font-note`; `.n-alert.oc-strip`
  (App.vue); `frozen-tabs` 6 px tab padding (pane gap on the desktop only, since the phone's
  sticky head reaches over it). Tests: `views/frozenLists.test.ts` (+2). Measured as in the
  tracker row.

**T19.6 Every other page, and close** (Q2)
- Goal: every page at the new density; the step closed.
- Change: hand-set sizes in all views and components onto the tokens (UX.md §1.3 *Size* says
  pages use the variables); spec and delta archived (planning flow step 6). Console 0.3.0 since
  T19.4.
- Tests: existing view tests; every page checked at 1600×750 and 390 px.
- Accept: definition of done; the maintainer's acceptance on the monitor and a phone.
- Built (2026-12-12): a one-off rewrite of the fixed lengths in every view and component
  outside Orders (done in T19.5) except `FinderMap`/`FloorMap` (computed geometry) and the files
  already on the tokens; negative margins as `calc(-Npx * …)`; the Tasks group heading and its
  sticky header offset scale together. Archiving the spec and delta waits for the acceptance.

**T19.7 Title bar with the app switcher** (maintainer's prototype, 2026-12-13)
- Goal: the top bar says which app a page belongs to, as in `docs/prototypes/title-bar`.
- Refs: the prototype; UX.md §3; T19.4 (the page title in the top bar).
- Change: every nav group belongs to an app (Administration and Dev: Admin; Operations: Order
  Checker; Warehouse: WMS; CRM: CRM); the Dashboard and Server belong to all. Desktop: four tiles
  (the page's app lit with its name in Lora, the others grey tiles; all lit on the Dashboard), a
  strip in the app's colour under the bar, the page title centred (hidden on the Dashboard below
  1000 px, where the names fill the bar). A tile opens its app's first page the account may open.
  Phone: *Orders ( [tile] OC )*. Lora only for the app names (`@fontsource/lora`, bundled, Latin
  400 and 600). CRM: a parked group with one placeholder page (Customers), no release planned. Browser
  title: *Bakingholic Console* on the Dashboard, *[page] · [app]* elsewhere, *(dev)* off production.
  Sizes on the scale.
- Tests: `nav.test.ts` (apps, tile targets, CRM parked), `shell.test.ts` (lit tile, strip,
  Dashboard, phone crumb); browser at 1600, 900 and 390 px, light and dark.
- Accept: definition of done; the maintainer's acceptance with T19.5 and T19.6.

Dependencies: T19.5 → T19.6 (T19.1, T19.2, T19.4 done); T19.7 independent.

### Step 20: Overview pages and a new Dashboard

[CONSOLE_ONBOARDING_SPEC.md](CONSOLE_ONBOARDING_SPEC.md) and
[CONSOLE_ONBOARDING_DELTA.md](CONSOLE_ONBOARDING_DELTA.md) round 1, checked against
`feat/console-compact` at `7b5c3a0`. One overview page per app (the maintainer's "onboarding":
a more specific Dashboard), opened from its tile in the top bar; the Dashboard becomes the
cross-app view. Console only, no backend change; console 0.4.0. Lands on `feat/console-compact`
and goes to `dev` in the same PR as step 19 (delta Q10), each task on the maintainer's go-ahead.

Planning defaults:

- **P-294** The overview pages (Q1–Q3, Q6): label *Overview* (ID *Ringkasan*), paths
  `/overview/oc|wms|crm|admin`, nav names `overviewOc`, `overviewWms`, `overviewCrm`,
  `overviewAdmin`, first in their groups (Operations, Warehouse, CRM, Administration). Every
  console account sees them; what is inside follows the existing permissions. Browser title
  *Overview · [app]*. CRM's group holds the overview alone (*Customers* leaves until CRM is
  built). The Dev group has no overview and keeps the Admin tile (Q7).
- **P-295** One frame for all four (`OverviewPage`): **Needs you now** (alerts, each with a
  button to where it is fixed; one quiet line when nothing does), **Numbers** (each figure a link
  to the page, filtered where the page can), **Pages** (the group's pages with one line each, EN
  and ID drafted by Claude, Q9). Live from the same stores as the pages; stacked on a phone.
- **P-296** A tile opens its app's overview (`appHome`); when the account may open no overview
  of that app, the first page it may open, as today.
- **P-297** Order times for the numbers (T19.3's fields): *late* = ship-by passed while the order
  is still ongoing; *due today* = ship-by today in business time. *Workers logged in* and
  *changes today* are not in the first version (Q8, TODO.md backlog).

**T20.1 Overview frame, routes and tiles**
- Goal: the four overview pages exist, empty but in place, and the tiles open them.
- Refs: P-294–P-296, spec §3.1.
- Change: `OverviewPage` (the three blocks as slots or props), the four nav entries and routes,
  `appHome` to the overview, CRM's *Customers* removed, browser titles, the draft page lines.
- Tests: `nav.test.ts` (entries, order, tile targets incl. the fallback), the frame (empty
  *Needs you now* line, number links), i18n.
- Docs: UX.md §3 (groups, the overview frame).
- Accept: definition of done; both widths.

**T20.2 Order Checker and Admin overviews**
- Goal: the two daily overviews with their alerts and numbers.
- Refs: spec §3.2, P-297.
- Change: Order Checker: blocked tasks, orders needing attention, late orders, the sync stopped;
  ongoing, due today, instant / same day, after the cutoff, being picked, packed and not closed.
  Admin: login requests, devices waiting for approval, Shopee refusing the IP; devices online of
  total, workers; the device grid with its actions and dialogs (from the Dashboard).
- Tests: each alert shows and hides on its store's state; the late / due-today counts at the day
  edge; the device grid's actions still reach their dialogs.
- Accept: definition of done; both widths.

**T20.3 WMS and CRM overviews**
- Goal: the other two.
- Change: WMS: parts selling without a location (top few, from `unrecorded`); coverage, items in
  stock. CRM: the parked note, no numbers.
- Tests: the WMS figures from fixture stores; CRM shows the note and no numbers.
- Accept: definition of done; both widths.

**T20.4 The new Dashboard, and close**
- Goal: the Dashboard as the cross-app view (spec §3.3).
- Change: *Needs you now* across apps, most urgent first; one card per app (tile, name, two or
  three numbers, *Open* to the overview; CRM parked); the device grid and *Go to* removed.
  Docs: UX.md §3, SYSTEM_REFERENCE §12.3. After the acceptance: the spec and delta to the archive,
  step 20 closed.
- Tests: the order of the alerts; cards follow permissions; no device grid.
- Accept: definition of done; every page at 1600×750 and 390 px; the maintainer's acceptance with
  step 19's.

Dependencies: T20.1 → T20.2, T20.3 → T20.4.

## Appended 2026-12-13: T18.12 (v3 switch-on)

The maintainer reported v1.0.0 deployed and stage 6 done (V1_CLEANUP_DELTA round 1, Q1). Row and
text as they stood in the plan.

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T18.12 | done (2026-12-13) | The v3 runbook section (DEPLOY_RUNBOOK §4 "v3"); a rollback no longer blocks the next deploy (2026-12-12). | The stages, each on the maintainer's go-ahead: SKUs and dry run, deploy with the sync off, connect, shadow, operators, on, scanner app 3.0.0 (build 11). |

**T18.12 Switch-on**
- Goal: live without surprises.
- Refs: P-274, P-282.
- Change: a DEPLOY_RUNBOOK section for the maintainer: back up, migrate (the old version can't run
  on the renamed database, so **rolling back means `alembic downgrade` first**, and only before
  TikTok orders are stored; after that, turn the sync off instead), connect, `shadow` for a day,
  compare its counts with Seller Center, tell operators, `on`. `off` again stops new orders; those
  already stored stay. **Publish the new scanner app only once the server has settled:** it calls
  the T18.3 routes, which a rolled-back server doesn't have, and Android can't go back a version.
  Before the v3 deploy, create `.secrets/tiktok_app_secret` (empty until TikTok is connected):
  `compose.prod.yaml` names it (T18.4).
- Accept: the maintainer's go-ahead at each stage; SKUs filled in first (at most 34 listings).
- Built: the runbook section (stages 0–6) and the downgrade fix for TikTok listing BOMs
  (`test_marketplace_schema_round_trip_keeps_tiktok_listing_boms`).

## Appended 2026-12-13: T21.1–T21.4 (step 21, the v1 clean-up) and T7.11

Accepted by the maintainer on 2026-12-13 (PR #84). T21.5 and the step's intro and planning
defaults P-298–P-303 stay in the plan until T21.5 is done. T7.11's task text is in the
2026-12-12 archive; it closed with T21.2.

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T7.11 | done (accepted 2026-12-13) | The Vue console covers what the Flutter admin did (checked 2026-12-01); the Flutter admin removed by T21.2 (2026-12-13). | Closes with T21.2's acceptance. |
| T21.1 | done (accepted 2026-12-13) | The v1 operator API, registration, JWKS, the Flutter client and the v1 contract tests removed; `/ws` for console accounts; `client_contract` `{2, 2}`; backend 2.0.0 (2026-12-13). | Ships with T21.2 (the Flutter admin can't work without root `/orders` and JWKS). Acceptance with the step. |
| T21.2 | done (accepted 2026-12-13) | The Flutter admin removed (`frontend/admin` = Dockerfile + nginx), the console at `/`, `/console/*` → 301 and a self-removing Flutter service worker for one release, CI's Flutter job gone (2026-12-13). | Acceptance with the step; on the server, TikTok's Redirect URL changed (DEPLOY_RUNBOOK v2.0.0). |
| T21.3 | done (accepted 2026-12-13) | Migration `c4a7e2f9d1b6`: CHECK an order or a task line, unique `(order_sn, sku)`, same-owner duplicates merged; v1 pool code, the duplicate merge, `move_pick_quantity`, `create_pick_item_entry` and the release script removed (2026-12-13). No renames (V1_CLEANUP_DELTA round 2). | Acceptance with the step. |
| T21.4 | done (accepted 2026-12-13) | Backend: `config.API_VERSION` gone, `SERVER_VERSION` env name (`API_VERSION` still read with a warning); `api_version` documented as a permanent alias; scanner app 3.1.0 / build 12 shows `server_version` (`meta.serverLine`) (2026-12-13). | The Home screen at the MT67 size (only its server line changed); acceptance with the step. |

**T21.1 Wave A: the v1 operator API**
- Goal: nothing of the v1 operator API is left.
- Refs: P-299, spec F2, delta Q2, Q9.
- Change: remove `POST /auth/login`, `POST /auth/register`, `GET /.well-known/jwks.json`,
  `GET /orders`, `POST /orders/acquire`, `GET /outbound`, `POST /outbound` (not `/close`),
  `GET /stocks`, `POST /stocks/update`, the five `/pick-items` routes with their v1-only queries
  (assign, unassign to the pool, delete; keep `restore_for_pick`); `/ws` for console accounts
  only; `frontend/client/`; the v1 contract
  tests (`test_client_contract_v1.py`, `client_v1.json`, `test_ws_contract_v1.py`); nginx's root
  route list; CI's Flutter client job; the smoke test's JWKS probe. Backend 2.0.0.
- Tests: the removed routes answer 404; an operator ticket is refused on `/ws`, an admin's
  accepted; `route_roles.json` and the OpenAPI export regenerated; `client_v2.json` unchanged.
- Docs: KNOWN_LIMITATIONS #8 rewritten (contract v2 is the one frozen surface) and #10 removed;
  SYSTEM_REFERENCE §10; TESTING; CLAUDE.md's `client_v1.json` rule becomes `client_v2.json`.
- Accept: definition of done.

**T21.2 Wave B: the Flutter admin, the console at `/`**
- Goal: one admin, at the root.
- Refs: P-300, T7.11, delta Q4, Q5.
- Change: `frontend/admin/` reduced to what the image needs (nginx template, entrypoint,
  Dockerfile without the Flutter stage; or moved under `frontend/admin-web/`), the console at `/`,
  the `/console` redirects, *Classic admin* removed; CI's Flutter admin job. Console 0.5.0.
- Tests: nginx config after envsubst passes `nginx -t`; a `/console/orders` request answers 301 to
  `/orders`; the console's router and links work from `/`; `shell.test.ts` without *Classic admin*.
- Docs: OPERATIONS (the console section, the TikTok Redirect URL hint), KNOWN_LIMITATIONS #7
  removed, DEPLOY_RUNBOOK (the release), UX.md §3.
- Accept: definition of done; the console checked at both widths from `/`.

**T21.3 Wave D: picks table**
- Goal: the picks table in its v2 shape.
- Refs: P-301, V2_PICKING_DELTA R1.4, delta Q7, Q10.
- Change: the migration (P-301); the model and queries renamed; `move_pick_quantity` and the
  duplicate merge in `_order_line` (they only exist for v1 duplicates), `create_pick_item_entry`
  (the last path that can make a pool entry; tests use it for setup); the frame `order_picks_update`
  (the console's `orders` store follows); `scripts.release_unassigned_picks` and its query helpers
  removed; the v1 lock caveat (V2_PICKING_SPEC §4.3) out of the docs.
- Tests: the migration on a database with a NULL row (fails, nothing changed), with mergeable
  duplicates (merged, allocations kept, stock unchanged), with conflicting duplicates (stops);
  upgrade/downgrade round trip; both `STOCK_LOCATION_MODE`s; the console reads the new frame.
- Accept: definition of done; the migration gate; the maintainer's go-ahead for the migration.

**T21.4 Wave E: versioning leftovers**
- Goal: one version name.
- Refs: P-303, KNOWN_LIMITATIONS #8, delta Q8.
- Change: backend: `config.API_VERSION` removed, `SERVER_VERSION` env name (P-303); scanner app:
  the Home info row shows `server_version`, version 3.1.0 / versionCode 12.
- Tests: `test_redis_and_config.py`, `test_openapi.py`, `test_meta.py` updated; the app's
  `GeneratedModelsTest`, `LanguageChoiceTest`.
- Docs: KNOWN_LIMITATIONS #8, OPERATIONS env table, `.env.example`.
- Accept: definition of done; the Home screen at the MT67 size.
