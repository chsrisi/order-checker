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

**Next release: v2.1.0** (release branch `release/v2.1.0`, 2026-12-22; not scheduled). Carries
everything on `dev` since 2.0.0: steps 22 (labels; `LABEL_PRINT` stays off), 23 (camera scanning
setting; app 3.2.0 / build 15 published after the window) and 24 (unified login, off until
set up), the History of orders that left and the code-rules refactor (#87), T21.5 (the old v3
"shopee" routes removed: the one deliberate shrink of contract v2; every scanner ran 3.0.0 or
later on 2026-12-19), T18.11 (#98), the stock search (#94), the 13.5 mm item QR (#101), the
database bootstrap (#95), dependency updates, and the docs of the shipping-label spec with the
LAN correction of the printer setup. Backend 2.1.0, console 0.5.0. Runbook: DEPLOY_RUNBOOK §4
"v2.1.0". Migrations `d5e8a1c3f7b2`, `e7b3c9d1a5f8`; rollback `c4a7e2f9d1b6`.

**Waits for the release after it:** the shipping labels from the marketplace, order views by
status and item images (SHIPPING_LABELS_SPEC and delta; §5). `LABEL_PRINT=cups` no longer waits
for them: it comes with v2.2.0 (T22.7, LABEL_PRINTING_DELTA D39). Not in this release: the Android dependency PR #93 (the app
releases on its own).

**v2.0.0 is deployed** and scanner app 3.1.0 is published (reported 2026-12-19). Step 21 (the v1
clean-up) is closed (archive/V1_CLEANUP_DELTA round 3).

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
| T18.11 | built, acceptance open | A claim also takes a stored tracking number (backend 2.1.0, app 3.1.1). On a device: claim a TikTok Shop and a Tokopedia regular label; instant / same-day labels still unknown (MQ8). |

## 3. Acceptance waits

The same waits as §2, grouped by where they happen.

### On the MT67

Device day 2 is done (2026-12-06; checklist archived, `docs/archive/V2_DEVICE_DAY_TODO.md`).
The next one is **device day 3**:

- [ ] The map (T13.8): UX acceptance, then the floor trial (`WAREHOUSE_MAP` is on).
- [ ] T18.11: claim a TikTok Shop and a Tokopedia regular label (either code) on a scanner.
- [ ] MQ8: what a TikTok Shop / Tokopedia **instant or same-day** label carries (regular ones are
      known, MARKETPLACE_DELTA round 11).
- [ ] Labels (T22.7): `~JC` on both Zebras, test prints of item (50 x 20 mm, 2 across), carton
      and location labels, scans on the MT67.
- [ ] The A4 map from the Epson: both pages, nothing cut off (T22.8, DEPLOY_RUNBOOK v2.2.0).
- [ ] **Later (pushed back 2026-12-25, D39):** check shipping-label generation from the marketplace APIs
      themselves, **sandbox accounts only, never production** (Shopee sandbox host, TikTok Shop
      Development Shop): SHIPPING_LABELS_SPEC §4. Waits for the
      endpoint list (S1).

### On the server (maintainer)

- [ ] T13.5/T13.6: layout files copied to `data/warehouse/` (2026-12-05); still to check on the
      screens: the labels and floors (console Stock & finder, the Finder tray).
- [ ] T11.6 / T18.7: import dry run on a copy, with the real workbook.
- [ ] T11.4: a real Shopee code exchange.
- [ ] T12.1: claim a made-up SN.
- [ ] CQ9 (§4): the two-SN probe.
- [ ] After the `feat/console-compact` deploy (step 19, T19.3): *Our order created* on a few
      cards against Seller Centre (older orders show it after their next sync); the Shopee card in
      Dev → Marketplaces (shop, authorization, tokens' time left) against Seller Centre; the
      operations monitor's browser zoom back to 100 %.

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
| MQ8 | What does a TikTok Shop / Tokopedia instant or same-day label carry? (Regular: QR + Code 128, both the courier's tracking number, round 11) | A claim takes the order id or a stored tracking number, so either kind of code works once the sync stored it | MARKETPLACE_DELTA |
| MQ13 | Should the sync respect partly cancelled lines? | Cancelled lines are left out of the quantity; revisit with the Shopee sync refactor, once it is seen to happen | MARKETPLACE_DELTA |
| S1, S13–S15 | Shopee endpoint details (S1, fill-in sheet); a printed package that goes dead (S13); what a claim marks printed in a split order (S14); tracking numbers at ready to ship (S15) | The delta's working defaults | SHIPPING_LABELS_DELTA round 3 |
| UX-T6, T7 | Count screen: skip the location scan? Task screens iterated once used | No for now; revisit after use | V2_UX §2.9, V2_TASKS_DELTA |

## 5. Active work

- **Tokopedia and TikTok Shop orders (v3, step 18): live** (v1.0.0, switch-on done 2026-12-13). Closed out 2026-12-12
  (T18.1–T18.10, T18.12's runbook, T18.13; merged to `dev` in #75, 2026-12-12). Pending:
  - the maintainer's dry run of the real workbook with the import's new checks (T18.7);
  - SKUs: 6 Shopee listings without a SKU or BOM, up to 34 TikTok Shop / Tokopedia listings
    without a SKU;
  - the switch-on stages (DEPLOY_RUNBOOK "v3"), each on the maintainer's go-ahead;
  - T18.11's device check and MQ8 (instant / same-day labels), device day 3; MQ13 (§4);
  - still unseen live (MARKETPLACE_SANDBOX_FINDINGS): dead refresh token behaviour,
    `PARTIALLY_SHIPPING`, rate limits, unpaid and bundle orders. Once these and MQ8 are
    settled, MARKETPLACE_DELTA and the findings move to `docs/archive/` too.

- **Shopee data handling, still undecided** (from the packages check, 2026-12-06; the
  reconciliation itself shipped as step 16): the sync fetch list (`shopee_service.py`) never
  polls `IN_CANCEL`, `TO_RETURN` and `RETRY_SHIP`: intended? Package suspects 4–6 are unconfirmed:
  `shipping_carrier` read from `package_list[0]` only; the tracking lookup keys on order status,
  not package `logistics_status`; `package_number` nullable in the column but required in the
  pydantic model. Orders frozen at `SHIPPED` stop refreshing: KNOWN_LIMITATIONS #19, countermeasure
  open (#18).
- **Item, carton and location labels** (review `docs/LABEL_PRINTING_SPEC.md`, delta
  `docs/LABEL_PRINTING_DELTA.md`, rounds 1–8; branch `feat/labels`, PR to `dev`). **Step 22**
  (T22.1–T22.7, P-304–P-313): T22.1 (layouts), T22.5 (Labels page) and T22.6 (item editing)
  accepted 2026-12-19 and archived. T22.2–T22.4 built, acceptance open: the printer setup notes,
  the labels API and the console-owned item fields. T22.7 (real prints and scans) is next: the printer setup on
  the server, now with the Epson for the A4 map. T22.8 (new layout, codes and map; delta round 10)
  built 2026-12-25, acceptance open; backend 2.2.0, console 0.6.0, to deploy with the clean-up.
- **Camera scanning (step 23, PR #99):** T23.1–T23.5 built, acceptance open; T23.6 (device day
  on the itel A6611L) todo. **Pinned for later: the camera scale.** The 2× zoom and the
  1920×1080 analysis size (P-317 revised, 2026-12-20) are first guesses from synthetic labels
  and the maintainer's photos (2026-12-21). Tune them on the itel with the scanner test's zoom
  chips (1×, 1.5×, 2×, 3×) and frame report: the dense SPXID tracking Code 128 first, then the
  13.5 mm item QR once printed (#101). Then settle `CAMERA_ZOOM` and the analysis size, and
  decide whether the hidden zoom chooser stays.
- **Shipping labels from the marketplace, order views by status, item images** (spec
  `docs/SHIPPING_LABELS_SPEC.md`, delta `docs/SHIPPING_LABELS_DELTA.md` rounds 1–3, 2026-12-21:
  images in the console only, on ready-to-ship cards; goal: a label-printed state in Order
  Checker). TikTok harness ready (`ship`, `label`, Development Shop only); Shopee waits for the
  fill-in sheet. First the sandbox label check (§3 above), then the plan. Revives the parked headless shipping-label printing.
- **CI follow-ups** (step 14 closed 2026-12-05): the label `run-integration` for the manual
  `integration` job from a PR (optional); the backlog items "Console end-to-end tests",
  "JWT signing keys 3072-bit" and "Console image as non-root" (§7).

## 6. Parked

### v3, and the v1 clean-up after it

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

- **Operations phones as devices, camera scanning:** planned as **step 23** (T23.1–T23.6,
  `docs/IMPLEMENTATION_PLAN.md`, 2026-12-19) from `docs/CAMERA_SCAN_SPEC.md` and
  `docs/CAMERA_SCAN_DELTA.md`; each task waits for the maintainer's go-ahead. The itel
  A6611L's screen (720×1612 at 320 dpi) is known (delta round 4). Status and the camera
  scale: §5.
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
- **Order Checker as the item master** (LABEL_PRINTING_DELTA D21): long term it supersedes the
  ERP; until then it runs alongside, and the console owns only the item fields edited there.
- **Listings sold without a marketplace BOM** (MQ18): worth a look when the to-record list shows
  many lines resolved by SKU alone.
- **Unused items flag** (MQ16): an additive "inactive" flag if needed.
- **Promote `StocksLog` to the stock source of truth** (only if needed).

### Console and accounts

- **The console's `/console/*` redirect** (P-300, archive/V1_CLEANUP_DELTA round 3): 301 to the
  same path without the prefix, kept "for this release" in 2.0.0 (bookmarks, the TikTok Redirect
  URL hint). Remove from `frontend/admin/nginx.conf.template` once no one lands there.
- **Disable a worker** keeping their history (Q43).
- **Translate CSV headers** (LQ7: English for now).
- **Overview numbers without a source yet** (CONSOLE_ONBOARDING_DELTA Q8): *workers logged in*
  (Admin; the workers list has no session state) and *changes today* (WMS; the Changes tab loads
  its own list). Each needs a small endpoint.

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

- **Shopee sync off the request path** (plan §5, now in the plan archive): auto-sync runs in the background; a requested
  sync still runs on the request path. With the sync refactor (§6).
- **Multi-worker readiness**: Redis pub/sub fan-out and a distributed sync lock for the Shopee fetch (ARCHITECTURE; the database upsert is already serialized by an advisory lock), and a single owner for JWT key rotation: every process starts `key_mgr.rotate_keys_task()` on the shared `data/keys` volume, so several workers would each rotate and prune (an advisory lock or a separate job; issue #100). Sessions and refresh tokens are already in PostgreSQL.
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
- **Code-rules architecture changes R4–R9** (`docs/CODE_RULES.md` §3; review of 2026-12-19,
  R1–R3 done in #87): R4 import query modules directly and retire `queries/__init__.py`'s
  re-export list (gradual); R5 the five services that raise `HTTPException` use
  `DomainException`; R6 split `routers/admin.py`; R7 split `import_service.py` into read, check
  and apply; R8 the server serves the order status groups (console copy drifts); R9 one console
  test hook (`data-test`). Not planned; a step of its own once the questions are settled.
- **Dormant hardening switches** (OPERATIONS "Dormant Hardening Switches"; KNOWN_LIMITATIONS #9 password length).
