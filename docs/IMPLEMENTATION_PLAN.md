# Implementation plan

This file holds **only the work that is planned and not done**: how the plan works (§1), the
active tracker (§2) and the open tasks (§3). A task leaves this file when it is done (§1.4).
Finished steps and tasks are in the dated archives (§4); pending work that isn't planned yet,
the backlog and open questions are in [TODO.md](../TODO.md).

Status (2026-12-13): steps 0–20 are planned; everything still open is listed in §2. The next
step is **21**, the next planning default **P-298**.

---

## 1. How this plan works

### 1.1 Working agreement

The shared agreement for every agent is in `CLAUDE.md` (branches, commits, worktrees, the
definition of done, the planning flow). For plan work in particular:

1. **Go-ahead:** start a step or task only when the maintainer has started **that** step or task.
   Never start the next one on your own.
2. **Before a task:** re-read it here, the delta rounds it cites, and `KNOWN_LIMITATIONS.md`
   (#6: never read, grep or print active `.env` files; #8: the operator client contract v1 is
   frozen, additive changes only). Use the code-review-graph tools first, then **read the source
   and its tests**: the source wins.
3. **Guardrails:**

   | Rule | Why |
   |---|---|
   | Operator client contracts grow **additively** only: `tests/contracts/client_v1.json` unchanged or grown, `v2.json` changes that keep the published app working. | Apps in the field update late (KNOWN_LIMITATIONS #8). |
   | Every WS frame's `data` is a list of objects; success codes for operator calls stay **200**. | Both apps rely on it. |
   | Ask before a new runtime dependency, dropping a table or column, or changing what the operator client calls. | Image, data and devices. |
   | Never touch production systems or data: production steps are written as runbooks (`docs/DEPLOY_RUNBOOK.md`) for the maintainer. | The data matters. |
   | Migrations are hand-reviewed, schema-qualified, have a working `downgrade()`, and pass the migration gate (from empty and from the previous release, `docs/TESTING.md`). | A rollback must work. |
   | Bypass, mode and hardening code follows the documented-block pattern: a comment block in the code plus an OPERATIONS section; dormant hardening carries `HARDENING(<name>)`. | D4.2. |
   | **Versions:** the first change to the backend, the console or the Android app after its last release bumps its version in the same change (`backend/pyproject.toml` + `uv lock`; `frontend/admin-web/package.json`; `frontend/client-android/gradle.properties`: `oc.versionCode` + 1, never reused, and `oc.versionName`). Later changes keep it unless they need a bigger bump. CI's `versions` job checks it against the latest `v*` tag. | A released build must never share a version with a different one; the tag only marks the stable release. |
   | Behaviour that the delta doesn't settle: stop and ask. | |
4. **Done** means the definition of done in `CLAUDE.md`, plus the task's own *Accept* line. Then
   the task is archived (§1.4).
5. **Report** to the maintainer: what changed, the checks and their results, anything skipped and
   why.

### 1.2 Planning new work

New work goes through the planning flow in `CLAUDE.md` (review or spec → decision delta →
plan). A new step is added to §3 with:

- an intro: what it delivers, which files it was planned from, the commit it was checked against;
- **P-*** planning defaults the maintainer can veto, numbered on from the last one (P-287 next);
- tasks `T<step>.<n>` in the format **Goal / Refs / Change / Tests / Docs / Accept**;
- a dependency line (`T19.1 → T19.2 → …`);
- one row per task in the tracker (§2), status `todo`.

Precedence when files disagree: **delta > plan > review/spec**. If this plan contradicts a delta
decision, the delta is right and the plan is fixed.

### 1.3 The tracker

Statuses: `todo` · `doing` · `blocked` · `built, acceptance open` · `done`. A row is updated in
the same change as its task. Notes say what was built and what is left; Android rows name the
build that ships them, "(build N / x.y.z)".

### 1.4 When a task is done

In the change that completes it (or when the maintainer accepts it, for `built, acceptance open`):

1. **Move** the task's text and its tracker row, unchanged, into today's archive
   `docs/archive/IMPLEMENTATION_PLAN_ARCHIVE_<YYYY-MM-DD>.md`. Create it if it doesn't exist yet,
   with a dated banner and a row in `docs/archive/README.md` and in §4 below; otherwise append to
   it (under the step's heading).
2. When a step's **last** task leaves, its intro, planning defaults and dependency line move too,
   so nothing of a finished step stays here.
3. Close the matching item in `TODO.md` (CLAUDE.md: TODO.md holds only pending work).

Nothing done stays in this file.

### 1.5 Finding an archived task

Code comments and docs cite tasks and defaults by id ("IMPLEMENTATION_PLAN T6.14", "P-56",
"plan §5"). Ids are never reused, so search the archives in §4 for them; the archive of
2026-12-12 holds steps 0–18 as they stood, including the old §5 (backlog, moved to TODO.md) and
§6 (finding coverage).

Verification commands: `docs/TESTING.md`.

---

## 2. Active tracker

Open tasks only, oldest step first. Full notes of earlier work: the 2026-12-12 archive.

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T7.11 | todo | The Vue console covers what the Flutter admin did (checked 2026-12-01). | Retire the Flutter admin (`frontend/admin/`) with the v1 clean-up after v3 (MARKETPLACE_DELTA Round 10). |
| T11.4 | built, acceptance open | Shopee credentials dev-only, code exchange from the console (2026-12-04). | On the server: a real Shopee code exchange, and whether Shopee accepts the console URL as `redirect`. |
| T11.6 | built, acceptance open | The workbook import (console and script, dry run = apply rolled back; 2026-12-04). | The maintainer's dry run on a copy of real data before the first apply; with T18.7's checks now. |
| T12.1 | built, acceptance open | A claim of an unknown SN asks Shopee for it alone (2026-12-04). | On the server: claim a made-up SN (404, one `shopee.claim_lookup` `found: false`); later, an order older than 2 days. |
| T13.8 | built, acceptance open (build 9 / 2.5.0) | The warehouse map on Android: Finder tray map, floor chips, labels (2026-12-04). | `WAREHOUSE_MAP` is on in production. The maintainer's UX acceptance, then the floor trial on the MT67 on device day 3. Not built: the optional *Full map* screen (MQ1). |
| T17.6 | doing | Console Finder tray docs (UX.md §3.6). | The maintainer's UX acceptance at both widths (best after the v1.0.0 deploy: v0.11.1 fixed the `/v2` proxy, v1.0.0 carries #74's map and layout fixes found on it); then archive the spec and delta. The TODO §5 item and the backlog row were removed on 2026-12-12 (built, only the acceptance waits). |
| T18.7 | built, acceptance open | Import: the `MarketPlace` column and the new row-numbered checks (2026-12-12). | The maintainer's dry run of the real workbook on the server. |
| T18.11 | blocked | — | MQ8: a real Tokopedia label, on device day 3. |
| T19.3 | built | 2026-12-12 | `services/order_times.py`; migration `bf4a8c6d0e35` (four nullable columns); both syncs store the times, `ready_at` once; payload `marketplace_created_at`, `paid_at`, `first_seen_at`, `ready_at`, `after_cutoff`; `/meta` `order_day_cutoff`; `ORDER_DAY_CUTOFF` (17:00); card *Our order created 14:05* with *After 17:00*. Contracts grew only. Full pytest with PostgreSQL (1277), migration gate, 318 Vitest. Waits for the server check after deploy (card time vs Seller Centre). |
| T19.5 | built | 2026-12-12 | Orders head on two rows per column (title, search, chips, *Sync orders* / couriers, toggle, counts; scans: title, tags, Export / select all, count), phone heads without a title row, Orders font sizes on the scale, slim list tab bar and one-line alerts (`oc-strip`). Firefox at 1600×750, Small: stack 141 px = 18.8 % without banners (target 20 %), about 173 px = 23 % with one (target 25 %; two: 206 px). Accepted on the operations monitor together with T19.6. |
| T19.7 | built | 2026-12-13 | Title bar from the prototype: app switcher (four tiles, Lora names, strip in the app colour), centred page title, phone crumb; nav groups carry their app; CRM parked placeholder (Customers); browser title *Bakingholic Console* / *[page] · [app]* (+ *(dev)*). 338 Vitest; Firefox at 1600, 900 and 390 px, light and dark, no page errors. Waits for the acceptance with T19.5/T19.6. |
| T19.6 | built | 2026-12-12 | Every page's fixed lengths (text, widths, gaps, paddings, margins, offsets ≥ 3 px; 28 files) as `calc(Npx * var(--oc-scale, 1))`; the two map components keep their computed geometry. All 12 pages checked in Firefox at 1600×750 and 390 px, no page errors. 318 Vitest. Accepted with T19.5 on the operations monitor and a phone; the spec and delta move to the archive then (they take any acceptance round first). |
| T20.1 | built | 2026-12-13 | `OverviewPage` frame (*Needs you now*, *Numbers*, the app's block, *Pages*), `/overview/oc|wms|crm|admin` first in each group, tiles open them, CRM holds its overview alone, Stock's `?tab=`, EN/ID page lines (drafts for the maintainer). |
| T20.2 | built | 2026-12-13 | Order Checker and Admin overviews from `lib/overview.ts`; the device grid with its actions moved to Admin's. |
| T20.3 | built | 2026-12-13 | WMS (the first five parts without a location, coverage, parts to record, items) and CRM (the parked note). |
| T20.4 | built | 2026-12-13 | The Dashboard: login requests, every app's alerts by rank, one card per app with *Open overview*; device grid and *Go to* removed. 348 Vitest, build, Firefox at 1600×750 and 390 px without page errors. Docs UX.md §3, SYSTEM_REFERENCE §12.3. Waits for the acceptance with step 19; then the spec and delta move to the archive. |
| T18.12 | doing | The v3 runbook section (DEPLOY_RUNBOOK §4 "v3"); a rollback no longer blocks the next deploy (2026-12-12). | The stages, each on the maintainer's go-ahead: SKUs and dry run, deploy with the sync off, connect, shadow, operators, on, scanner app 3.0.0 (build 11). |

---

## 3. Open tasks

### Step 18: Tokopedia and TikTok Shop orders (open part)

Planned 2026-12-11 (MARKETPLACE_DELTA rounds 1–10, findings F1–F40); T18.1–T18.6, T18.8–T18.10
and T18.13 are done and archived (2026-12-12), with the step's intro, planning defaults
**P-271–P-286** and dependency line. It ships in v3: backend 1.0.0, console 0.2.0, the scanner
app 3.0.0 (versionCode 11). The decision log `MARKETPLACE_DELTA.md` and
the findings `MARKETPLACE_SANDBOX_FINDINGS.md` stay active until MQ8 and the live observations
are settled.

**T18.7 Import checks** (built; acceptance open)
- Accept left: the maintainer's dry run of the real workbook on the server; what it reports is
  fixed in the workbook or becomes a follow-up.

**T18.11 Claiming from a Tokopedia label** (blocked: MQ8, device day 3)
- Goal: one scan of the label claims the order.
- Change: none if the label carries the order id as a barcode. Otherwise claiming also accepts a
  tracking number we have stored.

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

### Step 17: Console Finder tray (open part)

T17.1–T17.5 are done and archived (2026-12-12).

**T17.6 Close out**
- Goal: docs match the build; TODO and the tracker closed.
- Change: UX.md §3.6 as built, SYSTEM_REFERENCE (console Stock & finder), TODO.md §5 item and
  the backlog row "A map in the console" removed; the spec and delta moved to `docs/archive/`
  with a dated banner and a row in its README (planning flow step 6); the strings in EN and ID.
- Accept: ruff untouched, `npm run typecheck`, lint, Vitest, build and `check:api` green;
  both widths checked; the maintainer's UX acceptance.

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

### Earlier steps: acceptance and close-out left

Their full task text is in the 2026-12-12 archive; what is left is in §2.

- **T7.11** Retire the Flutter admin: with the v1 clean-up after v3.
- **T11.4** Shopee code exchange, **T11.6** workbook import, **T12.1** claim lookup: server checks.
- **T13.8** Android warehouse map: UX acceptance and the floor trial (device day 3).

---

## 4. Archives

| File | Holds |
|---|---|
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md) | The whole plan as it stood on 2026-12-12: working agreement of the time, planning decisions P-1–P-286, steps 0–18, finding and v2 decision coverage, the full tracker. Rows still open that day are marked *continued* and carried here. |
