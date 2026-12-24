# Implementation plan

This file holds **only the work that is planned and not done**: how the plan works (§1), the
active tracker (§2) and the open tasks (§3). A task leaves this file when it is done (§1.4).
Finished steps and tasks are in the dated archives (§4); pending work that isn't planned yet,
the backlog and open questions are in [TODO.md](../TODO.md).

Status (2026-12-21): steps 0–24 are planned; 19 and 20 are done and archived; everything still
open is listed in §2. The next step is **25**, the next planning default **P-340**.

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
- **P-*** planning defaults the maintainer can veto, numbered on from the last one (the next one is in the status line above);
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
| T11.4 | built, acceptance open | Shopee credentials dev-only, code exchange from the console (2026-12-04). | On the server: a real Shopee code exchange, and whether Shopee accepts the console URL as `redirect`. |
| T11.6 | built, acceptance open | The workbook import (console and script, dry run = apply rolled back; 2026-12-04). | The maintainer's dry run on a copy of real data before the first apply; with T18.7's checks now. |
| T12.1 | built, acceptance open | A claim of an unknown SN asks Shopee for it alone (2026-12-04). | On the server: claim a made-up SN (404, one `shopee.claim_lookup` `found: false`); later, an order older than 2 days. |
| T13.8 | built, acceptance open (build 9 / 2.5.0) | The warehouse map on Android: Finder tray map, floor chips, labels (2026-12-04). | `WAREHOUSE_MAP` is on in production. The maintainer's UX acceptance, then the floor trial on the MT67 on device day 3. Not built: the optional *Full map* screen (MQ1). |
| T17.6 | doing | Console Finder tray docs (UX.md §3.6). | The maintainer's UX acceptance at both widths (best after the v1.0.0 deploy: v0.11.1 fixed the `/v2` proxy, v1.0.0 carries #74's map and layout fixes found on it); then archive the spec and delta. The TODO §5 item and the backlog row were removed on 2026-12-12 (built, only the acceptance waits). |
| T18.7 | built, acceptance open | Import: the `MarketPlace` column and the new row-numbered checks (2026-12-12). | The maintainer's dry run of the real workbook on the server. |
| T18.11 | built, acceptance open | A claim also takes a stored package's tracking number (backend 2.1.0, app 3.1.1; 2026-12-19, MARKETPLACE_DELTA round 11). | On a device: claim a TikTok Shop and a Tokopedia regular label by either code. Instant / same-day TikTok and Tokopedia labels are still unknown (MQ8, device day 3). |
| T22.2 | built, acceptance open | `services/label_print.py` (`LABEL_PRINT` off / dry_run / cups, `lp` and `lpstat` on the host's CUPS, job id, `labels.print` log line), `cups-client` in the image, compose `extra_hosts`, `.env.example`; OPERATIONS "Label printers", DEPLOY_RUNBOOK draft, TESTING. | The maintainer's read of the setup notes; the host setup itself with T22.7. Setup notes corrected 2026-12-21: the queues stay shared on the LAN (LABEL_PRINTING_DELTA D33). |
| T22.3 | built, acceptance open | `routers/admin_labels.py` + `services/label_service.py` (config, locations, preview, render, print, queues), `Perm.LABELS_PRINT` for admin and dev, `queries.label_items` / `stock_locations`; route roles, OpenAPI, API.md, SYSTEM_REFERENCE §5 and §7.12. | Used by T22.5. |
| T22.4 | built, acceptance open | Migration `d5e8a1c3f7b2` (`console_fields`), `services/item_edit_service.py`, `GET`/`PATCH /admin/items/{sku}`, `DELETE …/console-fields/{field}` (`warehouse.import`), the import keeps owned fields and reports `console_owned_kept`; audited; PostgreSQL tests, migration gate. | Used by T22.6. |
| T22.7 | todo | — | Printer and floor acceptance on device day 3 (item stock measured, D26); close-out. `LABEL_PRINT=cups` waits for the marketplace label check (D34, SHIPPING_LABELS_SPEC §4). |
| T23.1 | built, acceptance open | `scan_input` accepts `camera` (backend 2.1.0); console radio *Camera* with a 3.2.0 note, a scan-input tag on the Devices table and cards (console 0.5.0) (2026-12-19). Console checked at 1440 and 390 px on a local seeded backend (2026-12-20): the *Kamera* option and its 3.2.0 note in the device settings dialog, the scan-input tag on the table and the cards. | The maintainer's acceptance; ships with the next server release (P-329). |
| T23.2 | built, acceptance open | CameraX 1.7.0 + zxing-cpp 3.2.2 (QR, Code 128), ARM ABIs (+x86_64 debug/rehearsal), `ScanInputKind.CAMERA`, `ScanEnding.CAMERA`, `chooseAimed`, `CameraRepeatRule`, `CAMERA` permission; app 3.2.0 / 15; instrumented `DecoderImagesTest` on synthetic labels; release APK 3.89 → 5.45 MB (2026-12-19). | The maintainer's look at the report. Real label photos: done (CAMERA_SCAN_DELTA round 5, 2026-12-21). They were checked locally and are not committed. |
| T23.3 | built, acceptance open | `CameraStrip` / `CameraSheet` over a swappable `CameraHost` (CameraX surface, permission); `ScanField` takes `input` (`LocalScanInput`) and `camera: CameraPresentation`, camera reads go through its gate as `ScanEnding.CAMERA`; 20 s idle pause, keyboard fold, stops under a tray, a dialog or when not resumed; flash, haptic, beep (`camera_beep`); permission ask and denied state; 12 Robolectric tests (2026-12-19). Release APK 6.29 MB. On `oc_phone`: permission ask, live strip, 20 s pause, fold with the keyboard and back after Back checked (2026-12-19). | Reading codes on the phone: the AVD's virtual camera repeats one frame timestamp, so CameraX analyses only its first frame (TESTING.md). The sheet seen on `oc_phone` (Picking, Finder) with T23.4 (2026-12-20). The phone install for reading: 2026-12-20, on the maintainer's check. |
| T23.4 | built, acceptance open | `SHEET` on Picking (3 fields) and the Finder, the strip elsewhere; Tasks pick places `ScanFieldStrip` above its SKU and quantity row (`stripHere = false`); hidden settings *Input: Scanner / Kamera* and *Bunyi saat kamera membaca* in the scanner test; the app frame pads for the keyboard (`appFrame()`, edge-to-edge Android 15); `ScanPrefsTest`, `CameraScreensTest` (keyboard inset, placed strip, settings); docs (UX §1.2, TESTING, CLAUDE.md, SYSTEM_REFERENCE §12.6) (2026-12-20). Checked on `oc_phone` (every scanning screen, the sheet, the fold with *Simpan scan* above the keyboard, the settings) and on the MT67 AVD on the scanner input (unchanged). | The keyboard rule on Android 15 itself (the AVDs are API 30): on the phone, T23.6. |
| T23.5 | built, acceptance open | A camera button in the enrollment field on a device with a camera (`FEATURE_CAMERA_ANY`), the sheet with `check = isEnrollQr`; unit and Compose UI tests; OPERATIONS "Enrolling a device", UX §2.2 (2026-12-20). The sheet opens and closes on `oc_phone`. | Enrolling from the console's QR: the AVD can't decode (TESTING.md), so on the phone (T23.6). |
| T23.6 | todo | First findings (2026-12-20, the maintainer on the itel): QR reads; Code 128 didn't; too close the camera can't focus. P-317 revised (1920×1080, 2× zoom, focus on the aiming line, the scanner test's frame report); `DecoderImagesTest` frames a label at 1080 and 720 px. Tuning the zoom and analysis size is pinned in TODO.md §5 (2026-12-21). | Device day on the itel A6611L, after T23.3–T23.5 (its screen is 720×1612 at 320 dpi, delta round 4). |
| T24.1 | built, acceptance open | `Perm.ROUTERS_ADMIN` (admin, dev) and `ROUTERS_VIEW` (no role), `permissions.routers_role`; `auth.service_keys` (migration `e7b3c9d1a5f8`), `queries/service_keys.py`, `services/service_key_service.py` (`require_service_scope`, one 401 for every refusal, per-address lockout, fails closed), `scripts.create_service_key` (create, list, revoke; audited); `/internal/` paths carry error codes. Unit and PostgreSQL tests. | Used by T24.3; the maintainer creates routers' key at T24.6. |
| T24.2 | built, acceptance open | `GET`/`POST /auth/handoff` in `routers/auth.py`, `services/handoff_service.py` (code stored under its SHA-256 for 60 s, per-user rate, `ROUTERS_CONSOLE_URL` must be http(s)), coded root path; `CONSOLE_ROOT` and `route_roles.json` grown; API.md, SYSTEM_REFERENCE §4.4 and §10, `.env.example`. | Used by T24.3 and T24.5. |
| T24.3 | built, acceptance open | `src/internal_app.py` (no background task, no singletons, docs off), `src/routers/internal/auth.py` (redeem, introspect), `handoff_service.redeem` / `introspect` / `session_status`, `queries.session_user` (read only, unexpired sessions only); unit and PostgreSQL tests; API.md internal section, SYSTEM_REFERENCE §3. | Run by `oc-internal` (T24.4). |
| T24.4 | built, acceptance open | `backend/compose.sister.yaml` (`oc-internal`: the server image running the internal app on 8001, only `database_url` and `redis_url`, logs to stdout, healthcheck on `/healthz`, networks `default` and external `sister-internal`); `settings_guard.enforce_internal_startup_rules` (no admin password needed); compose tests; merged `docker compose config` checked with dummy secrets; the image built and run under production rules for a redeem/introspect/logout pass (2026-12-21). OPERATIONS, DEPLOY_RUNBOOK draft, TESTING. | The runbook section read by the maintainer. CI has no compose-config job, so `docker compose config` with all four files stays a manual check. |
| T24.5 | built, acceptance open | "Open routers" first in the account menu (`AppShell.vue`, `lib/routersHandoff.ts`): shown when `GET /auth/handoff` says `available`; opens a blank tab before the request, sets `opener = null`, sends it to `url#code=…`, closes it on an error; console words for the new codes (id, en); `/auth/handoff` in the console's OpenAPI export and `schema.d.ts`. Console stays 0.5.0 (unreleased, P-330). Unit tests at desktop and phone width. | The maintainer's look at both widths with routers configured (T24.6). |
| T24.6 | todo | — | Acceptance with routers on the server after the combined release with step 23; close-out. |
| T25.1 | todo (draft plan) | TikTok harness: `ship`, `label --size --download`, Development Shop only (2026-12-21). | The maintainer's TikTok sandbox run; the Shopee fill-in sheet, then its harness commands; the findings. |
| T25.2 | todo (draft plan) | — | Waits for the plan to be final (S13, S14) and the go-ahead. |
| T25.3 | todo (draft plan) | — | Waits for S13, S14 and the go-ahead. |
| T25.4 | todo (draft plan) | — | After T25.2. |
| T25.5 | todo (draft plan) | — | After T25.3. |
| T25.6 | todo (draft plan) | — | Only if T25.1 shows the API gives the label (P-347). |
| T25.7 | todo (draft plan) | — | Acceptance after the release with step 25; close-out. |

---

## 3. Open tasks

### Step 25: Shipping labels from the marketplace, order views by status, item images

> **Draft (2026-12-24), opened as a draft PR.** The plan is final once **S13 and S14** (before
> planning) are answered and **T25.1's sandbox findings** are in; until then the P-* defaults
> below carry the delta's working defaults, and T25.6 may be reshaped or dropped by the
> findings. Nothing is implemented before the maintainer's go-ahead (planning flow step 5).

[SHIPPING_LABELS_SPEC.md](SHIPPING_LABELS_SPEC.md) (spec, checked against `dev` at `afbe94b`)
and [SHIPPING_LABELS_DELTA.md](SHIPPING_LABELS_DELTA.md) rounds 1–3 (D1–D15). The goal (D9): a
**label-printed state** kept by Order Checker, per package (D15), shown on the console's cards
like a claim. With it: ready-to-ship cards show the lines **as sold**, with the marketplace's
images, so the operations admin can decide whether to arrange shipment without opening the
seller console (D8); processed cards stay as today (D6); the two statuses are told apart by a
band on the right edge and sticky group headers (D7, D13). Console only (D1): the Android app
and its screens are unchanged. Arranging shipment from Order Checker is the next step (D11).
Branch `feat/shipping-labels` off `dev`, one PR, each task on the maintainer's go-ahead.

Planning defaults:

- **P-340** Versions: the backend is bumped to **2.2.0** (a feature; `dev` holds the unreleased
  2.1.1), the console to **0.6.0** (0.5.0 is released), Android unchanged. A migration (P-342).
- **P-341** `sold_lines` (spec §3.2, §3.3): an additive field on `ShopeeOrderResponse`,
  `[{name, variant, sku, qty, image_url}]`, one entry per stored order line (no BOM, no
  summing across listings), sent for every status. The model is shared with the operator app:
  the field is additive (`client_v2.json` grows, KNOWN_LIMITATIONS #8) and the app ignores it.
  Images are never proxied or stored by us; `image_url` is the stored marketplace URL or null.
- **P-342** Printed state (D12, D15): additive nullable columns on `marketplace.packages`:
  `label_printed_at timestamptz`, `label_printed_by text` (username, `cli` or null),
  `label_printed_via text` (`print`, `claim`, `manual`). Served per package on `info[]`
  (`label_printed_at`, `label_printed_via`) and as an order summary `label_printed`
  (`all` / `some` / `none` over **live** packages, `info[].live`). Unmarking clears the three.
- **P-343** Claims mark printed (D9, S14's working default): a claim by **tracking number**
  marks that package; a claim by **order number** marks every live package. An existing mark
  is kept (`via` and time unchanged). Releasing a claim doesn't unmark.
- **P-344** A printed package goes dead (S13's working default): the order shows **reprint**
  (`label_reprint: true`) while a dead or superseded package has a mark and some live package
  hasn't; it clears when every live package is printed or claimed.
- **P-345** Admin marking (D12): `PUT` / `DELETE /admin/orders/{order_sn}/packages/{package}/label-printed`
  (and an order-wide form for every live package), new `Perm.LABELS_MARK` for admin and dev,
  audited `order.label_printed` / `order.label_unprinted`. A reprint by Order Checker keeps the
  mark.
- **P-346** Console cards (D5, D7, D9, D10, D13): the view rule: ready to ship **and** not
  printed → sold lines with images, components one tap away (*Komponen*); printed, or
  processed → components as today. Left edge: worker colour (claimed, today's 4 px), else a
  grey 16 px strip with *printed; unclaimed* rotated 90° (printed, unclaimed), else nothing.
  Right edge: a 6 px band, hatched (`repeating-linear-gradient`) for ready to ship, plain for
  processed. Sticky group headers with counts in `FrozenPage`'s list. Thumbnail 48 px,
  `loading="lazy"`, `referrerpolicy="no-referrer"`, a same-size placeholder on error; a click
  opens it in a dialog.
- **P-347** Marketplace label printing (spec §3.1, D14), **only if T25.1 shows it works**: a
  processed package's label is fetched from the marketplace (TikTok
  `shipping_documents`, Shopee create → result → download), sent as PDF to a new CUPS driver
  queue `labels_ship` on the big Zebra (`LABEL_PRINT` gates it like step 22), and marks the
  package `via=print`. No arranging shipment (D11).

**T25.1 Sandbox findings (the maintainer runs them)**
- Goal: know, per marketplace and delivery type, whether the API gives a label at ready to ship
  or only after arranging, in what format and size, and how long it can be downloaded.
- Refs: spec §3.1, §4; delta D3, D4, round 3 correction; S1, S15; MQ8.
- Change: TikTok: the harness is ready (`ship`, `label --size --download`, Development Shop
  only). Shopee: harness commands (sign, `get_shipping_parameter`, `ship_order`,
  `get_tracking_number`, create / result / download document) once the fill-in sheet is filled,
  sandbox host only, offline tests. Findings into LABEL_PRINTING_FINDINGS §1–§3 in our own words;
  the sheet is deleted afterwards.
- Tests: the harness's offline tests (refusals, request shapes, https-only downloads).
- Docs: LABEL_PRINTING_FINDINGS; `tools/marketplace-sandbox/README.md`; a delta round with the
  answers to S15 and whether P-347 stays.
- Accept: the findings read by the maintainer; S1 and S15 decided.

**T25.2 Sold lines on the order (backend)**
- Goal: the console can show an order as sold, with images.
- Refs: D1, D5, D8; spec §3.2, §3.3; P-340, P-341.
- Change: `sold_lines` in `order_payload` from the stored `order_lines` (already loaded); the
  response model; versions bumped.
- Tests: Shopee and TikTok orders give their lines and image URLs; a bundle listing gives one
  sold line while `item_list` keeps its components; null image; `client_v2.json` grows
  additively only; OpenAPI regenerated.
- Docs: SYSTEM_REFERENCE §7.3; API.md.
- Accept: definition of done.

**T25.3 The label-printed state (backend)**
- Goal: Order Checker keeps, per package, whether its label is printed, and serves it.
- Refs: D9, D12, D15; S13, S14; P-342–P-345.
- Change: migration (three nullable columns, downgrade drops them); claims mark (P-343); the
  admin endpoints and permission (P-345); `label_printed` and `label_reprint` on the order,
  per package on `info[]`; the websocket update the console already listens to.
- Tests: both claim kinds in a split order; a re-arranged shipment (dead printed package, new
  unprinted one) gives `reprint`; marking and unmarking, permission, audit; superseded packages
  ignored for `label_printed`; the migration gate; PostgreSQL integration tests.
- Docs: SYSTEM_REFERENCE §2 (columns), §7 (claims), permissions; API.md; route roles.
- Accept: definition of done.

**T25.4 Ready-to-ship cards with sold lines and images (console)**
- Goal: an unprinted ready-to-ship card shows the order as the seller console does.
- Refs: D1, D5, D8, D10; P-346.
- Change: the view rule; a sold-line row with thumbnail and the enlarge dialog (one shared
  component, CODE_RULES); *Komponen* opens today's rows; words in id and en.
- Tests: unit tests for the view rule (ready / printed / processed) and the image fallback, at
  desktop and phone width.
- Docs: UX.md (Orders); SYSTEM_REFERENCE §12.3.
- Accept: the maintainer's look at both widths on a seeded mock (orders with images, a bundle,
  a missing image).

**T25.5 Printed and status strips, group headers, marking (console)**
- Goal: who / printed on the left edge, the status on the right, counts in sticky headers;
  the admin can mark or unmark a label.
- Refs: D7, D9, D13; P-344, P-345, P-346.
- Change: the strip styles beside `lib/workerColor.ts`; the hatched band; sticky headers with
  counts; *reprint* warning; a mark / unmark action on the card (admin, dev).
- Tests: unit tests for the strip states and the reprint warning; the action's permission.
- Docs: UX.md; SYSTEM_REFERENCE §12.3.
- Accept: D13: accepted once built, at both widths, in a long list.

**T25.6 Print a marketplace label from the console (only if T25.1 allows)**
- Goal: an admin prints a processed package's label on the big Zebra from its card.
- Refs: spec §3.1; D11, D12, D14; P-347.
- Change: the marketplace document calls in the backend (sandbox-tested first), the
  `labels_ship` queue in `label_print.py`, the print action; marks `via=print`.
- Tests: offline fakes of both marketplaces' document calls; the queue refused when
  `LABEL_PRINT` is off; marking.
- Docs: OPERATIONS "Label printers" (the driver queue, D14), SYSTEM_REFERENCE.
- Accept: a real print with T22.7's host setup; the label scans with a claim (T18.11 path).

**T25.7 Acceptance and close-out**
- Goal: the step is accepted on the server and closed.
- Refs: planning flow step 6.
- Change: none beyond docs.
- Tests: —
- Docs: SYSTEM_REFERENCE and guides brought up to date; the spec and delta archived with a
  dated banner; TODO.md items removed.
- Accept: the maintainer's acceptance after the release that carries step 25.

Dependencies: T25.1 → (S15, P-347) → T25.6. T25.2 → T25.4. T25.3 → T25.5. T25.2 and T25.3 can
start before T25.1 ends; T25.6 can't.

### Step 24: Unified login for sister services (routers)

[UNIFIED_LOGIN_SPEC.md](UNIFIED_LOGIN_SPEC.md) (review) and
[UNIFIED_LOGIN_DELTA.md](UNIFIED_LOGIN_DELTA.md) rounds 1–2 (U1–U9, Q-R1), from issue #100 and
routers' `docs/UNIFIED_LOGIN_SPEC.md` §9 (the shapes agreed with routers). Checked against `dev`
at `61ddeaa`. Lets order-checker's console users open routers' console without a second login
(a one-time code handoff), lets routers learn within 60 s that such a login has ended
(introspection), and adds hashed service keys and an internal-only container that serves both.
No order-checker token reaches routers; the JWKS stays removed. Built **in parallel with step 23**
and released **together with it** (round 2). Branch `feat/unified-login` off `dev`, one PR, each
task on the maintainer's go-ahead. The operator app and contract v2 are unchanged (spec F7).

Planning defaults:

- **P-330** Versions: the bump rule. The backend stays at the unreleased 2.1.0 if that is still
  the version on `dev`; the console is bumped by T24.5 if it has been released since; Android
  unchanged. The combined release with step 23 settles the numbers (U9).
- **P-331** Permissions (U1, Q-R1): `Perm.ROUTERS_ADMIN` (`routers.admin`) for `admin` and `dev`;
  `Perm.ROUTERS_VIEW` (`routers.view`) defined and given to no role. `routers_role` is `"admin"`
  when the user has `routers.admin`, else `"view"` with `routers.view`, else none.
- **P-332** Service keys (spec F3, U3): table `auth.service_keys` (`id` text PK, 12 random
  base32 characters; `name` indexed, not unique (see the end of this default); `secret_hash` (SHA-256 hex of a 32-byte random secret);
  `audience`; `scopes text[]`; `created_at`, `last_used_at`, `revoked_at`). Key format
  `ocs_<id>.<secret>`, sent as `Authorization: Bearer`; looked up by `id`, compared with
  `hmac.compare_digest`. Scopes: `auth.handoff.redeem`, `auth.introspect`, `routes.read`
  (reserved, U7). `last_used_at` is written at most once a minute. Several live keys per name
  are allowed, so rotation can overlap.
- **P-333** CLI (U3): `scripts.create_service_key --name --audience --scope …` prints the key
  once and never stores the secret; `--revoke <id>` and `--list` (no secrets). Audited
  `service_key.create` / `service_key.revoke`, actor `cli`, target the key id.
- **P-334** Handoff (spec F5, U4, U5): `POST /auth/handoff` (console token, a routers permission)
  stores `{username, sid, aud, issued_at}` under `sso_code:<sha256(code)>` for 60 s and answers
  `{code, expires_in, url}`. `GET /auth/handoff` answers `{available}` (the user has a routers
  permission **and** `ROUTERS_CONSOLE_URL` is set), which the console uses to show the menu
  item. Config: `ROUTERS_CONSOLE_URL` (unset = off) and `ROUTERS_AUDIENCE` (default
  `routers.bakingholic:<APP_ENV>`).
- **P-335** Internal app (spec F1, U2): `src/internal_app.py`, a FastAPI app with only
  `src/routers/internal/` (`/internal/auth/handoff/redeem`, `/internal/auth/introspect`) and
  `/healthz`. Its lifespan runs `enforce_startup_rules()` only, with **no background tasks** (no
  key rotation, syncs or sweepers). Docs and OpenAPI are off. Compose service `oc-internal`: the
  server image, `uvicorn src.internal_app:app --host 0.0.0.0 --port 8001`, no migrations, no
  published port, on `default` and `sister-internal` only (`compose.sister.yaml`).
- **P-336** Rate limits and Redis keys (U6): `svc_auth_fail:<ip>` (10 a minute, then 429 for
  5 min), `svc_redeem_fail:<key id>` (30 a minute), `handoff_rate:<username>` (5 a minute).
  Service-key paths **fail closed** when Redis is down (503); handoff answers 503
  `handoff_unavailable`.
- **P-337** Read-only session check (spec F2, F6): `queries.session_status(sub, sid)` with the
  same join as `get_user_for_session` but no writes. Introspect answers
  `{active, routers_role}` only; every negative case is `{active: false, routers_role: null}`.

**T24.1 Permissions and service keys**
- Goal: order-checker can issue, check and revoke scoped service keys; the routers permissions
  exist.
- Refs: delta U1, U3, U6, Q-R1; spec F3; P-331, P-332, P-333, P-336.
- Change: the two permissions; migration and model for `auth.service_keys`; queries; the
  service-key dependency `require_service_scope(scope)` (parse, look up, compare, scope,
  revoked, rate limit, `last_used_at`); `scripts.create_service_key` with audit.
- Tests: no role has `routers.view`, admin and dev have `routers.admin`; key parse errors, an
  unknown id, a wrong secret, a revoked key and a missing scope all answer 401
  `invalid_service_key` (the shapes agreed with routers have no 403); the rate limit and Redis down (fail closed); the CLI
  creates, lists without secrets, revokes, audits; the migration gate. PostgreSQL integration
  tests.
- Docs: SYSTEM_REFERENCE §2 (`auth.service_keys`), §4.4 (the Redis keys), permissions;
  OPERATIONS "Service keys" (create, hand to routers' `.secrets/`, rotate with two live keys,
  revoke).
- Accept: definition of done.

**T24.2 Handoff**
- Goal: a console user with a routers permission gets a one-time code for routers.
- Refs: delta U4, U5, U6; spec F4, F5; P-334, P-336.
- Change: `POST` and `GET /auth/handoff` in `routers/auth.py`; the code store in a small
  manager beside `ticket_manager.py`; config in `config.py` and `.env.example`.
- Tests: 403 `routers_not_allowed` for a client, 200 for admin and dev; `available` false
  without the URL; the stored value and its 60 s TTL; the rate limit; Redis down → 503;
  `CONSOLE_ROOT` in `tests/test_v2_routes.py` and `route_roles.json` grow.
- Docs: SYSTEM_REFERENCE §10 (root routes), API.md; `openapi/` regenerated.
- Accept: definition of done.

**T24.3 Internal app: redeem and introspect**
- Goal: routers' backend can redeem a code and check a session, and only through the internal
  app.
- Refs: delta U2, U7; spec F1, F2, F4, F6, §5; P-335, P-337.
- Change: `src/internal_app.py`, `src/routers/internal/`, `queries.session_status`.
- Tests: redeem answers `{sub, sid, lang, routers_role}` once; a second use, after 60 s, a wrong
  audience, after logout and after losing the permission → 400 `invalid_code`; introspect for
  every negative case and that it writes nothing (`last_seen_at` unchanged); `"view"` from a
  role patched to hold only `routers.view`; the main app (`src.main:app`) has no `/internal/*`
  route and the internal app has nothing else; the internal app starts no background task.
  PostgreSQL integration tests.
- Docs: SYSTEM_REFERENCE §3 (a second process: what it runs and what it doesn't), API.md
  (internal API, its own section).
- Accept: definition of done.

**T24.4 The `oc-internal` container and the shared network**
- Goal: routers reaches the internal app at `http://oc-internal:8001` and nothing else of
  order-checker.
- Refs: delta U2, U8; P-335.
- Change: `backend/compose.sister.yaml` (service `oc-internal`, network `sister-internal`
  `external: true`), its healthcheck.
- Tests: `test_compose_overrides.py`: `oc-internal` publishes no port, is not on `tunnel`, is on
  `default` and `sister-internal`; `server` is not on `sister-internal`; the network is
  external. `docker compose config` with all overrides in CI's compose check.
- Docs: OPERATIONS (the network, created once with `docker network create --internal
  sister-internal`; the deploy command with the fourth file), DEPLOY_RUNBOOK section for the
  combined release, TESTING.
- Accept: definition of done; the runbook section read by the maintainer.

**T24.5 Console: "Open routers"**
- Goal: the console opens routers already logged in.
- Refs: delta U4; spec F5; P-334.
- Change: an "Open routers" item in `AppShell.vue`'s account menu when `GET /auth/handoff`
  says `available`; on click, `POST /auth/handoff` and open `url + "#code=" + code` in a new
  tab; errors as a toast. Console version per P-330.
- Tests: shown and hidden by `available`; the opened URL; 403 and 503 messages. Checked at both
  widths (UX §1.3).
- Docs: UX.md (the account menu), SYSTEM_REFERENCE console section.
- Accept: definition of done.

**T24.6 Acceptance with routers; close-out**
- Goal: the login works end to end on the server; the step closed.
- Refs: delta U8, U9; routers' plan T2.4.
- Change: fixes the acceptance shows; the spec and delta moved to `docs/archive/` with banners
  and README rows (planning flow step 6); issue #100 closed on the maintainer's word.
- Tests: whatever the fixes need.
- Accept: on the server, after the combined release with step 23: an admin opens routers from
  the console without a second login; logging out in order-checker ends the routers session
  within about 60 s; with `oc-internal` stopped, routers' own login still works; `api.<domain>`
  and the LAN port answer 404 for `/internal/auth/introspect`.

Dependencies: T24.1 → T24.2 → T24.3 → T24.4; T24.2 → T24.5; T24.6 last (with routers' T2.4).
Independent of step 23.

### Step 23: Camera scanning and the phone layout

[CAMERA_SCAN_SPEC.md](CAMERA_SCAN_SPEC.md) and [CAMERA_SCAN_DELTA.md](CAMERA_SCAN_DELTA.md)
rounds 1–2 (2026-12-19), checked against `dev` at `5097241` (v2.0.0 released; app 3.1.0 /
versionCode 12). Adds a **camera** scan input next to the wedge for operations phones (the itel
A6611L, Android 15): chosen per device, read with CameraX + `zxing-cpp`, shown as a viewfinder
strip or a full-screen scan sheet depending on the screen, feeding the same `ScanField` path as
the wedge. The MT67 on `wedge` doesn't change. Step 22 (label printing) is planned on
`feat/labels`; this step doesn't depend on it.

Planning defaults:

- **P-314** Versions (spec F8, delta Q10): app **3.2.0** / versionCode **15** (3.1.1 / 13 and
  3.1.2 / 14 are on unmerged branches; if one of them is released first, 3.2.0 / 15 still holds).
  Backend and console: a minor each, or nothing more if T23.1 lands in a release that already
  raised them (backend 2.1.0 and console 0.4.1 / 0.5.0 are raised on unmerged branches).
- **P-315** Dependencies (delta Q2, new runtime dependencies approved): CameraX
  (`camera-core`, `camera-camera2`, `camera-lifecycle`, and either `camera-compose` or
  `camera-view`, whichever the current docs recommend for Compose when T23.2 starts) and the
  `zxing-cpp` Android wrapper, each pinned in `gradle/libs.versions.toml` at its latest stable
  when the task starts. The reader's formats are **QR and Code 128 only** (delta Q11): one line
  to change later.
- **P-316** ABIs: the release APK carries `arm64-v8a` and `armeabi-v7a` (`abiFilters`); the
  debug build adds `x86_64` for the AVDs. T23.2's report gives the APK size before and after.
- **P-317** Analysis: CameraX `ImageAnalysis` at about 1920×1080 (was 1280×720 until the
  2026-12-20 finding below), `STRATEGY_KEEP_ONLY_LATEST`, the Y plane passed as luminance,
  decoding on one background executor (low-end chip, delta round 1). The camera zooms 2× and
  focuses on the aiming line when it starts and on a tap. *Finding on the itel (2026-12-20):*
  QR read, Code 128 didn't, and the camera can't focus with the label too close. At 720 px across
  a tracking Code 128 (about 2 px per bar needed) had to fill most of the frame, closer than the
  camera focuses; 1080 px and the 2× zoom let it be held about 3× farther. The hidden scanner test
  shows each frame's report and offers 1×/1.5×/2×/3× to tune this on the device. The **aiming line** (delta Q8) is the horizontal centre line of what the preview
  shows: a code counts only if its box crosses it; of several, the one whose centre is nearest
  the preview's centre.
- **P-318** Camera repeat rule (spec F2): a value isn't read again while it stays in view, nor
  within **2 s** after it was last seen. It sits before `ScanGate`, whose 300 ms rule and busy
  refusal stay as they are.
- **P-319** Presentation per screen (delta Q7, Q7a): a `ScanField` parameter
  `camera: CameraPresentation` (`STRIP` / `SHEET`). **Strip:** Outbound, Stockkeeping (every
  step), Tasks (count and pick task), scanner test. **Sheet:** Picking (order scan, SKU, list
  search), Finder. It only matters when the device's input is `CAMERA`; on `WEDGE` the field is
  exactly as today.
- **P-320** Strip: at the top of the screen above the scan field, 30 % of the screen height
  (at least 160 dp), with the aiming line, torch and pause buttons. The camera stops after
  **20 s** without a read (delta Q7), the strip keeps its last frame with *Tap to scan*; a tap
  resumes. It folds while the soft keyboard is open (`WindowInsets.ime` visible) and stops the
  camera while the app isn't resumed, a dialog is open, or a `TrayPanel` covers the screen.
- **P-321** Sheet: the field shows a camera button; a tap opens the camera full screen (aiming
  line, torch, ✕). One read closes it and submits; ✕ or Back closes it without a read. No idle
  pause (the camera runs only while it is open).
- **P-322** Feedback (delta Q6): a read flashes the frame green, gives the existing haptic tick
  and a short beep (`ToneGenerator`); a refused read (busy, wrong shape) flashes orange with
  the line under the field as now. Hidden settings gain *Camera beep* (on by default,
  DataStore `camera_beep`).
- **P-323** Permission (spec F7): `CAMERA` with `uses-feature android.hardware.camera
  required=false`. Asked the first time a strip, sheet or the enrollment camera opens, with one
  line saying why. Denied: *Camera not allowed* and a button to the app's Android settings;
  **Type** still works.
- **P-324** Choosing the input (delta Q3): `scan_input` = `camera`, pushed from the console or
  set in the hidden settings (*Scan input: Scanner / Camera*), applied like the other pushed
  settings today (`DeviceConfigSync`). Nothing is auto-detected; the default stays `wedge`.
- **P-325** Enrollment (spec F6): a camera button beside the enrollment field on any device with
  a camera (`FEATURE_CAMERA_ANY`), whatever its scan input. It opens the sheet; a value that
  doesn't start with `oc-enroll:` is refused with a line and the sheet stays open.
- **P-326** Phone AVD (delta Q1a, confirmed in round 4): **720×1612 at 320 dpi** (360×806 dp),
  gesture navigation, named `oc_phone`, beside the MT67 AVD, the phone's own size. Every camera screen is checked on both AVDs (the MT67 one on `wedge`:
  no visible change); the AVD's virtual scene camera shows a QR and a Code 128 label.
- **P-327** Home (delta round 3, Q5): **no change.** The buttons stay centred vertically
  (`HomeMenu` in `Shell.kt`), capped at 72 dp, so a tall phone shows them in the middle.
- **P-328** Tests (spec F9): the Compose UI tests use Robolectric + `ui-test-junit4` from
  `feat/history-shipped-orders` (11ecce1), so T23.3 starts after that branch is on `dev`. The
  decoder is native, so its image test is an **instrumented** test (`app/src/androidTest`, the
  test-only `androidx.test` runner and `ext-junit`) over the synthetic labels in its assets, and
  a library swap is measured on the same set. *Revised (delta round 5, 2026-12-21):* the
  maintainer's real label photos are checked locally and never committed. They are not added
  to the image set.
- **P-329** Branches and releases (delta Q10): this spec, delta and plan go to `dev` as a docs
  PR first. T23.1 lands with the next server release; T23.2–T23.5 go out together as app
  3.2.0 after it. Implementation on `feat/camera-scan` from `dev`, one task at a time on the
  maintainer's go-ahead.

**T23.1 Server and console: the `camera` input** (built, acceptance open)
- Goal: a device can be set to camera input from the console, and the Devices list shows it.
- Refs: spec S3, F6, F8; delta Q3, Q4; P-314, P-324.
- Change: `scan_input: Optional[Literal["wedge", "camera"]]` in `DeviceConfigSettings` and
  `DeviceConfigResponse` (`backend/src/models.py`); no migration (settings are JSON in the
  device's `config`, validated through the model). Regenerate `openapi/{v2,admin}.json` and the
  console's `schema.d.ts`. Console: the device settings radio gains *Camera*
  (`DeviceSettingsDialog.vue`, `lib/devices.ts`); the Devices list shows the input kind beside
  the device, both layouts (cards below 768 px); i18n `en`, `id`.
- Tests: backend: settings accept and return `camera`, reject another value; the contract test
  passes with `client_v2.json` unchanged (it doesn't list the values; if the snapshot changes,
  it may only grow). Console: `devices.test.ts` round-trips `camera`; the list shows it.
- Docs: SYSTEM_REFERENCE (device settings), API.md, UX.md (console Devices).
- Accept: definition of done; console checked at both widths.

**T23.2 App: camera input core (no screens)** (built, acceptance open)
- Goal: the app knows the camera input and can turn a camera frame into one chosen code.
- Refs: spec F1, F2, F4, F7; delta Q2, Q8, Q11; P-314–P-318, P-323, P-328.
- Change: the CameraX and `zxing-cpp` dependencies and ABI filters; `ScanInputKind.CAMERA`
  (parsing `camera`; unknown values still `WEDGE`) and `ScanEnding.CAMERA` (scanner test
  label); `BarcodeDecoder` (frame in, codes with format, text and box out) with a `zxing-cpp`
  implementation reading QR and Code 128; `chooseAimed(codes, preview)` and the camera repeat
  rule in plain Kotlin; `CAMERA` permission and `uses-feature`. App 3.2.0 / 15.
- Tests: unit: the aiming-line choice (none, one, two crossing, off-line codes ignored), the
  repeat rule (in view, 2 s after, a different value at once), parsing `camera`, the config
  sync storing it. Instrumented: the decoder reads every photo in the set with the right format
  and text (run on the AVD).
- Docs: TESTING.md (instrumented test, the label photo set), SYSTEM_REFERENCE (scan input).
- Accept: definition of done; the app's checks; APK size before and after in the report.

**T23.3 App: the strip, the sheet and `ScanField`** (built, acceptance open)
- Goal: on a camera device every `ScanField` reads from the camera, the way its screen asks.
- Refs: spec F2, F3, F7; delta Q6, Q7; P-319–P-323, P-328.
- Change: `CameraStrip` and `CameraSheet` composables over the T23.2 core; `ScanField` takes
  the device's input kind and `camera: CameraPresentation` and, on `CAMERA`, submits a read as
  `submit(raw, ScanEnding.CAMERA)` through `ScanGate` (busy refusal, feedback lines, `keepText`,
  refocus unchanged); the strip's idle pause, keyboard fold and stop rules (P-320); the sheet
  (P-321); feedback and *Camera beep* (P-322); the permission flow and denied state (P-323).
  The wedge keeps working on a camera device (a Bluetooth scanner).
  Colours and text roles come from `ui/AppStyle.kt` (`AppColors`, `AppText`; CODE_RULES §2.4 on
  `feat/history-shipped-orders` 8da5df2, enforced by `StyleRulesTest`): no `Color(0x…)` or
  `fontSize =` in the camera composables.
- Tests: Compose UI (Robolectric): the strip folds while the keyboard is open, pauses under a
  `TrayPanel`, shows *Tap to scan* after 20 s (test clock), shows the denied state; the sheet
  closes on a read and on ✕ without one; a `WEDGE` field renders no camera. Unit: a camera read
  goes through the same gate and busy rules as a wedge scan.
- Docs: UX.md §1.2 (camera input, both presentations), SYSTEM_REFERENCE.
- Accept: definition of done; the app's checks; the strip and sheet on the phone AVD with the
  virtual scene camera.

**T23.4 App: screens, hidden settings and the phone layout** (built, acceptance open)
- Goal: every scanning screen works on a phone, with the presentation decided per screen.
- Refs: spec F5, F6; delta Q7, Q7a, Q9, round 3; P-319, P-324, P-326, P-327.
- Change: each `ScanField` gets its presentation (P-319); hidden settings gain *Scan input:
  Scanner / Camera* and *Camera beep*; Home unchanged (P-327); on each scanning
  screen the primary action (Submit, Confirm, *Count N*) stays above the open keyboard
  (`imePadding` where the edge-to-edge window doesn't resize); the phone AVD (P-326).
- Tests: unit for the hidden settings storing both values; Compose UI: a scanning screen's
  primary action is shown with the keyboard open.
- Docs: TESTING.md (the `oc_phone` AVD), UX.md §1.2 (second target size, phone rules from spec
  F5), CLAUDE.md's AVD line (both sizes).
- Accept: definition of done; every scanning screen checked on both AVDs (the MT67 one on
  `wedge`: no visible change); the AVDs left running with what they show (CLAUDE.md).

**T23.5 App: enrollment by camera** (built, acceptance open)
- Goal: a new phone enrolls by scanning the console's QR, without typing.
- Refs: spec S1, F6; P-325.
- Change: a camera button in `ui/EnrollSection.kt` opening the sheet; only `oc-enroll:` values
  are submitted.
- Tests: unit for the value check; Compose UI: the button shows only with a camera, a wrong
  value keeps the sheet open with a line, a right one submits.
- Docs: OPERATIONS (enrolling a phone), UX.md.
- Accept: definition of done; enrollment from the console's screen into the phone AVD's virtual
  camera.

**T23.6 Device day on the phone** (after T23.3–T23.5; the screen size is known, delta round 4)
- Goal: camera scanning accepted on the real itel A6611L.
- Refs: spec F9; delta Q1a, Q7; P-326.
- Change: none planned; findings become fixes or delta rounds. (The phone AVD already has the
  real size, delta round 4.)
- Tests: on the phone, in the warehouse light: enroll by QR; each label kind in spec S5; our
  item and location labels (step 22); a shift of Outbound for heat, battery and reads per
  second; strip vs sheet per screen as the operators prefer it (delta Q7's "try").
- Docs: a delta round with the results; TODO.md §3 items closed.
- Accept: the maintainer's.

Dependencies: T23.1 independent (server release); T23.2 → T23.3 → T23.4 and T23.5; T23.3 also
needs `feat/history-shipped-orders` (Robolectric) on `dev`; T23.6 after T23.1 is deployed and
3.2.0 is installed on the phone.

### Step 22: Item, carton and location labels

[LABEL_PRINTING_SPEC.md](LABEL_PRINTING_SPEC.md) (review) and
[LABEL_PRINTING_DELTA.md](LABEL_PRINTING_DELTA.md) rounds 1–3 (decisions D1–D23), from the
maintainer's starter spec and proof of concept in [label-printing/](label-printing/); checked
against `dev` at `c746bc2`. Generates item, carton and location labels from the item master and
the stored locations, previews them in the console and prints them as ZPL to the two USB Zebra
ZD230s through CUPS on the server's host (or as a PDF download). Adds editing of the label
fields of an item, with the import skipping fields the console owns. Not in release v2.0.0.
Branch `feat/labels` off `dev`, one PR, each task on the maintainer's go-ahead. The operator
app and its contracts are unchanged (spec R11).

Planning defaults:

- **P-304** Versions: backend **2.1.0** and console **0.5.0** if v2.0.0 is released before this
  lands (the bump rule otherwise). Android unchanged.
- **P-305** Code layout: `backend/src/domain/labels/` holds the layout model, the text fitting, the
  renderers (`svg.py`, `pdf.py` (stdlib, from the PoC), `zpl.py`) and the versioned config
  `templates.json` (per label type: elements, sizes, on/off fields, code type and payload
  template, presets) and `stocks.json` (per stock: size, columns, gaps, dpi 203, `^MT` mode,
  darkness, speed, the CUPS queue). `services/label_service.py` fills a layout from the data;
  `routers/admin_labels.py` serves it. Config is read-only on the server; the console edits a
  copy for the current preview and offers it as a JSON download to commit (spec R9). No table.
- **P-306** Stocks (D6, D8, D15): `small` (item stock, 2 across, thermal transfer `^MTT`, size
  from Q1, default 48 x 25 mm with a 4 mm gap; *measured 50 x 20 mm, 3 mm gap, delta D26*) and `big` (100 x 150 mm, direct thermal `^MTD`).
  Item and location labels default to `small`, carton labels to `big`; any type may use either.
  *Delta round 4 (D24):* one stock per type, the other layouts are removed.
- **P-307** Code payload (D2, D22): a template per label type, default `{sku}` (location labels:
  `{location}`), preset `access` = `{sku}*{qty}*{uom}***`. Code type QR, Code 128 or both (D5).
  Values are checked before they reach a payload: a value holding `*` (or anything outside
  printable ASCII) refuses the label with a message, rather than changing what scans.
- **P-308** Text fitting (D18, starter D2): one step, in the layout, with fixed Helvetica metrics:
  shrink to the element's minimum size, then wrap to `max_lines`, then cut with "…" and a warning
  in the preview. Every renderer draws the lines it is given; ZPL places each line with its own
  `^FO` / `^A0` (font 0 at the computed height) and uses `^FB` only to centre or right-align a
  single line, never to wrap, so preview and print break lines at the same places. Raster `^GFA` only if T22.7 shows the difference matters.
- **P-309** Print path (D10): CUPS on the host. Two raw queues `labels_small`, `labels_big` whose
  device URIs name the printer's serial number; CUPS listens on localhost and the Compose network's
  gateway only, and allows only those. The container reaches it as `host.docker.internal:631`
  (`extra_hosts: host-gateway`). `LABEL_PRINT` = `off` (default: preview and download only),
  `dry_run` (writes the job to `/app/data/labels/`) or `cups`; `LABEL_CUPS_SERVER` defaults to
  `host.docker.internal:631`. Documented-block pattern (§1.1) with an OPERATIONS section.
- **P-310** The CUPS client: Debian's `cups-client` in the image, for `lp -h` and `lpstat -h`
  (accepted 2026-12-13).
- **P-311** Permissions (D12): `labels.print` (new; admin and dev) for every `/admin/labels`
  route. Item editing (D16) uses `warehouse.import`, which already governs item data.
- **P-312** Console-owned fields (D16, D20, D21): `warehouse.items.console_fields text[] NOT NULL
  DEFAULT '{}'` (additive migration). `PATCH /admin/items/{sku}` changes any of the eight fields
  of D20 and adds them to it; `DELETE /admin/items/{sku}/console-fields/{field}` hands one back
  (the value stays until the next import). The import's upsert keeps an owned field
  (`CASE WHEN '<field>' = ANY(items.console_fields) THEN items.<field> ELSE excluded.<field>`)
  and its report (dry run included) lists each value it kept. Audited `item.edit` and
  `item.console_field.release`, with before and after. No live update frame.
- **P-313** Print log (D14): `labels.print` log line per job (actor, type, stock, target, SKUs or
  locations, label count, CUPS job id or the dry-run file); no table. Text from the item master
  is sanitised once (`^`, `~`, control characters, length caps; LP6) before any renderer.

**T22.2 Print path**
- Goal: a rendered job reaches the right Zebra, or a file in dry run, with a job id.
- Refs: findings LP1–LP10; delta D8, D10, D14, D15; P-309, P-310, P-313.
- Change: `label_service.print_job` (ZPL to the stock's queue with `lp -h … -o raw`, job id from
  the answer; queue state from `lpstat`), `LABEL_PRINT` and `LABEL_CUPS_SERVER` in `config.py`
  and `.env.example`, compose `extra_hosts`, the image's CUPS client (P-310), the log line.
- Tests: `off` refuses printing, `dry_run` writes the file, `cups` builds the right `lp` call
  (subprocess faked) and surfaces a CUPS error as 502 with its message; queue names per stock.
- Docs: OPERATIONS "Label printers" (host CUPS: packages, the two raw queues by serial URI,
  `Listen` and `Allow` for the bridge only, firewall unchanged, calibration `~JC`, ribbon, a test
  print per queue), DEPLOY_RUNBOOK section for the release that carries it, TESTING (dry run).
- Accept: definition of done; the setup notes read through by the maintainer.

**T22.3 Labels API**
- Goal: the console can list, preview, download and print labels.
- Refs: spec R5, R9; delta D12, D13, D19; P-305, P-311.
- Change: `Perm.LABELS_PRINT` for admin and dev; `routers/admin_labels.py`: `GET
  /admin/labels/config` (templates, stocks, presets, whether printing is on), `GET
  /admin/labels/locations` (distinct stored locations with their cluster label), `POST
  /admin/labels/preview` (SVG per label row, warnings), `POST /admin/labels/render` (`pdf` or
  `zpl` download), `POST /admin/labels/print` (target stock, copies; answers the job id). Items
  come from `GET /items/find` (D19). The request may carry an edited template and stock (preview
  only, P-305).
- Tests: route roles (`route_roles.json` grows), each route, 403 without `labels.print`, unknown
  SKU or location, preview warnings, print in each `LABEL_PRINT` mode.
- Docs: API.md; `openapi/admin.json` regenerated.
- Accept: definition of done.

**T22.4 Item editing and console-owned fields**
- Goal: the eight label fields can be edited in the console and survive the next import.
- Refs: delta D7, D16, D20, D21, D23; P-311, P-312.
- Change: migration (`console_fields`), `PATCH /admin/items/{sku}`, `DELETE
  /admin/items/{sku}/console-fields/{field}`, the import's upsert and report, audit entries;
  item responses carry `console_fields`.
- Tests: edit and audit; validation (unknown field, unknown SKU 404, `qty_per_pack` a number);
  an import after an edit keeps the owned value and reports it, in dry run and apply; hand-back
  lets the next import overwrite; the migration gate. PostgreSQL integration tests for the upsert.
- Docs: SYSTEM_REFERENCE §2 (`warehouse.items`) and the import section, API.md, OPERATIONS
  (import report).
- Accept: definition of done.

**T22.7 Printer and floor acceptance; close-out**
- Goal: real labels on both Zebras, scanned on the floor; the step closed.
- Refs: delta Q1, D5, D15; starter spec §10.
- Change: `~JC` calibration of the item roll (size measured, delta D26); layout fixes the prints
  show; the spec, delta and `label-printing/` moved to `docs/archive/` with banners and README
  rows (planning flow step 6); TODO.md items closed.
- Tests: whatever the fixes need.
- Accept: on the maintainer's printers: item labels aligned on both columns, codes scan on the
  MT67, SKU readable at arm's length; carton QR and Code 128 scan from about 1 m; location labels
  for one location and for a list; long names fit the same in preview and print.

Dependencies: T22.1 → T22.2, T22.1 → T22.3 → T22.5; T22.4 → T22.6 (after T22.5); T22.7 last
(on device day 3).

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

**T18.11 Claiming from a Tokopedia label** (built 2026-12-19, acceptance open)
- Goal: one scan of the label claims the order.
- Change: none if the label carries the order id as a barcode. Otherwise claiming also accepts a
  tracking number we have stored.
- Built: the maintainer's label facts (MARKETPLACE_DELTA round 11) settle it for regular labels,
  which carry only the courier's tracking number. The server claims the order whose stored
  package has that number and answers its `order_sn` (409s name it in `params.order_sn`); the
  app sends every order scan (the YYMMDD check is gone) and selects and takes over the order the
  server named. Backend 2.1.0, app 3.1.1 / versionCode 13. Tests: `test_claim_by_shape.py`,
  `integration/test_orders_pg.py`, `OpsControllerTest`, `OrderLogicTest`.
- Accept left: a real TikTok Shop and Tokopedia regular label claimed on a device; the instant /
  same-day labels once seen (MQ8).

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

- **T11.4** Shopee code exchange, **T11.6** workbook import, **T12.1** claim lookup: server checks.
- **T13.8** Android warehouse map: UX acceptance and the floor trial (device day 3).

---

## 4. Archives

| File | Holds |
|---|---|
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md) | The whole plan as it stood on 2026-12-12: working agreement of the time, planning decisions P-1–P-286, steps 0–18, finding and v2 decision coverage, the full tracker. Rows still open that day are marked *continued* and carried here. |
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md) | Steps 19 (compact console and order fixes: T19.3, T19.5–T19.7) and 20 (overview pages and a new Dashboard: T20.1–T20.4), accepted 2026-12-13, with P-287–P-297 and their tracker rows. T19.1, T19.2, T19.4 are in the 2026-12-12 archive. |
| [archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-19.md](archive/IMPLEMENTATION_PLAN_ARCHIVE_2026-12-19.md) | Step 21 (the v1 clean-up) closed: its intro, planning defaults P-298–P-303 and T21.5 (the old v3 names, removed in 2.1.0) with its tracker row; T21.1–T21.4 are in the 2026-12-13 archive. Step 22 tasks as they are accepted: T22.1 (label core), T22.5 (Labels page), T22.6 (item editing). |
