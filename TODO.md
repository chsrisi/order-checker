# TODO

Everything that is **pending**: not done, not accepted, or not decided. Collected when v2 closed
(2026-12-05, V2_DELTA Delta 18) from the plan's tracker, its backlog, the device-day checklist,
every delta's open questions and the reviews. For the maintainer to review. Planned tasks that are
still open are in `docs/IMPLEMENTATION_PLAN.md` §2 (only open tasks stay there; done ones are in
its dated archives).

Rules for this file:

- **Nothing here is done until the maintainer says so.** An item that looks finished is
  listed with a ✔? and the evidence, so it can be closed explicitly.
- **Only pending work stays.** An item that is done, ticked and decided is removed, not kept
  with a tick, and closed out where it was decided (tracker row, delta round; for a spec, plan
  or review, the close step of the planning flow in CLAUDE.md). Its remaining server checks
  move to §1 or §3.
- Refs point at the source. Files moved to `docs/archive/` keep their names, so "V2_STOCK_DELTA
  round 9" means `docs/archive/V2_STOCK_DELTA.md`.
- New work goes through the planning flow (CLAUDE.md); when it is planned, its item here points
  at the plan step.

Contents: [1. Release](#1-release-next) · [2. Open tracker rows](#2-open-tracker-rows) ·
[3. Acceptance waits](#3-acceptance-waits) · [4. Open questions](#4-open-questions) ·
[5. Active work](#5-active-work) · [6. Parked](#6-parked) ·
[7. Backlog](#7-backlog)

---

## 1. Release (next)

**v1.0.0 = v3** (release branch `release/v1.0.0` off `dev` at `f42a752`): step 18, Tokopedia
and TikTok Shop orders (#75), plus the follow-ups of #74 (console map gestures, the Stock &
finder frozen layout and linked location filter, fixed tunnel addresses for `server` `.2` and
`admin-web` `.3`, the Shopee sync's advisory lock). Backend 1.0.0, console 0.2.0; scanner app
3.0.0 / versionCode 11, published later at stage 6. **Three migrations** (rollback revision
`a8c2e4f6b1d3`), no relogin. Checklist: `docs/RELEASE.md`; window and staged switch-on:
`docs/DEPLOY_RUNBOOK.md` §4 "v1.0.0 (v3)" (`down` before `up -d`, for the tunnel addresses).

- [ ] Release branch → `dev` (its own PR).
- [ ] Release PR `dev` → `master` (CI green, contract v1 unchanged, contract v2 only grew),
      tagged `v1.0.0` by the maintainer.
- [ ] Stage 0 (before the window): SKUs filled in, workbook dry run (T18.7), the empty
      `tiktok_app_secret` file, `.env` with `TIKTOK_SYNC=off`. Rotate the TikTok app secret in
      Partner Center first: the current one was printed in a local scan (2026-12-12).
- [ ] Stage 1: **deploy** with the sync off; smoke test in the runbook section.
- [ ] Stages 2–6, each on the maintainer's go-ahead (§5, T18.12).

**v0.11.1 is deployed** (after v0.10.0 and v0.11.0 on 2026-12-07; Android 2.6.0 is published,
the tunnel runs with cloudflared at `.6`). The console map defects that #74 fixes were found
on it (gestures, the floor reset by a live update, the Stock & finder layout;
CONSOLE_FINDER_TRAY_DELTA rounds 3–6); the fixes ship in v1.0.0. Reported done (2026-12-12): the
package reconciliation check, and `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN=true` is on. Left from
those windows:

- [ ] A scanner fetches its config without a change in the console (not reported yet).

## 2. Open tracker rows

The rows of `docs/IMPLEMENTATION_PLAN.md` §2 (the active tracker), grouped by what they wait
for. What is left, in short; the plan has the detail.

### 2.1 To close or decide

Nothing (T6.15 closed by the maintainer, 2026-12-12).

### 2.2 Waiting for a check on the server

Run by the maintainer after the release is deployed (§3 "On the server").

| Task | Tracker status | What is left |
|---|---|---|
| T11.4 | built, acceptance open | A real Shopee code exchange; whether Shopee accepts the console URL as `redirect`. |
| T11.6 | built, acceptance open | Your dry run of an import on a copy of real data before the first apply. |
| T18.7 | built, acceptance open | The same dry run, with the real workbook and the import's new checks (`MarketPlace` column). |
| T12.1 | built, acceptance open | Accept open: on the server, claim a made-up SN (404, one `shopee.claim_lookup` `found: false`); later, an order older than 2 days. |

### 2.3 Waiting for your UX acceptance

A look in the console or on the emulator.

| Task | Tracker status | What is left |
|---|---|---|
| T13.8 | built, acceptance open (build 9) | `WAREHOUSE_MAP` is on in production. Your UX acceptance, then the floor trial on the MT67 on device day 3. Not built: the optional *Full map* screen (MQ1). |
| T17.6 | doing | Console Finder tray: built and shipped, only your UX acceptance at both widths is left, best after the v1.0.0 deploy (it carries #74's map and layout fixes); on the server the tray should show the map on desktop **and** on a phone. Then archive `docs/CONSOLE_FINDER_TRAY_SPEC.md` and `_DELTA.md`. |

### 2.4 Waiting for v3, or for device day 3

| Task | Tracker status | What is left |
|---|---|---|
| T7.11 | todo | Retire the Flutter admin: waits for the v1 clean-up, after v3 (MARKETPLACE_DELTA Round 10). |
| T18.12 | doing | The v3 switch-on stages, each on your go-ahead (§5). |
| T18.11 | blocked | MQ8: a real Tokopedia label, on device day 3. |

## 3. Acceptance waits

The same waits as §2, grouped by where they happen.

### On the MT67

Device day 2 is done (2026-12-06; checklist archived, `docs/archive/V2_DEVICE_DAY_TODO.md`).
The next one is **device day 3**:

- [ ] The map (T13.8): UX acceptance, then the floor trial (`WAREHOUSE_MAP` is on).
- [ ] MQ8 / T18.11: a photo or scan of a real Tokopedia label (ideally one per courier, J&T Cargo
      first).

### On the server (maintainer)

- [ ] T13.5/T13.6: layout files copied to `data/warehouse/` (2026-12-05); still to check on the
      screens: the labels and floors (console Stock & finder, the Finder tray).
- [ ] T11.6 / T18.7: import dry run on a copy, with the real workbook.
- [ ] T11.4: a real Shopee code exchange.
- [ ] T12.1: claim a made-up SN.
- [ ] CQ9 (§4): the two-SN probe.

## 4. Open questions

Still ❓ or 📌 in their delta or review. Working defaults apply until answered.

| Ref | Question | Working default | Source |
|---|---|---|---|
| CQ9 | Does one unknown SN fail a whole `get_order_detail` request? Run `python -m scripts.shopee_order_probe <a real open SN> 991231ZZZZZZZZ` on the server. | Unknown; if yes, a small sync task (retry a failed chunk without the unknown SN) | SHOPEE_CLAIM_DELTA round 3 |
| CQ6 | Did the 502 on a refresh coincide with an access-token expiry? (grep command in the delta) | KNOWN_LIMITATIONS #17's area | SHOPEE_CLAIM_DELTA round 1 |
| MQ4 | Names for the unnamed clusters; may admins rename labels in the console? | Pinned. Renaming needs a small additive table (location → label), an admin page and the audit log; until then edit the data and redeploy | V2_STOCK_DELTA round 9 |
| BOM Q1–Q4 | G1 `model_id` → `item_id` fallback; G3 SKU normalizing; G4/G5 empty BOMs reported; G6 `quantity_standard` as yield | The review's recommendations, after its read-only SQL on prod | BOM_RESOLUTION_TEST_REVIEW §4, §6.4 |
| BOM Q8 | Fix the prod BOM data (lines that resolve to nothing) | Relayed to the BOM maintainer | BOM_RESOLUTION_TEST_REVIEW §6.4 |
| BOM tests | The proposed `_Catalog` tests (G1–G12, variant listing, both stock modes, `test_bom_router_selectors` fix) were never written | Write them once the prod data check shows which cases are real | BOM_RESOLUTION_TEST_REVIEW §4 |
| Q21 | Google developer registration before the 2027 enforcement | Register the package once the key exists | V2_DELTA, V2_SPEC §12.6 |
| Q22 | Newland broadcast scan API | Later, optional; wedge stays | V2_DELTA |
| Q43 | "Disable worker" that keeps history | Kept as is; needs an additive column | V2_DELTA |
| Q84 | Finder: who uses it and for what (F1) | The tray answered most of it; ask operators | V2_DELTA, V2_UX §3.1 |
| MQ8 | What does a Tokopedia label carry: the order id as a barcode? | Until known, operators type the 18-digit order id; T18.11 waits | MARKETPLACE_DELTA |
| MQ13 | Should the sync respect partly cancelled lines? | Cancelled lines are left out of the quantity; revisit with the Shopee sync refactor, once it is seen to happen | MARKETPLACE_DELTA |
| UX-T6, T7 | Count screen: skip the location scan? Task screens iterated once used | No for now; revisit after use | V2_UX §2.9, V2_TASKS_DELTA |

## 5. Active work

- **Tokopedia and TikTok Shop orders (v3, step 18): built, not live.** Closed out 2026-12-12
  (T18.1–T18.10, T18.12's runbook, T18.13; merged to `dev` in #75, 2026-12-12). Pending:
  - the release v1.0.0 (§1; backend 1.0.0, console 0.2.0, scanner app 3.0.0 / versionCode 11,
    published at switch-on stage 6);
  - the maintainer's dry run of the real workbook with the import's new checks (T18.7);
  - SKUs: 6 Shopee listings without a SKU or BOM, up to 34 TikTok Shop / Tokopedia listings
    without a SKU;
  - the switch-on stages (DEPLOY_RUNBOOK "v3"), each on the maintainer's go-ahead;
  - T18.11 and MQ8 (can a Tokopedia label be claimed), device day 3; MQ13 (§4);
  - still unseen live (MARKETPLACE_SANDBOX_FINDINGS): dead refresh token behaviour,
    `PARTIALLY_SHIPPING`, rate limits, unpaid and bundle orders. Once these and MQ8 are
    settled, MARKETPLACE_DELTA and the findings move to `docs/archive/` too.

- **Console compact layout and order fixes** (2026-12-12, step 19, branch
  `feat/console-compact`, one PR with the frozen lists): spec `docs/CONSOLE_COMPACT_SPEC.md`,
  decisions in `CONSOLE_COMPACT_DELTA.md` rounds 1–5 (80 % scale on both widths, page 1600×750).
  T19.1 done (sidebar scroll, TikTok Shop mark, Tokopedia texts, *Sync orders* for both
  connections), T19.4 done (size setting, default Small 80 %; shell and banners). T19.2 done (samples in
  delta round 5). T19.5 and T19.6 built: **the maintainer checks every console page on
  the operations monitor and a phone** (browser at 100 %, console size Small); meanwhile
  the local mock console can be looked at. T19.3 built: **after the deploy, check *Our order created* on a few
  cards against Seller Centre** (migration `bf4a8c6d0e35`; older orders show it after their next
  sync). After the acceptance: archive the spec and delta, close step 19
  (IMPLEMENTATION_PLAN §2); no questions open.
  Until it ships, the operations monitor can run the console at 80 % browser zoom; back to 100 %
  once it does.
  Also on the branch: **Dev → Marketplaces** (was Dev → Shopee) with the TikTok Shop /
  Tokopedia connect flow in the console; both marketplaces share one card layout. Shopee's
  redirect carries `code` and `shop_id` (confirmed against Shopee's docs, 2026-12-13). Pasting
  is the way used for now; the redirect back to the page stays built but untested. Shopee's
  card shows the shop (GetShopInfo) and the authorization's and tokens' time left; check it
  against Seller Centre after deploy.
  Also T19.7 (title bar with the app switcher, CRM parked with *Customers* only, browser title
  per page); it waits for the same acceptance. The Lora font package (`@fontsource/lora`) is
  installed (2026-12-13).
- **Console overview pages and a new Dashboard** (step 20, 2026-12-13): spec and
  [delta](docs/CONSOLE_ONBOARDING_DELTA.md) round 1 answered every question; planned as T20.1–T20.4
  (IMPLEMENTATION_PLAN §2), all built (2026-12-13). Waits for the acceptance with step 19 (same PR,
  console 0.4.0), and for the maintainer's edits of the page lines (EN/ID drafts, delta Q9).
- **Shopee data handling, still undecided** (from the packages check, 2026-12-06; the
  reconciliation itself shipped as step 16): the sync fetch list (`shopee_service.py`) never
  polls `IN_CANCEL`, `TO_RETURN` and `RETRY_SHIP`: intended? Package suspects 4–6 are unconfirmed:
  `shipping_carrier` read from `package_list[0]` only; the tracking lookup keys on order status,
  not package `logistics_status`; `package_number` nullable in the column but required in the
  pydantic model. Orders frozen at `SHIPPED` stop refreshing: KNOWN_LIMITATIONS #19, countermeasure
  open (#18).
- **CI follow-ups** (step 14 closed 2026-12-05): the label `run-integration` for the manual
  `integration` job from a PR (optional); the backlog items "Console end-to-end tests",
  "JWT signing keys 3072-bit" and "Console image as non-root" (§7).

## 6. Parked

### v3, and the v1 clean-up after it

- **Retire v1** after the v3 release (MARKETPLACE_DELTA Round 10; operations already use only
  v2): the old order route, command and frame names kept in v3 (P-283), the root operator routes and their contract tests, the Flutter
  operator client (`frontend/client/`), the Flutter admin (T7.11, `frontend/admin/`), the console
  moving from `/console/` to `/` (Delta 15), and the versioning leftovers (KNOWN_LIMITATIONS #8
  "Cleanup when v1 is sunset": `api_version`, `config.API_VERSION`, `API_VERSION`).
- **Old order names** (T18.3): remove `routers/old_names.py`, `OLD_FRAME_NAMES` and
  `get_shopee_orders`, once every scanner runs the v3 app (its older versions call them).
- **Picking clean-up at v1 retirement** (V2_PICKING_DELTA R1.4): stop the last v1 device, run
  `scripts.release_unassigned_picks --confirm`; `pick_item_entries.order_sn NOT NULL` and unique
  `(order_sn, sku)`; remove the v1 `/pick-items` routes and `move_pick_quantity`; rename the table
  and `pick_item_entries_update`; remove admin order work on root routes (Q74); remove the release
  script and the v1 lock caveat.
- **Shopee sync refactor** (SHOPEE_SYNC_REVIEW S2–S12, SR1–SR7; RR4): measure first, incremental
  sync, KNOWN_LIMITATIONS #17, one sync loop shared with TikTok (S12). S5 is done (T12.1).
- **Tasks BOM review** (V2_TASKS_DELTA T13): no BOM generalization pulled forward; review with
  the marketplace milestone. Due now: step 18 keyed listing BOMs by `(source, listing_id)`.

### Parked until something else happens

- **Stock sync with marketplaces** (Delta 16): push our stock levels. Parked until the
  marketplace integration (v3), UOM and the stock system used in full all exist.
- **Picking route over the floor** (MQ6): until locations are used extensively.
- **Finer positions inside a cluster** (MQ10): through `prefix`, once operators use locations.

## 7. Backlog

Not scheduled. Moved from the plan's old §5 (2026-12-12 archive) and the specs, by area.

### Devices and the Android app

- **Operations phones as devices, camera scanning** (plan §5, now in the plan archive; DC12, DC14): own spec; CameraX +
  `zxing-cpp` recommended (no Play Services), alternative ML Kit bundled; phone layouts; a phone
  on mobile data uses the domain (live since 2026-12-06).
- **Stockkeeping "not on the map" warning** (V2_UX §2.10, ex T6.26): when a layout is loaded, a
  location that matches no cluster asks "203A isn't on the map: use it anyway?". Today only the
  Finder tray says *tidak ada di denah* (checked in the code 2026-12-05).
- **Finder extras** (FINDER_MAP_SPEC §4.5, MQ13): recognise order labels and SNs (F3), live search
  and recent searches. Not F4 (prices).
- **Full map screen** (MQ1, optional; T13.8).
- **CI signing of release APKs** (V2_SPEC §12.7).
- **Newland broadcast scan API** (Q22) and **Google developer registration** (Q21): §4.

### Orders and picking

- **Supplier barcodes in the Picking List search** (Q80).
- **Cancelled orders with picks**: a list for operators to return the stock (Q65, KNOWN_LIMITATIONS #15).
- **Choosing the bin** of a pick or an unassign in `multi` mode (Q68, KNOWN_LIMITATIONS #16).
- **Admin unassign from the console** (Q69).
- **Order lines that never reach *Picked*** (KNOWN_LIMITATIONS #12; BOM Q9: let a BOM name a
  catalog SKU for no-SKU lines).
- **Show automatic closes in History** (Q55: logged only; needs an additive column).
- **Shopee order list step can miss orders** (KNOWN_LIMITATIONS #18, countermeasure not applied).
- **Admin shortfall / reconciliation report** (plan §5, now in the plan archive, Q5).
- **Headless shipping-label printing** (proof of concept done 2026-12-06, operational use
  parked): can a label be printed without the seller dashboard? Findings:
  `docs/LABEL_PRINTING_FINDINGS.md`; the barcode facts feed MARKETPLACE_SANDBOX_SPEC §5.4. Needs
  its own spec if it goes ahead.
- **Barcode rules as configuration** (V2_ORDERS_SPEC §12; Delta 13). Step 18 went without them
  (P-281: the server tells a code's marketplace by its shape); revisit if a label needs a rule
  (MQ8).
- Orders spec ideas for later (V2_ORDERS_SPEC): "last synced" time, a per-device default for
  card expansion, keeping a moved card in place until the next interaction.

### Stock and the warehouse map

- **Stock by unit of measure (UOM)** (Q82): own spec; quantities are plain numbers today.
- **What makes stock work happen** (S12): after count tasks are in use, decide `STOCK_STRICT` in
  production and receiving tasks.
- **Automatic count tasks on a pick shortfall** (V2_TASKS_SPEC §7, T10).
- **Put-away and move tasks** (V2_TASKS_DELTA T5: count only in round 1).
- **Map label overlap** (console Finder tray, 2026-12-06): the highlighted cluster's tag can cover a
  neighbouring cluster's name (203's tag over 204); Android does the same. Needs a placement rule.
- **Parts of an assembled item in the console Finder tray** (CONSOLE_FINDER_TRAY_DELTA Q6, pinned
  2026-12-06): needs an additive `/admin` route, because `/v2/items/{sku}/parts` is version-gated.
- **Label renaming in the console** (MQ4, §4).
- **Listings sold without a marketplace BOM** (MQ18): worth a look when the to-record list shows
  many lines resolved by SKU alone.
- **Unused items flag** (MQ16): an additive "inactive" flag if needed.
- **Promote `StocksLog` to the stock source of truth** (only if needed).

### Console and accounts

- **Disable a worker** keeping their history (Q43).
- **Translate CSV headers** (LQ7: English for now).
- **Overview numbers without a source yet** (CONSOLE_ONBOARDING_DELTA Q8): *workers logged in*
  (Admin; the workers list has no session state) and *changes today* (WMS; the Changes tab loads
  its own list). Each needs a small endpoint.

### Backend, operations and infrastructure

- **Shopee sync off the request path** (plan §5, now in the plan archive): auto-sync runs in the background; a requested
  sync still runs on the request path. With the sync refactor (§6).
- **Multi-worker readiness**: Redis pub/sub fan-out and a distributed sync lock for the Shopee fetch (ARCHITECTURE; the database upsert is already serialized by an advisory lock).
- **Push server setting changes to the apps live** (KNOWN_LIMITATIONS #3; `/v2/meta` and the
  per-device config cover the rest).
- **Console end-to-end tests** (CI hardening spec WS6 follow-up): Playwright against the
  console in the admin image (nginx), added to the manual `integration` job.
- **JWT signing keys 3072-bit** (Semgrep, T14.2): `key_manager` makes 2048-bit RSA keys, fine to
  2030 (NIST). A move changes new keys only; old ones age out. Suppressed with a
  `TODO(ci-hardening)`.
- **Console image as non-root** (Semgrep, T14.2): `frontend/admin/Dockerfile` runs nginx's master
  as root (workers drop privileges). An unprivileged image needs a port above 1024 and a compose
  change. Suppressed with a `TODO(ci-hardening)`.
- **Dormant hardening switches** (OPERATIONS "Dormant Hardening Switches"; KNOWN_LIMITATIONS #9 password length).
