# TODO

Everything that is **not fully done**, collected when v2 closed (2026-12-05, V2_DELTA Delta 18)
from the plan's tracker (`docs/IMPLEMENTATION_PLAN.md` §7), its backlog (§5), the device-day
checklist, every delta's open questions and the reviews. For the maintainer to review.

Rules for this file:

- **Nothing here is done until the maintainer says so.** An item that looks finished is
  listed with a ✔? and the evidence, so it can be closed explicitly. When an item is closed,
  delete it here and record it where it was decided (tracker row, delta round).
- Refs point at the source. Files moved to `docs/archive/` keep their names, so "V2_STOCK_DELTA
  round 9" means `docs/archive/V2_STOCK_DELTA.md`.
- New work goes through the planning flow (CLAUDE.md); when it is planned, its item here points
  at the plan step.

Contents: [1. Release](#1-release-next) · [2. Open tracker rows](#2-open-tracker-rows) ·
[3. Acceptance waits](#3-acceptance-waits) · [4. Open questions](#4-open-questions) ·
[5. Active work](#5-active-work-not-planned) · [6. Parked](#6-parked) ·
[7. Backlog](#7-backlog)

---

## 1. Release (next)

**v0.8.1**, a patch release: the security updates of six backend runtime packages (CI hardening
CQ1, #30) and the CI hardening docs (#31). No migrations, no `.env` changes, no relogin, no app
release. Checklist: `docs/RELEASE.md`; window: `docs/DEPLOY_RUNBOOK.md` §4 "v0.8.1".

- [x] v0.8.0 merged (#29), tagged and deployed (2026-12-05); `stock_drop_empty` run (931, as expected) and Android
      2.5.0 (versionCode 9) published (maintainer, 2026-12-05).
- [x] Release branch `release/v0.8.1` (2026-12-05): backend 0.8.1 and `uv lock`; the
      DEPLOY_RUNBOOK §4 "v0.8.1" section.
- [x] Release PR `dev` → `master` merged (#33); tag `v0.8.1` (2026-12-05).
- [ ] Deploy (DEPLOY_RUNBOOK §2 and "v0.8.1"): an image rebuild.

## 2. Open tracker rows

Rows of `docs/IMPLEMENTATION_PLAN.md` §7 whose status is not plain `done`, and `done` rows whose
notes still name something open, grouped by what they wait for. What is left, in short; the
row has the detail.

### 2.1 To close or decide

The work looks finished or superseded, but the row was never marked done (✔? = evidence).
Close it, or say what keeps it open.

| Task | Tracker status | What is left |
|---|---|---|
| T6.15 | in progress | T6.15d Finder round 1: V2_STOCK_DELTA round 3 decided the Finder tray (T13.4) *is* Finder round 1 ✔? T6.15f: Device info with Log out is built; **the connection banner is not** (only the "Live updates" row in Device info; checked in the code 2026-12-05). Also folded into T6.11/T6.15 and never ticked item by item: the old backlog's "Client v2" list (unlimited reconnect backoff F-H8, URL-encoded queries, WS frames parsed by `type`, no Register button, `/meta`, a typed client, resolved SKUs in the over-quantity warning, orders cleared on logout). Close the row, or keep it for the banner. |
| T7.3–T7.9 | in progress | The row says no placeholders are left (2026-12-01) ✔? Never marked done. The deprecated "two lists" switch on Orders is still in the code (V2_UX §2.5: "to be removed later"). |
| T6.2 | done | "Not yet done: the emulator check of a v1 device after log out everywhere". V2_DEVICE_DAY_TODO E ticks "Revocation, v1" on device day 1 ✔? Update the row. |

### 2.2 Waiting for device day 2

Checks on the MT67s (build 9 / 2.5.0 unless noted); the list in §3 and `docs/V2_DEVICE_DAY_TODO.md`.

| Task | Tracker status | What is left |
|---|---|---|
| T6.14 | in progress | The MT67 part (step 6) with the real key, on device day 2. |
| T6.16 | in progress | Device day 2: record model and build (`getprop`, `wm size`, `wm density`); operators' feedback. |
| T8.2 | built, acceptance open (build 9) | Device day 2: both MT67s show "Update token: yes". Closing public update access (`CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN`) is a later, separate step. |
| T8.3 | built, acceptance open (build 9) | Device day 2: DC9 (QR read off the monitor; Keystore AES-GCM after a restart). |
| T8.4b | built, acceptance open (build 9) | *Update now* reaches a device that is logged in and one on the login screen. |
| T8.5 | built, acceptance open (build 9) | A pushed profile moves a device without a relogin (device day 2, real addresses). |
| T10.8 | built, acceptance open (build 7) | Per-worker language on the device; not checked on the short AVD. |
| T12.2 | built, acceptance open (build 8) | Scan queue on the device with a slow backend (V2_DEVICE_DAY_TODO E). |
| T12.4 | built, acceptance open (build 8) | Worker B takes over worker A's order with a pick, removes it, A's app says the order left; console release and reassign. |

### 2.3 Waiting for a check on the server

Run by the maintainer after the release is deployed (§3 "On the server").

| Task | Tracker status | What is left |
|---|---|---|
| T11.3 | built, acceptance open | Create the dev account on the server (`SELECT scope, count(*) FROM auth.users GROUP BY 1` first); console look. |
| T11.4 | built, acceptance open | A real Shopee code exchange; whether Shopee accepts the console URL as `redirect`. |
| T11.5 | built, acceptance open | Open the log viewer on the server. |
| T11.6 | built, acceptance open | Your dry run of an import on a copy of real data before the first apply. |
| T12.1 | done | Accept open: on the server, claim a made-up SN (404, one `shopee.claim_lookup` `found: false`); later, an order older than 2 days. |
| T13.2 | built, acceptance open | Server: the *Belum dicatat* tab shows 30 / 355 before any recording. |

### 2.4 Waiting for your UX acceptance

A look in the console or on the emulator.

| Task | Tracker status | What is left |
|---|---|---|
| T10.1, T10.2, T10.4, T10.5 | built, UX acceptance open | Your UX acceptance of the Indonesian texts (Android, console). |
| T10.6 | built, UX acceptance open | `/tasks?task=99999` shows *Tugas tidak ditemukan.* / *Task not found.* |
| T10.9 | built, acceptance open | Two admins in two browsers; a worker's language at their next Android login. |
| T11.1 | built, acceptance open | A look at the Shopee IP banner in a browser. |
| T11.2 | built, acceptance open | The console as admin looks as before. |
| T13.4 | built, acceptance open (build 9) | Your UX acceptance of the Finder tray. |
| T13.7 | built, acceptance open | Your look at the Stock page with labels. |
| T13.8 | built, acceptance open (build 9) | Your UX acceptance, then the floor trial (T6.16). Not built: the optional *Full map* screen (MQ1). |

### 2.5 Pinned for operators' feedback

Not open acceptance: reviewed once operators have used it (Delta 16, V2_PICKING_DELTA rounds 9–10, V2_LOGIN_REQUEST_DELTA round 2).

| Task | Tracker status | What is left |
|---|---|---|
| T6.20 | built, final acceptance pinned | UX acceptance after the device day and operators' feedback (V2_PICKING_DELTA rounds 9–10). |
| T6.23, T7.12 | done | Final review of login requests pinned for after the device day (V2_LOGIN_REQUEST_DELTA round 2: L1–L9). |
| T7.13, T6.15e, T9.3, T9.4 | done (UX accepted) | Operations feedback "to come", as follow-up rounds, not open acceptance (Delta 16). Listed so the feedback has a place. |

### 2.6 Waiting for v3

| Task | Tracker status | What is left |
|---|---|---|
| T7.11 | todo | Retire the Flutter admin: waits for the v1 retirement, now with v3 (Delta 18). |

## 3. Acceptance waits

The same waits as §2, grouped by where they happen.

### Device day 2 (build 9 / 2.5.0; `docs/V2_DEVICE_DAY_TODO.md`)

- [ ] C: record `ro.product.model`, `ro.build.display.id`, `wm size`, `wm density` (T6.16; confirms
      device-day-1 finding 3's short-screen fix).
- [ ] E: scan queue (T12.2): 10 fast outbound scans, two orders back to back, a made-up SN.
- [ ] E: device control (T8.2–T8.5): set `DEVICE_ENROLL_ADDRESS` first; DC9 QR off the monitor and
      AES-GCM after a restart; device settings pushed (suffix Tab and back, *Peta gudang*); *Update
      now* logged in and on the login screen; both MT67s with an update token.
- [ ] Takeover (T12.4) between two workers.
- [ ] LQ13: *Pengiriman keluar* fits on the MT67 screen.
- [ ] Finder tray and map (T13.4, T13.8) on the MT67 once `WAREHOUSE_MAP` is on for the trial.
- [ ] F: operators' feedback: Picking and Outbound (T6.20), login requests (L1–L9), the new
      Indonesian words (LQ12); send the results for the tracker (T6.14, T6.16).
- [ ] F, optional: headless shipping-label printing feasibility (MARKETPLACE_SANDBOX_SPEC §5.4).

### On the server (maintainer)

- [ ] T13.2: the *Belum dicatat* tab shows 30 / 355.
- [ ] T13.5/T13.6: copy `tools/warehouse-layout/warehouse-layout.json` and
      `cluster-locations.json` to `data/warehouse/`, flag off; check the labels and floors.
- [ ] T11.3: create the dev account. T11.5: open the log viewer. T11.6: import dry run on a copy.
- [ ] T11.4: a real Shopee code exchange.
- [ ] T12.1: claim a made-up SN.
- [ ] CQ9 (§4): the two-SN probe.
- [ ] Later, separate: `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN=true` once every device shows an update
      token (T8.2, OPERATIONS), never in the same window as the map rollout.

### In a browser (console)

- [ ] T10.5/T10.6 Indonesian console, T10.9 two admins, T11.1 IP banner, T11.2 admin look, T13.7
      labels on Stock, T13.2 *Belum dicatat* tab, DQ14 Dev section layout (§4).

## 4. Open questions

Still ❓ or 📌 in their delta or review. Working defaults apply until answered.

| Ref | Question | Working default | Source |
|---|---|---|---|
| CQ9 | Does one unknown SN fail a whole `get_order_detail` request? Run `python -m scripts.shopee_order_probe <a real open SN> 991231ZZZZZZZZ` on the server. | Unknown; if yes, a small sync task (retry a failed chunk without the unknown SN) | SHOPEE_CLAIM_DELTA round 3 |
| CQ6 | Did the 502 on a refresh coincide with an access-token expiry? (grep command in the delta) | KNOWN_LIMITATIONS #17's area | SHOPEE_CLAIM_DELTA round 1 |
| DC9 | MT67: QR off a screen, Keystore AES-GCM | Both work; typed code as fallback; else app-private storage + a KL entry | V2_DEVICE_CONTROL_DELTA R1.3 |
| DQ14 | Console layout of the Dev section | Decide at UX acceptance | DEV_SCOPE_DELTA round 4 |
| LQ12, LQ13 | Operators read the new words; *Pengiriman keluar* on the MT67 | Watch the first day; keep the full label | V2_LOCALIZATION_DELTA round 6 |
| MQ4 | Names for the unnamed clusters; may admins rename labels in the console? | Pinned. Renaming needs a small additive table (location → label), an admin page and the audit log; until then edit the data and redeploy | V2_STOCK_DELTA round 9 |
| BOM Q1–Q4 | G1 `model_id` → `item_id` fallback; G3 SKU normalizing; G4/G5 empty BOMs reported; G6 `quantity_standard` as yield | The review's recommendations, after its read-only SQL on prod | BOM_RESOLUTION_TEST_REVIEW §4, §6.4 |
| BOM Q8 | Fix the prod BOM data (lines that resolve to nothing) | Relayed to the BOM maintainer | BOM_RESOLUTION_TEST_REVIEW §6.4 |
| BOM tests | The proposed `_Catalog` tests (G1–G12, variant listing, both stock modes, `test_bom_router_selectors` fix) were never written | Write them once the prod data check shows which cases are real | BOM_RESOLUTION_TEST_REVIEW §4 |
| Q20 | Pilot order: the second device after a full day on v2 | Both scanners already run v2 (Delta 15) ✔? Close it | V2_DELTA |
| Q21 | Google developer registration before the 2027 enforcement | Register the package once the key exists | V2_DELTA, V2_SPEC §12.6 |
| Q22 | Newland broadcast scan API | Later, optional; wedge stays | V2_DELTA |
| Q43 | "Disable worker" that keeps history | Kept as is; needs an additive column | V2_DELTA |
| Q84 | Finder: who uses it and for what (F1) | The tray answered most of it; ask operators on the device day | V2_DELTA, V2_UX §3.1 |
| UX-T6, T7 | Count screen: skip the location scan? Task screens iterated once used | No for now; revisit after use | V2_UX §2.9, V2_TASKS_DELTA |
| Marketplace | Is the integration still v3 (Delta 17), now that the review and sandbox continue (Delta 18)? | v3 | V2_DELTA Delta 18 |
| Naming | Rename the still-active `V2_UX.md`, `V2_SERVER_ADDRESS.md`, `V2_DEVICE_DAY_TODO.md` now that v2 is closed? | Keep the names (code comments cite them) | this close-out |

## 5. Active work (not planned)

- **Marketplace review and sandbox (resumed, Delta 18).** The TikTok Shop developer approval is
  in. Next: real sandbox calls with the harness (`tools/marketplace-sandbox/`), ticking
  MARKETPLACE_SANDBOX_SPEC §4–§5 and filling MARKETPLACE_SANDBOX_FINDINGS (still ❓ there:
  dead refresh token behaviour, real `product_id`/`sku_id` values, the status when the
  tracking number appears, which `district_info` level is the city). Then MARKETPLACE_REVIEW §5
  questions MQ1–MQ6 and SQ1–SQ6 as a delta round. Label findings feed the barcode-rules spec.

- **Worker colours (planning soon).** Each worker gets a colour (derived from the username, e.g.
  a hash to a fixed palette, so it needs no storage), and the console's order card gets a thin
  colour line on its left edge showing who claimed the order. Today the card shows the
  username as text (`frontend/admin-web/src/components/orders/OrderCard.vue`, `owner_user`;
  unclaimed cards have `.card.unclaimed`). Open for the spec: palette size and collisions,
  contrast in dark mode, whether the Android app and History use the same colours.
- **Dependabot PRs (first batch, 2026-12-05): to review.** #36 (checkout 4.4.0 → 7.0.1 in the
  Flutter job), #37 (`ty` 0.0.61 → 0.0.112: may bring new diagnostics), #38 (console npm minor
  and patch), #39 (TypeScript 5.9 → 7.0: fails, `openapi-typescript` doesn't accept 7), #40
  (Gradle minor and patch), #41 (backend minor and patch), #42 (pycryptodome 3.23 → 4.6, major:
  it makes the JWT signing keys; read its changelog). Rebased onto the hardened CI first.
- **CI follow-ups** (step 14 closed 2026-12-05): the label `run-integration` for the manual
  `integration` job from a PR (optional); the backlog items "Console end-to-end tests",
  "JWT signing keys 3072-bit" and "Console image as non-root" (§7).

## 6. Parked

### v3 (with the v1 retirement, Delta 18)

- **Retire v1** at the v3 release: the root operator routes and their contract tests, the Flutter
  operator client (`frontend/client/`), the Flutter admin (T7.11, `frontend/admin/`), the console
  moving from `/console/` to `/` (Delta 15), and the versioning leftovers (KNOWN_LIMITATIONS #8
  "Cleanup when v1 is sunset": `api_version`, `config.API_VERSION`, `API_VERSION`).
- **Picking clean-up at v1 retirement** (V2_PICKING_DELTA R1.4): stop the last v1 device, run
  `scripts.release_unassigned_picks --confirm`; `pick_item_entries.order_sn NOT NULL` and unique
  `(order_sn, sku)`; remove the v1 `/pick-items` routes and `move_pick_quantity`; rename the table
  and `pick_item_entries_update`; remove admin order work on root routes (Q74); remove the release
  script and the v1 lock caveat.
- **Marketplace integration** (Tokopedia / TikTok Shop; Delta 17, see §4 "Marketplace").
- **Shopee sync refactor** (SHOPEE_SYNC_REVIEW S2–S12, SR1–SR7; RR4): measure first, incremental
  sync, KNOWN_LIMITATIONS #17, one sync loop shared with TikTok (S12). S5 is done (T12.1).
- **Stock sync with marketplaces** (Delta 16): push our stock levels; needs the integration, UOM
  and the stock system used in full.
- **Tasks BOM review** (V2_TASKS_DELTA T13): no BOM generalization pulled forward; review with
  the marketplace milestone.

### Parked until something else happens

- **Picking route over the floor** (MQ6): until locations are used extensively.
- **Finer positions inside a cluster** (MQ10): through `prefix`, once operators use locations.
- **Per-floor positioning** (MQ5, e.g. the TP-Link Deco Wi-Fi API): backlog, not planned.

## 7. Backlog

Not scheduled. Moved from `docs/IMPLEMENTATION_PLAN.md` §5 and the specs, by area.

### Devices and the Android app

- **Operations phones as devices, camera scanning** (plan §5; DC12, DC14): own spec; CameraX +
  `zxing-cpp` recommended (no Play Services), alternative ML Kit bundled; phone layouts; a phone
  on mobile data needs stage 2.
- **Connection banner** on Android (T6.15f, §2).
- **Stockkeeping "not on the map" warning** (V2_UX §2.10, ex T6.26): when a layout is loaded, a
  location that matches no cluster asks "203A isn't on the map: use it anyway?". Today only the
  Finder tray says *tidak ada di denah* (checked in the code 2026-12-05).
- **Finder extras** (FINDER_MAP_SPEC §4.5, MQ13): recognise order labels and SNs (F3), live search
  and recent searches. Not F4 (prices).
- **Full map screen** (MQ1, optional; T13.8).
- **CI signing of release APKs** (V2_SPEC §12.7).
- **Newland broadcast scan API** (Q22) and **Google developer registration** (Q21): §4.

### Orders and picking

- **Remove the deprecated two-list layout** on the console's Orders page (V2_UX §2.5).
- **Supplier barcodes in the Picking List search** (Q80).
- **Cancelled orders with picks**: a list for operators to return the stock (Q65, KNOWN_LIMITATIONS #15).
- **Choosing the bin** of a pick or an unassign in `multi` mode (Q68, KNOWN_LIMITATIONS #16).
- **Admin unassign from the console** (Q69).
- **Order lines that never reach *Picked*** (KNOWN_LIMITATIONS #12; BOM Q9: let a BOM name a
  catalog SKU for no-SKU lines).
- **Show automatic closes in History** (Q55: logged only; needs an additive column).
- **Shopee order list step can miss orders** (KNOWN_LIMITATIONS #18, countermeasure not applied).
- **Admin shortfall / reconciliation report** (plan §5, Q5).
- **Barcode rules as configuration** (V2_ORDERS_SPEC §12; Delta 13): before marketplaces and UOM.
- Orders spec ideas for later (V2_ORDERS_SPEC): "last synced" time, a per-device default for
  card expansion, keeping a moved card in place until the next interaction.

### Stock and the warehouse map

- **Stock by unit of measure (UOM)** (Q82): own spec; quantities are plain numbers today.
- **What makes stock work happen** (S12): after count tasks are in use, decide `STOCK_STRICT` in
  production and receiving tasks.
- **Automatic count tasks on a pick shortfall** (V2_TASKS_SPEC §7, T10).
- **Put-away and move tasks** (V2_TASKS_DELTA T5: count only in round 1).
- **A map in the console** (S9; after the Android trial).
- **Label renaming in the console** (MQ4, §4).
- **Listings sold without a marketplace BOM** (MQ18): worth a look when the to-record list shows
  many lines resolved by SKU alone.
- **Unused items flag** (MQ16): an additive "inactive" flag if needed.
- **Promote `StocksLog` to the stock source of truth** (only if needed).

### Console and accounts

- **Disable a worker** keeping their history (Q43).
- **Translate CSV headers** (LQ7: English for now).

### Backend, operations and infrastructure

- **Stage 2: the domain through Cloudflare Tunnel** (V2_SERVER_ADDRESS §7): `compose.tunnel.yaml`
  exists; Uvicorn still runs without `--proxy-headers`; the runbook is not done.
- **Shopee sync off the request path** (plan §5): auto-sync runs in the background; a requested
  sync still runs on the request path. With the sync refactor (§6).
- **Multi-worker readiness**: Redis pub/sub fan-out and a distributed sync lock (ARCHITECTURE).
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
