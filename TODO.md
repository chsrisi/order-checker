# TODO

Everything that is **pending**: not done, not accepted, or not decided. Collected when v2 closed
(2026-12-05, V2_DELTA Delta 18) from the plan's tracker (`docs/IMPLEMENTATION_PLAN.md` §7), its
backlog (§5), the device-day checklist, every delta's open questions and the reviews. For the
maintainer to review.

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
[5. Active work](#5-active-work-not-planned) · [6. Parked](#6-parked) ·
[7. Backlog](#7-backlog)

---

## 1. Release (next)

**v0.11.1** (release branch `release/v0.11.1`; v0.11.0 is deployed): two fixes found in the
v0.11.0 window: the console Finder tray's map (nginx did not proxy `/v2`, #70) and the tunnel
address (cloudflared fixed at `.6`, no `ip_range`, #71). **No migration**, no relogin, no app
release. If the server's `.env` has a `TUNNEL_IP_RANGE` line, remove it. Checklist:
`docs/RELEASE.md`; window: `docs/DEPLOY_RUNBOOK.md` §4 "v0.11.1".

- [ ] Release PR `dev` → `master` (CI green, contract v1 unchanged), tagged `v0.11.1`. ✔? #72
      (release branch → `dev`) and #73 (`dev` → `master`) merged, tag `v0.11.1` on `63100b0`.
- [ ] **Deploy** with the tunnel override; smoke test in the runbook section.

**Next release** (not versioned yet; fixes from the review of the Sonnet commits, 2026-12-07):

- `compose.tunnel.yaml` pins `server` (`.2`) and `admin-web` (`.3`) on the `tunnel` network, next
  to cloudflared (`.6`). **Deploy note for its runbook section:** the running containers hold
  `.2`/`.3` in either order, so run `docker compose -f compose.yaml -f compose.prod.yaml -f
  compose.tunnel.yaml down` before `up -d` (brief reconnect), then
  `docker network inspect backend_tunnel` shows server `.2`, admin-web `.3`, cloudflared `.6`.

**v0.10.0 and v0.11.0 are deployed** (2026-12-07): the tunnel runs with cloudflared at `.6`,
Android 2.6.0 is published, the Cloudflare client secret is a file secret, the domain access
checks pass and fail as intended, and `scripts.reconcile_packages` has run. Left from those
windows:

- [ ] **Console Finder tray: does not show up** on the server (reported 2026-12-07). Cause found:
      the admin image's nginx did not proxy `/v2`, so `GET /v2/layout` returned the Flutter
      admin's `index.html` and the console had no layout. Fixed in #70 (`/v2` in the proxy
      regex, `test_nginx_proxy.py`); goes out in v0.11.1. After the deploy:
      `curl -s -o /dev/null -w '%{content_type}' http://<host>:3000/v2/layout` is JSON, not
      `text/html`; the tray shows the map on desktop **and** on a phone (not checked yet).
- [ ] A scanner fetches its config without a change in the console (not reported yet).
- [ ] After the package reconciliation: the live-package-count query matches the seller console,
      no order stays "partly packed" because of a dead package, and the console is checked at
      both widths (not reported yet).

## 2. Open tracker rows

Rows of `docs/IMPLEMENTATION_PLAN.md` §7 whose status is not plain `done`, and `done` rows whose
notes still name something open, grouped by what they wait for. What is left, in short; the
row has the detail.

### 2.1 To close or decide

The work looks finished or superseded, but the row was never marked done (✔? = evidence).
Close it, or say what keeps it open.

| Task | Tracker status | What is left |
|---|---|---|
| T6.15 | in progress | T6.15d Finder round 1: V2_STOCK_DELTA round 3 decided the Finder tray (T13.4) *is* Finder round 1 ✔? Also folded into T6.11/T6.15 and never ticked item by item: the old backlog's "Client v2" list (unlimited reconnect backoff F-H8, URL-encoded queries, WS frames parsed by `type`, no Register button, `/meta`, a typed client, resolved SKUs in the over-quantity warning, orders cleared on logout). Close the row. |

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

### 2.4 Waiting for v3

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
| UX-T6, T7 | Count screen: skip the location scan? Task screens iterated once used | No for now; revisit after use | V2_UX §2.9, V2_TASKS_DELTA |
| Marketplace | Is the integration still v3 (Delta 17), now that the review and sandbox continue (Delta 18)? | v3 | V2_DELTA Delta 18 |

## 5. Active work (not planned)

- **Marketplace review and sandbox (resumed, Delta 18).** The TikTok Shop developer approval is
  in. Next: real sandbox calls with the harness (`tools/marketplace-sandbox/`), ticking
  MARKETPLACE_SANDBOX_SPEC §4–§5 and filling MARKETPLACE_SANDBOX_FINDINGS (still ❓ there:
  dead refresh token behaviour, real `product_id`/`sku_id` values, the status when the
  tracking number appears, which `district_info` level is the city). Then MARKETPLACE_REVIEW §5
  questions MQ1–MQ6 and SQ1–SQ6 as a delta round. Label findings feed the barcode-rules spec.

- **Console Finder tray in Stock & finder** (built 2026-12-06, T17.1–T17.5; **waiting for the
  maintainer's UX acceptance** at both widths; on the server it **does not show up** (2026-12-07,
  §1) and it is not checked on a phone; then T17.6 closes it: archive
  `docs/CONSOLE_FINDER_TRAY_SPEC.md` and `_DELTA.md`, remove this item and the backlog row
  "A map in the console"). Ships in v0.11.0.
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
- **Tasks BOM review** (V2_TASKS_DELTA T13): no BOM generalization pulled forward; review with
  the marketplace milestone.

### Parked until something else happens

- **Stock sync with marketplaces** (Delta 16): push our stock levels. Parked until the
  marketplace integration (v3), UOM and the stock system used in full all exist.
- **Picking route over the floor** (MQ6): until locations are used extensively.
- **Finer positions inside a cluster** (MQ10): through `prefix`, once operators use locations.
- **Per-floor positioning** (MQ5, e.g. the TP-Link Deco Wi-Fi API): backlog, not planned.

## 7. Backlog

Not scheduled. Moved from `docs/IMPLEMENTATION_PLAN.md` §5 and the specs, by area.

### Devices and the Android app

- **Operations phones as devices, camera scanning** (plan §5; DC12, DC14): own spec; CameraX +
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
- **Admin shortfall / reconciliation report** (plan §5, Q5).
- **Headless shipping-label printing** (proof of concept done 2026-12-06, operational use
  parked): can a label be printed without the seller dashboard? Findings:
  `docs/LABEL_PRINTING_FINDINGS.md`; the barcode facts feed MARKETPLACE_SANDBOX_SPEC §5.4. Needs
  its own spec if it goes ahead.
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

### Console search (low priority)

The word search and the hidden-matches line in Stock & finder cover the everyday misses. Take one
of these up only when real use shows the need. Case numbers: `docs/CONSOLE_SEARCH_EDGE_CASES.md`.

- **Word search in the Android Finder and the console's item picker** (P1, P2): both use
  `/items/find`, which still needs the words in order. Opt-in only (an additive parameter):
  Stockkeeping scans use the same route and take a single result as the item whose stock changes,
  so they must stay exact. Rank before the 50-row limit (P4).
- **A hyphenated search read as a barcode** (T13, existing behaviour): `/items/find` looks up
  `ABC-203` as barcode `203`; if that exists it is returned alone and hides every name match.
- **Hidden matches in Orders → Ongoing** (§6.2): courier, category and *Hide done* can hide an
  order the search finds; the same line as in Stock & finder.
- **Sizes and joined words** (N7, N8, T6): `1kg` / `1 kg`, `1,5` / `1.5`, `chocochip` /
  `choco chip`. Needs a look at the production item names first.
- **Typos, spelling variants and units** (N10, N11, T12): `coklat` / `cokelat`, `gr` / `gram`. On
  names only, never on SKUs, barcodes or codes; not if many names differ by one character.
- **Word and location in one search** (T4): `tepung 203`. Today: the location filter.
- **Field chips with counts** (§6.3 C): `Name 9 · SKU 3 · Location 2`, only if searches return too
  many unrelated matches.

### Backend, operations and infrastructure

- **Shopee sync off the request path** (plan §5): auto-sync runs in the background; a requested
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
