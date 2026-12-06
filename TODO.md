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

**v0.9.0**: the console's worker colours and order jump (step 15, T15.1, T15.2), the favicon and
`(dev)` title, the Dev pages on a phone (#53), the backend library updates (Dependabot #37, #41,
#42: FastAPI 0.165, SQLAlchemy 2.1, pycryptodome 4) and the CI hardening (step 14). No
migrations, no `.env` changes, no relogin, no app release. Checklist: `docs/RELEASE.md`; window:
`docs/DEPLOY_RUNBOOK.md` §4 "v0.9.0".

- [x] v0.8.1 merged (#33), tagged and deployed (2026-12-05).
- [x] Release branch `release/v0.9.0` (2026-12-05): backend 0.9.0 and `uv lock`; the
      DEPLOY_RUNBOOK §4 "v0.9.0" section.
- [x] Release PR `dev` → `master` merged (#54, #55); tagged `v0.9.0`.
- [x] Deployed (2026-12-06); smoke test passed, T15.1 and T15.2 accepted.

**Next release** (not planned yet): what it must carry, on branch `fix/access-secret-file`
until merged. Each item goes into that release's DEPLOY_RUNBOOK §4 section.

- [ ] **Before the window, on the server:** create `backend/.secrets/device_access_client_secret`
      (one line, the service token's Client Secret; same owner and mode as the other server
      secrets), then **remove `DEVICE_ACCESS_CLIENT_SECRET` from `.env`**. `DEVICE_ACCESS_CLIENT_ID`
      stays in `.env`.
- [ ] **Before the window:** `ip route` on the server shows nothing in `10.254.254.0/29` (the new
      pinned `tunnel` network); on a clash set `TUNNEL_SUBNET` / `TUNNEL_CLOUDFLARED_IP` in `.env`.
- [ ] **Deploy** with the tunnel override:
      `docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml up -d --build`.
- [ ] **After:** a scanner fetches its config without a change in the console (same Access
      token, so the config version stays the same); the domain `curl` checks pass (OPERATIONS
      "Domain access" → Checks); the request log shows visitors' real IPs for `api.<domain>`.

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
| T6.2 | done | "Not yet done: the emulator check of a v1 device after log out everywhere". archive/V2_DEVICE_DAY_TODO E ticks "Revocation, v1" on device day 1 ✔? Update the row. |

### 2.2 Waiting for a check on the server

Run by the maintainer after the release is deployed (§3 "On the server").

| Task | Tracker status | What is left |
|---|---|---|
| T11.4 | built, acceptance open | A real Shopee code exchange; whether Shopee accepts the console URL as `redirect`. |
| T11.6 | built, acceptance open | Your dry run of an import on a copy of real data before the first apply. |
| T12.1 | done | Accept open: on the server, claim a made-up SN (404, one `shopee.claim_lookup` `found: false`); later, an order older than 2 days. |

### 2.3 Waiting for your UX acceptance

A look in the console or on the emulator.

| Task | Tracker status | What is left |
|---|---|---|
| T13.8 | built, acceptance open (build 9) | Your UX acceptance, then the floor trial on the MT67 with `WAREHOUSE_MAP` on. Not built: the optional *Full map* screen (MQ1). |

### 2.4 Pinned for operators' feedback

Not open acceptance: reviewed once operators have used it (Delta 16). T6.20, T6.23 and T7.12 were accepted by operators on 2026-12-06.

| Task | Tracker status | What is left |
|---|---|---|
| T7.13, T6.15e, T9.3, T9.4 | done (UX accepted) | Operations feedback "to come", as follow-up rounds, not open acceptance (Delta 16). Listed so the feedback has a place. |

### 2.5 Waiting for v3

| Task | Tracker status | What is left |
|---|---|---|
| T7.11 | todo | Retire the Flutter admin: waits for the v1 retirement, now with v3 (Delta 18). |

## 3. Acceptance waits

The same waits as §2, grouped by where they happen.

### On the MT67

Device day 2 is done (2026-12-06; checklist archived, `docs/archive/V2_DEVICE_DAY_TODO.md`).

- [ ] The map (T13.8): UX acceptance, then the floor trial once `WAREHOUSE_MAP` is on.

### On the server (maintainer)

- [ ] T13.5/T13.6: layout files copied to `data/warehouse/` (2026-12-05); still to check on the
      screens: the labels and floors (console Stock & finder, the Finder tray).
- [ ] T11.6: import dry run on a copy.
- [ ] T11.4: a real Shopee code exchange.
- [ ] T12.1: claim a made-up SN.
- [ ] CQ9 (§4): the two-SN probe.
- [ ] Later, separate: `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN=true` (OPERATIONS). Its precondition
      is met: both MT67s show an update token (T8.2, 2026-12-06). Never in the same window as the
      map rollout.

### In a browser (console)

- [x] T13.7 labels on Stock: accepted 2026-12-06.
- [x] DQ14 Dev section layout: accepted 2026-12-05 (desktop tables, phone cards; PR #53).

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
| Q20 | Pilot order: the second device after a full day on v2 | Both scanners already run v2 (Delta 15) ✔? Close it | V2_DELTA |
| Q21 | Google developer registration before the 2027 enforcement | Register the package once the key exists | V2_DELTA, V2_SPEC §12.6 |
| Q22 | Newland broadcast scan API | Later, optional; wedge stays | V2_DELTA |
| Q43 | "Disable worker" that keeps history | Kept as is; needs an additive column | V2_DELTA |
| Q84 | Finder: who uses it and for what (F1) | The tray answered most of it; ask operators | V2_DELTA, V2_UX §3.1 |
| UX-T6, T7 | Count screen: skip the location scan? Task screens iterated once used | No for now; revisit after use | V2_UX §2.9, V2_TASKS_DELTA |
| Marketplace | Is the integration still v3 (Delta 17), now that the review and sandbox continue (Delta 18)? | v3 | V2_DELTA Delta 18 |

## 5. Active work (not planned)

- **Marketplace review and sandbox (resumed, Delta 18).** The TikTok Shop developer approval is
  in. Next: real sandbox calls with the harness (`tools/marketplace-sandbox/`), ticking
  MARKETPLACE_SANDBOX_SPEC §4–§5 and filling MARKETPLACE_SANDBOX_FINDINGS (still ❓ there:
  dead refresh token behaviour, real `product_id`/`sku_id` values, the status when the
  tracking number appears, which `district_info` level is the city). Then MARKETPLACE_REVIEW §5
  questions MQ1–MQ6 and SQ1–SQ6 as a delta round. Label findings feed the barcode-rules spec.

- **Console Finder tray in Stock & finder** (requested 2026-12-06, not planned): a tray like the
  Android one (T13.4) in the console's Warehouse → Stock & finder. Layout on desktop:

  ```
  tables | info
  -------| sidebar
   map   |
  ```

  The tables top left, the map below them, the info sidebar on the right for the whole height.
  Replaces the backlog's "A map in the console" (S9). Needs a spec (and a phone layout, below
  768 px) before planning.
- **Headless shipping-label printing** (ongoing, the maintainer; moved off the device-day list
  2026-12-06): can a label be printed without the seller dashboard? Findings go in
  `docs/LABEL_PRINTING_FINDINGS.md`; the barcode facts feed MARKETPLACE_SANDBOX_SPEC §5.4.
- **Shopee packages: data handling check** (2026-12-06): the maintainer checked the code
  against Shopee's official docs. Enum errors are confirmed; the package suspects still need
  the live-DB queries (and the docs for `get_order_detail` / `get_mass_tracking_number`)
  before a fix. Nothing here is fixed yet.
  - **Confirmed, `ShopeeLogisticsStatus` (`backend/src/models.py`):** it lacks
    `LOGISTICS_PENDING_ARRANGE` and `LOGISTICS_COD_REJECTED`, and spells
    `LOGISTICS_REQUEST_CANCELLED` where Shopee uses `LOGISTICS_REQUEST_CANCELED`. The enum is
    used nowhere (`ODPackageList.logistics_status` and the column are plain strings), so no
    sync breaks today; fix the enum and decide whether to validate or branch on it.
  - **Order statuses:** the sync fetch list (`shopee_service.py`) is only `READY_TO_SHIP`,
    `PROCESSED`, `SHIPPED`, `COMPLETED`, `CANCELLED`, so `IN_CANCEL`, `TO_RETURN` and
    `RETRY_SHIP` are never polled. Decide whether that is intended.
  - **Suspects (unconfirmed):** (1) `existing_infos` is keyed on `package_number` alone and the
    column has no unique constraint; (2) package rows are never deleted when Shopee drops or
    renumbers a package; (3) a non-`READY_TO_SHIP` package in neither the success nor the fail
    list of `get_mass_tracking_number` gets `tracking_number`/`pickup_code` set to `None`;
    (4) `shipping_carrier` is read from `package_list[0]` only; (5) the tracking lookup keys
    on order status, not package `logistics_status`; (6) `package_number` is nullable in the
    column but required in the pydantic model.
  - **Live-data findings (2026-12-06, maintainer's queries on the server):**
    - Live data spells it `LOGISTICS_REQUEST_CANCELED` (one L), confirming the enum error.
    - Re-arranged shipments, not splits, probably cause the "1 parcel shown as split" symptom
      (from memory of Shopee's model, verify in its docs): a new `package_number` is issued
      and the old package stays in `package_list` as `LOGISTICS_INVALID` / `..._CANCELED`.
      The seller console shows one label and no split message.
    - **`split_up` is not a reliable split signal.** Dead packages sit beside live ones with
      both `split_up = f` (INVALID 27 rows) and `t` (51 rows). Example `261116EXJ78SWM`:
      `split_up = t`, one INVALID + one DELIVERY_DONE, a single real parcel.
    - **Stale rows (suspect 2):** `261118KK30D48K` is SHIPPED with `split_up = f` and three
      packages: `OFG248673337229211` READY (an earlier number series), `...246287`
      PICKUP_DONE, `...246288` INVALID. A shipped order should not keep a READY package, so
      that row is probably one Shopee no longer returns and we never remove. Unconfirmed:
      compare with `scripts/shopee_order_probe.py` output for that order on the server.
    - **Working rule for the fix:** a real split is two or more *live* packages, live meaning
      not INVALID / REQUEST_CANCELED (the dead set needs checking against Shopee's docs).
      Count live packages per order instead of reading `split_up`; reconcile rows Shopee no
      longer returns (delete or mark superseded); check that picking and outbound don't wait
      on a dead package ("1 done, 2 not done").
    - **Confirmed against Shopee (probe-style `get_order_detail` call on the server, packages
      only):** `261118KK30D48K` and `261116EXJ78SWM` are COMPLETED with `split_up = True` and
      two packages each, DELIVERY_DONE + INVALID (same carrier, consecutive numbers): a
      re-arranged shipment, not a split. Shopee does not return our third package
      (`OFG248673337229211`), so that row is stale: **suspect 2 is real**. Correction: Shopee
      says `split_up = True` for `261118KK30D48K`; our `f` was stale, so some of the 27
      INVALID/`f` rows may be stale rows, not evidence. `split_up` stays unusable as a split
      signal because Shopee sets it on re-arranged orders too.
    - **Our order data for these is stale too** (DB had SHIPPED / PICKUP_DONE / `split_up = f`;
      Shopee has COMPLETED / DELIVERY_DONE / `True`): the orders were not re-synced after
      pickup although `COMPLETED` is in the fetch list. Find out why (maybe KNOWN_LIMITATIONS
      #18) before deciding the fix; stale statuses may matter more than stale packages.
    - **Note:** `scripts/shopee_order_probe.py` is not a package diagnostic: it asks for
      `package_list` only (so the parse fails by design) and prints only order number and
      status. It was built for the sync-regression remediation (CLAIM DELTA CQ8).
    - **Pending check:** the live-package-count query per `(status, split_up, total, live)`.
  - **Built, not yet released** (`docs/IMPLEMENTATION_PLAN.md` step 16, T16.1–T16.6, branch
    `fix/shopee-package-reconcile`): enum fix, migration `a8c2e4f6b1d3` (`superseded_at`, unique
    `(order_sn, package_number)`), reconcile in the sync, `live` flag and console counts,
    `scripts.reconcile_packages`, KNOWN_LIMITATIONS #19. Still to do: PR to `dev`; the console
    checked in a browser at both widths (UX.md 1.3); on release, deploy then run
    `python -m scripts.reconcile_packages` (count first, then `--confirm`); then check on the
    server that the live-package-count query matches the seller console and that no order
    stays "partly packed" because of a dead package. Close this item only when the
    maintainer says so.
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
  on mobile data uses the domain (live since 2026-12-06).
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
- **A map in the console** (S9): now the console Finder tray request (§5).
- **Label renaming in the console** (MQ4, §4).
- **Listings sold without a marketplace BOM** (MQ18): worth a look when the to-record list shows
  many lines resolved by SKU alone.
- **Unused items flag** (MQ16): an additive "inactive" flag if needed.
- **Promote `StocksLog` to the stock source of truth** (only if needed).

### Console and accounts

- **Disable a worker** keeping their history (Q43).
- **Translate CSV headers** (LQ7: English for now).

### Backend, operations and infrastructure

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
