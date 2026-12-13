# Implementation plan

This file holds **only the work that is planned and not done**: how the plan works (§1), the
active tracker (§2) and the open tasks (§3). A task leaves this file when it is done (§1.4).
Finished steps and tasks are in the dated archives (§4); pending work that isn't planned yet,
the backlog and open questions are in [TODO.md](../TODO.md).

Status (2026-12-13): steps 0–20 are planned; 19 and 20 are done and archived; everything still open is listed in §2. The next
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
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md) | Steps 19 (compact console and order fixes: T19.3, T19.5–T19.7) and 20 (overview pages and a new Dashboard: T20.1–T20.4), accepted 2026-12-13, with P-287–P-297 and their tracker rows. T19.1, T19.2, T19.4 are in the 2026-12-12 archive. |
