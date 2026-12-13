# Implementation plan

This file holds **only the work that is planned and not done**: how the plan works (§1), the
active tracker (§2) and the open tasks (§3). A task leaves this file when it is done (§1.4).
Finished steps and tasks are in the dated archives (§4); pending work that isn't planned yet,
the backlog and open questions are in [TODO.md](../TODO.md).

Status (2026-12-13): steps 0–21 are planned; 19 and 20 are done and archived; everything still open is listed in §2. The next
step is **22**, the next planning default **P-304**.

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
| T7.11 | built | The Vue console covers what the Flutter admin did (checked 2026-12-01); the Flutter admin removed by T21.2 (2026-12-13). | Closes with T21.2's acceptance. |
| T11.4 | built, acceptance open | Shopee credentials dev-only, code exchange from the console (2026-12-04). | On the server: a real Shopee code exchange, and whether Shopee accepts the console URL as `redirect`. |
| T11.6 | built, acceptance open | The workbook import (console and script, dry run = apply rolled back; 2026-12-04). | The maintainer's dry run on a copy of real data before the first apply; with T18.7's checks now. |
| T12.1 | built, acceptance open | A claim of an unknown SN asks Shopee for it alone (2026-12-04). | On the server: claim a made-up SN (404, one `shopee.claim_lookup` `found: false`); later, an order older than 2 days. |
| T13.8 | built, acceptance open (build 9 / 2.5.0) | The warehouse map on Android: Finder tray map, floor chips, labels (2026-12-04). | `WAREHOUSE_MAP` is on in production. The maintainer's UX acceptance, then the floor trial on the MT67 on device day 3. Not built: the optional *Full map* screen (MQ1). |
| T17.6 | doing | Console Finder tray docs (UX.md §3.6). | The maintainer's UX acceptance at both widths (best after the v1.0.0 deploy: v0.11.1 fixed the `/v2` proxy, v1.0.0 carries #74's map and layout fixes found on it); then archive the spec and delta. The TODO §5 item and the backlog row were removed on 2026-12-12 (built, only the acceptance waits). |
| T18.7 | built, acceptance open | Import: the `MarketPlace` column and the new row-numbered checks (2026-12-12). | The maintainer's dry run of the real workbook on the server. |
| T18.11 | blocked | — | MQ8: a real Tokopedia label, on device day 3. |
| T21.1 | built | The v1 operator API, registration, JWKS, the Flutter client and the v1 contract tests removed; `/ws` for console accounts; `client_contract` `{2, 2}`; backend 2.0.0 (2026-12-13). | Ships with T21.2 (the Flutter admin can't work without root `/orders` and JWKS). Acceptance with the step. |
| T21.2 | built | The Flutter admin removed (`frontend/admin` = Dockerfile + nginx), the console at `/`, `/console/*` → 301 and a self-removing Flutter service worker for one release, CI's Flutter job gone (2026-12-13). | Acceptance with the step; on the server, TikTok's Redirect URL changed (DEPLOY_RUNBOOK v2.0.0). |
| T21.3 | doing | Migration `c4a7e2f9d1b6`: CHECK an order or a task line, unique `(order_sn, sku)`, same-owner duplicates merged; v1 pool code, the duplicate merge, `move_pick_quantity`, `create_pick_item_entry` and the release script removed (2026-12-13). | The renames wait for the maintainer: the table also holds task picks, and app 3.0.0 reads `pick_item_entries_update` (see the step's P-301 note). |
| T21.4 | built | Backend: `config.API_VERSION` gone, `SERVER_VERSION` env name (`API_VERSION` still read with a warning); `api_version` documented as a permanent alias; scanner app 3.1.0 / build 12 shows `server_version` (`meta.serverLine`) (2026-12-13). | The Home screen at the MT67 size (only its server line changed); acceptance with the step. |
| T21.5 | waiting | — | Wave C: the old v3 names; starts when every scanner runs 3.0.0+ (delta Q6). |

---

## 3. Open tasks

### Step 21: v1 clean-up

[V1_CLEANUP_SPEC.md](V1_CLEANUP_SPEC.md) and [V1_CLEANUP_DELTA.md](V1_CLEANUP_DELTA.md) round 1,
checked against `dev` at `9a59472` (v1.0.0 deployed, stage 6 done). Removes what v1 left: the v1
operator API and its Flutter client, the Flutter admin (the console moves to `/`), the v1 shape of
the picks table, and the versioning leftovers; the old v3 names wait for every scanner to run
3.0.0 (T21.5). T21.1–T21.4 land on `chore/v1-cleanup` and go to `dev` as one PR and one release,
each task on the maintainer's go-ahead; T21.5 follows in a later release.

Planning defaults:

- **P-298** Versions (spec F7, delta): backend **2.0.0** (routes removed), scanner app **3.1.0** /
  versionCode 12 (T21.4). The console stays **0.4.0**: already raised for steps 19–20 and
  unreleased, and step 21 ships in the same release (the bump rule; corrected 2026-12-13, was
  0.5.0).
- **P-299** What stays at the root (Q3): `/auth/admin`, `/auth/refresh`, `/auth/logout`,
  `/auth/ws-token`, `/meta`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/ws`.
  `/ws` accepts console accounts only (permission `console`); anyone else's ticket is refused at
  the handshake like an invalid one. Everything else at the root that only v1 used goes (spec F2),
  JWKS included (Q9).
- **P-300** The console at `/` (Q4, Q5): Vite `base` `/`, nginx serves the console's `index.html`
  for every non-API path; `/console` and `/console/*` answer 301 to the same path without the
  prefix for this release (bookmarks, the TikTok Redirect URL hint), removed in a later one. The
  image keeps nginx and the console; the Flutter build stage goes. *Classic admin* leaves the
  account menu.
- **P-301 (revised 2026-12-13, built):** `order_sn NOT NULL` can't hold: task picks (T9.1,
  after R1.4) have no order. Instead CHECK exactly one of `order_sn` / `task_line_id` and a
  partial unique index on `(order_sn, sku)`. The renames below wait for the maintainer: the table
  holds task picks too, and the scanner app 3.0.0 reads `pick_item_entries_update` on `/v2/ws`
  (contract v2), so renaming the frame breaks every installed app.
- **P-301** (as planned) Picking migration (Q7, Q10, V2_PICKING_DELTA R1.4): rename `pick_item_entries` →
  `order_picks`; `order_sn` NOT NULL (the migration fails, changing nothing, if any row has NULL:
  Q7 counted 0); rows with the same `(order_sn, sku)` merge into the oldest (quantities added,
  stock allocations moved to it) only when owner and task line agree, otherwise the migration
  stops and names them; then unique `(order_sn, sku)`. Downgrade restores the name and drops the
  constraints (merged rows stay merged). The frame becomes `order_picks_update`.
- **P-302** T21.5 starts when the console's Devices page shows every active scanner on
  versionCode 11 or later (delta Q6); until then the old names keep answering.
- **P-303** `api_version` stays in `/meta` and `/v2/meta` as an alias of `server_version` (Q8),
  documented as permanent; `config.API_VERSION` goes and the dev override's environment name
  becomes `SERVER_VERSION` (`API_VERSION` still read, with a warning, for one release).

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

**T21.5 Wave C: the old v3 names** (waiting: P-302)
- Goal: the old names gone.
- Refs: T18.3, P-283, P-302, delta Q6.
- Change: `routers/old_names.py` and its 10 routes, `OLD_FRAME_NAMES`, the `/ws` command
  `get_shopee_orders`; `client_v2.json` loses the old paths (the one allowed shrink of contract
  v2, recorded in the delta). Backend 2.1.0 or with the release it lands in.
- Tests: the old paths answer 404; no `shopee_orders_update` frame is sent.
- Accept: definition of done; P-302's check by the maintainer.

Dependencies: T21.1 → T21.2 → T21.3 (the Flutter admin reads the old frame); T21.4 independent;
T21.5 after P-302.

### Step 18: Tokopedia and TikTok Shop orders (open part)

Planned 2026-12-11 (MARKETPLACE_DELTA rounds 1–10, findings F1–F40); T18.1–T18.6, T18.8–T18.10
and T18.13 are done and archived (2026-12-12), T18.12 (the switch-on) on 2026-12-13, with the step's intro, planning defaults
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

### Step 17: Console Finder tray (open part)

T17.1–T17.5 are done and archived (2026-12-12).

**T17.6 Close out**
- Goal: docs match the build; TODO and the tracker closed.
- Change: UX.md §3.6 as built, SYSTEM_REFERENCE (console Stock & finder), TODO.md §5 item and
  the backlog row "A map in the console" removed; the spec and delta moved to `docs/archive/`
  with a dated banner and a row in its README (planning flow step 6); the strings in EN and ID.
- Accept: ruff untouched, `npm run typecheck`, lint, Vitest, build and `check:api` green;
  both widths checked; the maintainer's UX acceptance.

### Earlier steps: acceptance and close-out left

Their full task text is in the 2026-12-12 archive; what is left is in §2.

- **T7.11** Retire the Flutter admin: planned as T21.2 (step 21).
- **T11.4** Shopee code exchange, **T11.6** workbook import, **T12.1** claim lookup: server checks.
- **T13.8** Android warehouse map: UX acceptance and the floor trial (device day 3).

---

## 4. Archives

| File | Holds |
|---|---|
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md) | The whole plan as it stood on 2026-12-12: working agreement of the time, planning decisions P-1–P-286, steps 0–18, finding and v2 decision coverage, the full tracker. Rows still open that day are marked *continued* and carried here. |
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md) | Steps 19 (compact console and order fixes: T19.3, T19.5–T19.7) and 20 (overview pages and a new Dashboard: T20.1–T20.4), accepted 2026-12-13, with P-287–P-297 and their tracker rows. T19.1, T19.2, T19.4 are in the 2026-12-12 archive. |
