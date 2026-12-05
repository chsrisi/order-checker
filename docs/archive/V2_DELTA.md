# v2: decision delta

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

This file records decisions made after [V2_SPEC.md](V2_SPEC.md), the "spec" (proposal, code
verification §10, feasibility §11). Where the two disagree, **this file wins**, and later rounds
win over earlier ones. Earlier rounds are not edited: a later round supersedes them.

**Nothing here is implemented yet.** The tasks come next, as a new step in
[IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md), once the questions marked "before planning"
are answered. Implementation starts only on the maintainer's go-ahead.

Legend:

- ~~struck~~: answered or superseded
- **✅** decided
- **⚠️ revisit**: decided, but there is a follow-up for the maintainer
- **❓ open**: not answered yet; the stated recommendation is the working default
- **📌 kept**: kept for reference, no action

---

## Delta 1 (2026-11-22)

### D1.1 Decisions received

| Ref | Decision | Status |
|---|---|---|
| Ops | **Two operator devices work at the same time.** The one backend process serves both, so "no multi-worker" (= one Uvicorn process) stands (spec §1, §10.1). | ✅ |
| V2-2 | **Drop the Windows operator client** as housekeeping, not tied to the v2 client. Becomes IMPLEMENTATION_PLAN **TH.3**. | ✅ |
| V2-3 / Q4 | The Vue admin is served at **`/console/`**, not `/admin/`. `/admin/*` stays the admin API, proxied by nginx as today. The Flutter admin stays at `/` until it retires (spec §10.3). | ✅ (supersedes V2-3's path) |
| V2-5 scope | `/v2` covers **what the operator client calls, plus the new device and OTA endpoints**. The admin API stays at the root, and so do the new admin endpoints for devices (`/admin/devices*`). The Vue admin uses root routes and v1-framed `/ws` (spec §10.2, §11.1 W6). | ✅ (narrows V2-5's "full surface") |
| APK host | **The backend serves the APK** and its metadata from a mounted volume, on the port the devices already use (spec §10.4, §11.1 W2). | ✅ |

### D1.2 Consequences

- **nginx:** add a `/console/` location (SPA fallback to `/console/index.html`; Vite assets are
  content-hashed, so `/console/assets/` can be cached `immutable`). **No `/v2` proxy is needed**,
  because the Vue admin does not call `/v2` and the client bypasses nginx.
- **Admin image:** a Node build stage is added beside the Flutter one, and one nginx serves
  both apps during the overlap.
- **`/v2` router:** registers the client operations one by one (`routers/v2/`). Whole routers are
  not re-included, because that would mirror admin operations (spec §11.1 W1). No register
  endpoint (the client v2 backlog drops the Register button).
- **TH.3 (Windows):** delete `frontend/client/windows/`. Update KNOWN_LIMITATIONS #7 and #8,
  SYSTEM_REFERENCE §1/§2/§12.1, ARCHITECTURE "Frontends", README, TESTING if needed. Run
  `flutter analyze && flutter test` in the client. Not tied to a v2 release.
- **Docs to correct when the v2 plan step is written:** KNOWN_LIMITATIONS #8 and
  IMPLEMENTATION_PLAN §5 still state A-5 ("`/v2` only for changed operations"). V2-5 + D1
  supersede it.

---

## Delta 2 (2026-11-22)

### D2.1 Decisions received

| Ref | Decision | Status |
|---|---|---|
| Q1 | Devices are **Newland MT67** (Android 11 with GMS, per Newland's datasheet). The scanner is set to **"simulate keystroke"** output, i.e. keyboard wedge. | ✅ |
| Q15 | **No device-owner mode** in the first round. | ✅ |
| Q16 | You own the devices: USB debugging and `adb` are available. Google Play services are present on the MT67 (see D2.2 on developer verification). | ✅ |
| Q17 | Rehearse OTA on **both** the API 30 emulator and the spare handset. | ✅ |
| Q18 | `applicationId` **`com.bakingholic.orderchecker`**. You generate and hold the keystore; the guide is spec §12. CI signing is tested later (spec §12.7). Sign locally until then. | ✅ (⚠️ CI later) |
| Q6 | Analysis requested: [V2_SERVER_ADDRESS.md](../V2_SERVER_ADDRESS.md). It recommends option **C** (domain via Cloudflare Tunnel as primary, LAN as fallback, introduced in stages; LAN only on the device day). | ❓ awaiting decision |

### D2.2 Consequences

- **Scanner input (W4):**
  - v2 starts with keyboard wedge, exactly like v1: a focused field, submit on the Enter suffix.
  - Newland also offers an **API (broadcast) output mode**: action `nlscan.action.SCANNER_RESULT`,
    extra `SCAN_BARCODE1`. That frees the UI from focus handling, but it needs a scanner
    setting changed on each device.
  - Keep it as a later, optional input path. Before relying on it, check the action and extra
    names on an MT67, because Newland documents them for its PDA family rather than for this
    model.
  - Record the wedge suffix (Enter or Tab) on the spare device.
- **Google services present → Android developer verification applies** (spec §12.6). OTA
  self-updates work today. Once enforcement goes global in 2027, they need the package
  registered with Google, or the per-device "advanced flow". New question **Q21**.
- **Play Protect** may warn on the first sideload, so expect an "install anyway" tap on the
  device day. Rehearse it on the spare device (Q17).
- **Device-day install path:** `adb install` (exempt from verification), then grant "install
  unknown apps" over `adb shell appops`. The browser-download path is not needed.
- **Q6 interim:** whichever way Q6 goes, the device-day build uses the LAN profile
  (`http://192.168.1.50:8000`). The configurable server profile (spec §4.5) is in the first
  build either way.

---

## Delta 3 (2026-11-22)

### D3.1 Decisions and corrections received

| Ref | Decision | Status |
|---|---|---|
| Q6 (fact) | **v1 runs on the devices as a Flutter debug build**; the LAN IP works only there. Cause found: the release manifest lacks the `INTERNET` permission (KNOWN_LIMITATIONS #10). The LAN IP and the cleartext rule are fine, so option A/C's LAN path stands. | ✅ corrected |
| Q7 | `frontend/client-android/` (Kotlin) and `frontend/admin-web/` (Vue). | ✅ |
| Q9 | Device credential = **device token** issued at enrollment, hashed in `auth.devices`, revocable per row. | ✅ |
| Q11 | **No local JWKS verification** in the v2 client; it reads `exp` only to decide whether to refresh first. | ✅ |
| Q12 | Android dependencies approved: Kotlin, Compose (BOM), AndroidX Activity/Lifecycle/Navigation, OkHttp, kotlinx.serialization, DataStore, WorkManager. Retrofit optional. No Firebase or Play services. | ✅ |
| Q13 | Vue dependencies approved: Vue 3, Vite, Vue Router, Pinia, Naive UI, `openapi-typescript` (build-time). | ✅ |
| Q14 | Typed clients are generated from **committed OpenAPI files** per surface (`backend/openapi/v2.json`, `admin.json`), checked against `app.openapi()` by a test. | ✅ |
| Relogin | **An operator relogin is cheap** (maintainer). Planned relogin windows are acceptable when they make the design simpler. | ✅ |

### D3.2 Q19: session store, PostgreSQL vs Redis

**Refresher: what Redis keeps, and why nothing has been lost so far**

- **Production Redis persists to disk.** It runs `redis-server --appendonly yes` on the named
  volume `redis-data` (`compose.prod.yaml`). Every write goes to the append-only file, which
  is fsynced every second by default.
- A container restart, a host reboot or a power cut reloads that file, so the data comes back.
  A power cut loses at most the last second of writes. The base `compose.yaml` (dev) has no
  `--appendonly` and falls back to Redis's periodic snapshots.
- So Redis restarts *have* happened (every power outage), and they lost nothing because of
  the append-only file, not by luck.
- What lives there (SYSTEM_REFERENCE §4.4):
  - **Shopee access/refresh tokens**, with no TTL. This is the one valuable item.
  - WS tickets (30 s), Shopee-config unlock tokens (120 s), login-failure counters, the
    last-seen egress IP.
- **Shopee tokens if the volume were lost:** `ShopeeTokenManager.get_token` falls back to the
  configured `SHOPEE_ACCESS_TOKEN`/`SHOPEE_REFRESH_TOKEN` and re-seeds Redis. Those configured
  values are the original ones and are probably stale, because Shopee rotates tokens on
  refresh.
- The first refresh then fails, the circuit trips, and Shopee calls answer 503 until an admin
  saves fresh tokens in **Config**. Sessions or relogins would not be the problem.
- Backups: RELEASE/OPERATIONS already list the `redis-data` volume (OPERATIONS "Backups" item
  2), separately from `pg_dump`.

**Weighing**

| Criterion | PostgreSQL session rows | Redis active-session keys |
|---|---|---|
| Per-request cost | **≈0.** `get_current_user` already loads the user row on every request (sync `def`, threadpool), and the session check joins into that same query. | One extra round trip. The Redis client is **async**, while `get_current_user` is a sync `def`, so it needs either an async rewrite of the dependency or a second, sync Redis client. |
| Redis unavailable | not involved | Choose **fail-open** (revocation silently off, like the login throttle) or **fail-closed** (every request 401, everyone logs in again after Redis returns). |
| Consistency | Same transaction as user deletion, password reset and device revoke, so no window where the user is gone but the session is alive. Matches the unit-of-work rule (SYSTEM_REFERENCE §3). | A second source of truth beside `refresh_tokens` (which is in PostgreSQL), so two writes in two systems for every login, refresh and revoke. |
| Durability / backups | In `pg_dump`, restored with everything else. | AOF volume, a separate backup item. Loss = a relogin, which is cheap (D3.1). |
| Admin "sessions per device" view, audit (`ip_address`, `agent`, `last_seen`) | A SQL query; finally writes the columns that are never written today (§14.3). | Needs key scans or secondary sets. |
| Expiry cleanup | Rows are deleted by the existing hourly `REFRESH_CLEANUP` task. | Native TTL. |
| Write load | `last_seen_at` throttled to one update per minute per session (nothing at two devices). | Cheap writes. |
| Multi-process readiness | Shared already. | Shared already. |

**Recommendation: PostgreSQL.** Cheap relogins take away Redis's main drawback (losing data),
but the fail-open/fail-closed choice, the second source of truth and the async/sync mismatch
remain. Redis would only win for speed at a scale this system doesn't have.

**Sketch for the plan:**

- `auth.sessions`: `id` (= `sid`), `username` FK, `device_id` FK nullable, `created_at`,
  `last_seen_at`, `revoked_at`, `ip_address`, `agent`.
- `refresh_tokens.session_id` FK with `ON DELETE CASCADE`. Rotation keeps the `session_id`.
- Access and refresh tokens carry `sid`.
- `get_current_user` loads the user and the live session in one query. Missing or revoked
  session → 401.
- Revocation: delete the session (which cascades to its refresh rows) and close its sockets
  (code 1008).

**`sid` rollout (new Q24):** since relogins are cheap, make `sid` **required** right away and
let every operator log in once in that release's window (RELEASE.md, like v0.4.0). That avoids
a 24 h "tokens without `sid`" grace path in the code. v1 then turns the 401 into a failed
refresh and the login screen (spec §10.6).

---

## Delta 4 (2026-11-22)

### D4.1 Decisions received

| Ref | Decision | Status |
|---|---|---|
| Q3 | The `/v2` backend ships in **v0.6.0**. | ✅ |
| Q5 | `/v2/client/latest` and the APK download need **no user token**. They are public at first and get a device credential after W5(b). Metadata is `latest.json` beside the APK, written by `scripts.publish_client_release`. | ✅ |
| Q19 | Sessions live in **PostgreSQL** (`auth.sessions`, D3.2). | ✅ |
| Q24 | `sid` is **required at once**, with one planned operator relogin in the v0.6.0 window. | ✅ |
| Q10 | Instant revocation for v1 too: **yes, by design** of Q19 + Q24 (D4.2). | ✅ |
| Q23 | **Skip** the v1 release-build fix; v1 stays as it is until it retires. | ✅ |
| Q6 | **Option C** ([V2_SERVER_ADDRESS.md](../V2_SERVER_ADDRESS.md)). Focus on **stage 1** (LAN) now; stage 2 is a maintainer runbook for later (that file, §7). | ✅ |
| Q6a / Q6b | Device hostname behind an **Access service token**; admin hostname behind **Access with e-mail one-time PIN**. | ✅ |
| Q6c | You configure the hostnames. The docs use the template `api.<domain>` / `ops.<domain>`. | ✅ |
| Q6d | Sync averages **4–5 s** (rarely more or less), far below Cloudflare's ~100 s. A review of the sync flow and its optimizations is pinned (Q25). | ✅ |
| Q6e | `192.168.1.50` is outside the DHCP range: effectively static. | ✅ |
| Q8, Q20, Q21 | Pinned for later: retirement criteria (Q8 default accepted as a draft), pilot order, Google developer registration. | 📌 |

### D4.2 Q10: why Q19 + Q24 give it for free, and the conditions

- Every v1 request already goes through `get_current_user`. Once that query also requires a
  live session row, a revoked v1 session gets **401 on its next request**.
- v1 then tries one refresh. The refresh token belongs to the same session, and its row was
  removed by the cascade, so the refresh fails too. v1 logs out to the login screen (spec
  §10.6).
- Because `sid` is required at once (Q24), there are no tokens without a session left to slip
  through.
- **Conditions the implementation must meet:**
  1. A revoke deletes the session and its refresh rows **in one transaction**.
  2. It closes that session's open sockets (code 1008). A socket is authenticated only at the
     handshake, so without this a v1 device keeps receiving live updates. Today
     `ConnectionManager` keys sockets by username; per-session closing needs the `sid` stored
     per socket at the handshake. The WS ticket must then carry the `sid`, not just the
     username.
  3. When v1 reconnects, the new ticket request fails with 401 → refresh fails → logout. That
     is v1's existing path.
- **v1 granularity:** v1 sessions have `device_id = NULL`, so for v1 the admin action is "log
  out this user everywhere". Password reset and user delete already do that, and become instant
  with this change.

### D4.3 Status

Every question marked "before planning" is answered. Next step in the flow: write the v2 step
(v0.6.0) in IMPLEMENTATION_PLAN.md, on your go-ahead.

**Plan written (2026-11-22):** IMPLEMENTATION_PLAN.md steps 6–8, with planning defaults P-9 to
P-21 (veto before step 6 starts) and the decision coverage in §6.1. Implementation starts on
your go-ahead, beginning with T6.0.

---

## Delta 5 (2026-11-23)

### D5.1 Decisions received

| Ref | Decision | Status |
|---|---|---|
| Q26 | Feature parity is **rebuilt, not ported**. The Flutter screens are not copied: their UX and usability are questionable in places. The v2 client and the Vue admin are designed and built **iteratively** for better UX. | ✅ |
| Q27 | The **device day is postponed** (T6.14 MT67 part, T6.16). Next: feature parity for **both** the client (T6.15) and the admin (step 7). Step 7 no longer waits for the device day; this supersedes P-17. | ✅ |
| Q20 | The first pilot round moves **one device** to v2. | ✅ (second device 📌) |
| – | v0.6.0 is tagged and deployed. Still to do: the v1 and laptop smoke tests, and publishing 2.0.0. Maintainer checklist: [V2_DEVICE_DAY_TODO.md](../V2_DEVICE_DAY_TODO.md). | ✅ |

### D5.2 Consequences

- **Parity means capability parity.**
  - Every v1 operation and business rule stays reachable in v2: the inventory in
    SYSTEM_REFERENCE §10, the T6.15 sub-task list, and the backlog items in V2_SPEC §4.3.
  - Layout, flow, navigation and wording are free.
  - The Flutter code is the reference for **rules and edge cases**, not for UX. Examples of
    rules: the order-number pattern, 404 → sync and retry once, over-quantity on resolved
    SKUs, and stock coming back on delete.
- **New definition of "done"** for T6.15b–f and T7.3–T7.9. A screen is done when:
  1. its functional checklist is covered and tested;
  2. the maintainer has accepted the UX after trying it (emulator for the client, dev server
     for the admin).

  This replaces "matches the Flutter screen".
- **Iterative.** A first version ships, then revisions follow, through OTA for the client and a
  redeploy for the admin. Later rounds can reorganise screens without a plan change, as long as
  the functional checklist holds.
- **Backend.** A better flow may need new fields or endpoints:
  - they go into `/v2` deliberately, with the snapshot (P-11), or into the admin API
    additively;
  - contract v1 stays frozen;
  - a UX change that would change business rules or order states is a delta decision, not a
    UX tweak (spec §3.3: v1 must still make sense of what v2 does).
- **Q8 retirement draft:** "every screen is ported" now reads "every v1 admin operation is
  covered in the Vue admin". It stays pinned.
- **Device day:** when it happens, the pilot device gets whatever parity has shipped by then. It
  keeps getting updates over OTA.

### D5.3 New questions

| Ref | Question | Working default | When |
|---|---|---|---|
| Q28 | How each screen is designed | A brief per screen in `docs/V2_UX.md` (a side discussion, created with the first brief). The brief covers: the user's goal, the v1 functional checklist, v1 UX problems, the proposed flow as a wireframe, and any backend change. You reply or approve; I build; you try it; revisions are later rounds in the same file. One screen at a time. | before the first screen |
| Q29 | Order between client and admin | Foundations first, in parallel, because they need no UX debate: T6.15a scan input and T7.1–T7.2 (Vue skeleton, login). Then the client screens by daily use (Inbound, Outbound, Stocks, Item finder, Account), with admin screens alternating (Orders and scan history, Users, Inventory, then the rest). | before T6.15b / T7.3 |
| Q30 | Known UX pain points in v1 and the Flutter admin | I draft a list from reading the code, at the top of V2_UX.md. You correct it and add what operators complain about. | before the first screen brief |

## Delta 6 (2026-11-23)

| Ref | Decision | Status |
|---|---|---|
| Q28 | The per-screen loop is accepted as proposed (D5.3): brief in [V2_UX.md](../V2_UX.md) → your approval → build → you try it → revision rounds in the same file. | ✅ |
| Q29 | The order is accepted as proposed (D5.3): foundations first in parallel (T6.15a, T7.1–T7.2), then client screens by daily use, alternating with admin screens. | ✅ |
| Q30 | Started: the draft problem list is in V2_UX.md §1. You correct it before the first screen brief (T6.15b Inbound). | ❓ (your review) |

## Delta 7 (2026-11-23)

| Ref | Decision | Status |
|---|---|---|
| A1 (V2_UX) | The admin console must be usable on **mobile and desktop**. | ✅ |
| A8 (V2_UX) | Admins do **not** change stock; stock stays read-only in the console. | ✅ |
| – | Client: a **home screen** with three buttons (Orders, Stockkeeping, Finder); the current username top right opens a **device info** screen (meta, username) with Log out. v1 screens may be **copied as a scaffold** first. | ✅ (scope: Q31–Q33) |
| – | Admin: a **dashboard** with device statuses and buttons; navigation in categorised groups: people & devices (workers, devices) · orders · stock info & finder. Sidebar on desktop; mobile layout is the agent's choice for round 1. | ✅ (details: Q34–Q38) |
| – | **Later, not near:** an optional interactive warehouse map in the client Finder and the admin stock info & finder (that is why stock info and finder are combined). | 📌 |
| – | Operations: the scanners are set to the **Enter** suffix (v1 used Enter to jump fields); v2 keeps Enter as default and may reuse it. | ✅ |

Briefs: [V2_UX.md](../V2_UX.md) §2.2 (client shell) and §2.3 (admin shell and dashboard), with
questions Q31–Q38 in V2_UX §4. Their working defaults apply unless you change them.

## Delta 8 (2026-11-23)

| Ref | Decision | Status |
|---|---|---|
| Q30 | The V2_UX §1 drafts stay as a **shared reference**; some items are intended behaviour or unrelated. They get answered implicitly in later iterations, not up front. | ✅ |
| Q31 | Working copy of v1. **Keep the pop-ups** (intended behaviour). The other fixes go in: Enter in Stockkeeping no longer runs "Set", deletes ask for confirmation, the selected order survives leaving the screen. | ✅ |
| Q32 | **Picking is the main** Orders view. Outbound stays a separate view: it was split so an admin can match a packed order (outbound done) to its picking (inbound). | ✅ |
| Q33–Q35, Q38 | Accepted as proposed (Q35: additive `online` flag on `GET /admin/devices`). | ✅ |
| Q36 | Accepted: shortcuts only; dashboard actions noted for a later iteration. | ✅ 📌 |
| Q37 | Groups: **Administration** (Workers, Devices, Settings = Shopee config) · **Orders** · **Warehouse** (stock info & finder, BOM). | ✅ |

## Delta 9 (2026-11-24)

You asked for the console's **Workers** and **Orders** pages. Workers needed no decisions.
For Orders, four v1 behaviours were asked about (Q39–Q42); every answer was the recommended
default. Briefs: [V2_UX.md](../V2_UX.md) §2.4 (Workers) and §2.5 (Orders).

| Ref | Decision | Status |
|---|---|---|
| Q39 | Hand-ticks on ongoing orders **stay, saved in this browser** (they survive a reload), shown apart from **Packed** (the label was scanned at outbound). No backend change. | ✅ |
| Q40 | Order history filters **on the server, by close time**, for completed orders and closed scans alike (v1 mixed ship-by and done date and filtered only loaded pages). Additive query parameters on the two `/admin/history` endpoints. | ✅ |
| Q41 | Period close with nothing selected is an **explicit "Close all N scans…"** that opens a review (scans per tag, how many orders become done) before anything is closed. | ✅ |
| Q42 | "Show previous close" is replaced by **history grouped by close**: one row per close, expandable to its scans and the orders it completed. Additive `GET /admin/history/closes`. | ✅ |

Consequences:

- Backend (admin API, additive): `closed_from`, `closed_to`, `closed_at` and `q` on
  `GET /admin/history/outbound` and `/admin/history/shopee/orders`; new
  `GET /admin/history/closes`. Operator contracts v1 and v2 are unchanged.
- **Finding (v1 behaviour, unchanged):** deleting a worker also deletes **all** their outbound
  scans, closed history included, and removes their name from completed orders. The console
  now says so in the delete dialog and points to a password reset as the way to stop someone
  without losing history. Whether delete should keep history is Q43.

## Delta 10 (2026-11-24)

| Ref | Decision | Status |
|---|---|---|
| D9 | Workers and Orders round 1 **accepted**. | ✅ |
| Q43 | Deleting a worker keeps its v1 behaviour for now (the dialog warns). A **"disable worker"** that keeps history is pinned for later. | ✅ 📌 |
| – | Next: the console's **Settings** page (Shopee connection), brief in [V2_UX.md](../V2_UX.md) §2.6. No backend change. | ✅ |

## Delta 11 (2026-11-24)

The Orders page round 4 (the brainstorm in [V2_ORDERS_SPEC.md](V2_ORDERS_SPEC.md), prototype in
`prototypes/orders/`) was checked against the code, and its questions are decided in a side file,
[V2_ORDERS_DELTA.md](V2_ORDERS_DELTA.md) (Q44–Q50 and F4). Key points: labels match
case-insensitively on the server too; the ship-by cutoff for ongoing orders is removed; Shopee
auto-sync runs on the server; History gets a search and a lookup endpoint (all additive, except
the two behaviour changes named).

## Delta 12 (2026-11-27)

A to-do review with the maintainer (device day and the 2.0.0 publish left out).

| Ref | Decision | Status |
|---|---|---|
| – | v1 smoke test on both scanners (V2_DEVICE_DAY_TODO B) done: all good. | ✅ |
| – | **T6.15b Inbound and T6.15c Outbound are superseded** by the picking simplification (T6.17–T6.20): Picking is the Orders view (Q32), and T6.20 built Picking and Outbound. No separate brief. | ✅ |
| – | T6.20 (Android Picking and Outbound) and the login requests L1–L9 (T6.21–T6.23, T7.12) are **good on the emulator**. Final acceptance is pinned for the device day and operators' feedback; not a priority. | ✅ 📌 |
| – | **Stockkeeping** (T6.15e) had **no brief**: only the v1 problems C11–C12 (V2_UX §1.1), the scaffold fixes (Q31) and the functional list in the plan. It needs a brief before its rebuild. | ✅ |
| – | **Finder** (client T6.15d and the console's Stock & finder): v1's Finder is unfinished and **how operators should use it is still unclear**. Not now. A proposal for later is in [V2_UX.md](../V2_UX.md) §3.1. | 📌 |
| – | Console **Stock & finder and BOM**: unfinished in v1 too, like the client. **BOM is to be planned for deprecation**, so it is not rebuilt in Vue now (Q85). | 📌 |
| – | TH.3 (drop the Windows operator client) done. | ✅ |
| – | Light/dark toggle and localization (V2_ORDERS_SPEC §12) are on the backlog (IMPLEMENTATION_PLAN §5). | 📌 |

Consequences:

- **T7.11 (retire the Flutter admin)** needs every v1 admin operation in Vue. The Flutter
  admin's Stocks, Finder and BOM views are the gap. With BOM deprecated, the gap is Stocks
  (read-only table, search, CSV export) and Finder.
- BOM is not only the admin view: `bom_*` tables expand order lines into the components that
  Picking shows (`order_payload._components`). What "deprecation" removes decides how large the
  task is (Q85).

## Delta 13 (2026-11-27)

| Ref | Decision | Status |
|---|---|---|
| Q85 | **Only the admin BOM view** is deprecated: it is not rebuilt in Vue and goes with the Flutter admin (T7.11). The BOM backend stays; it is used throughout. | ✅ |
| Q86 | Localization covers both apps; **Android first**. It sits next to Stockkeeping and Stock & finder in the order. | ✅ |
| – | **Step 8 is brought forward.** Switching the worker on a device from the console needs device commands (T8.4 `logout`, `assign_user`), which in practice need step 8's device trust (T8.1). The worker-switch spec plans how much of step 8 comes first. Other tasks may drop in priority for it. | ✅ |
| – | **Order of work:** (1) deleting entries from the worker list on the device, and the console theme toggle; (2) spec for the worker switch from the console (with step 8); (3) spec for tasks. Stockkeeping, Stock & finder and localization come close together; the maintainer prepares Stockkeeping and Stock & finder separately. | ✅ |
| – | **Later, in this order:** barcode rules as configuration (after localization), then the Tokopedia / TikTok Shop integration (`MARKETPLACE_REVIEW.md`) and the UOM stock logic (Q82) at the same priority: the barcode system has to be modernised before either fits. | 📌 |

## Delta 14 (2026-11-28)

| Ref | Decision | Status |
|---|---|---|
| – | The console's **Orders** group is renamed **Operations**. **Tasks** moves there from Warehouse, next to Orders (`/tasks`; the old `/warehouse/tasks` redirects). Replaces the group names of D8 / Q37. | ✅ |
| Q85 | ⚠️ Revisited: the **BOM page is removed from the v2 console** entirely (it was a placeholder linking to the classic admin). The BOM backend stays (Delta 13). | ✅ |

## Delta 15 (2026-11-28)

| Ref | Decision | Status |
|---|---|---|
| – | **Both scanners run v2**, build 3 (2.1.0), tested and used in operation (device day 1, V2_DEVICE_DAY_TODO). | ✅ |
| – | **v1 sunset:** the maintainer observes one operating week on v2, then sunsets v1. | 📌 |
| – | **After the sunset: clean up and remove v1**: the root (v1) operator routes and their contract tests, the Flutter operator client, and the versioning leftovers (KNOWN_LIMITATIONS #8 "Cleanup when v1 is sunset"). Planned as its own step once the sunset is confirmed. | 📌 |
| – | **Then the console takes the base path:** with v1 removed, the Flutter admin ("classic admin" at `/`) is retired too (T7.11), and the Vue console moves from `/console/` to `/` (nginx, Vite `base`, the console's "Classic admin" link, OPERATIONS). Same step as the v1 removal or right after it. | 📌 |
| – | Device-day fixes ship as **build 4 (2.1.1)**; build 3 (2.1.0) is what the scanners run. | ✅ |
| – | No-SKU order lines stay separate (BOM_RESOLUTION_TEST_REVIEW Q5) ship as **build 5 (2.1.2)**. | ✅ |

## Delta 16 (2026-12-01)

| Ref | Decision | Status |
|---|---|---|
| – | **UX accepted:** console Stock & finder (T7.13), Android guided stockkeeping (T6.15e), console Tasks (T9.3), Android Tasks (T9.4). Feedback from operations is still to come; it arrives as follow-up rounds, not as open acceptance. | ✅ |
| – | **Device day 2 postponed again** (T6.14 MT67 part, T6.16). | 📌 |
| – | **Marketplace sandbox runs in parallel**, before barcode rules: the maintainer tests the TikTok Shop Partner API (Tokopedia) endpoints, mirroring our Shopee calls, and checks the orders against today's schema, lightly. Spec and harness: [MARKETPLACE_SANDBOX_SPEC.md](../MARKETPLACE_SANDBOX_SPEC.md), `tools/marketplace-sandbox/`. No backend change. Its label findings feed the barcode rules spec. Order of building is unchanged (Delta 13): localization, barcode rules, then marketplaces and UOM. | ✅ |
| – | **Stock sync with marketplaces** (pushing our stock levels to Shopee and Tokopedia) is a future item: it needs the marketplaces' stock endpoints and the stock system used in full. Out of scope for the near future (backlog). | 📌 |
| Q86 | ⚠️ Extended: localization is next, with **Indonesian as the default** language and English as the second. Spec: [V2_LOCALIZATION_SPEC.md](V2_LOCALIZATION_SPEC.md) (questions LQ2–LQ9). | ✅ |

## Delta 17 (2026-12-02)

| Ref | Decision | Status |
|---|---|---|
| – | **Marketplace integration parked, moves to v3.** The TikTok Shop developer registration (needed for the sandbox) is more hassle than expected. What's done stays: the harness (`tools/marketplace-sandbox/`), the official pages (`docs/external/tiktok-shop/`), and the docs-only findings ([MARKETPLACE_SANDBOX_FINDINGS.md](../MARKETPLACE_SANDBOX_FINDINGS.md): every assumption settled except what only a real call answers). No API call was made. | 📌 |
| – | **Shopee sync refactor parked with it, also v3.** Q25 is reviewed in [SHOPEE_SYNC_REVIEW.md](../SHOPEE_SYNC_REVIEW.md) (measure, one-order lookup on claim, incremental sync, KNOWN_LIMITATIONS #17); its questions SR1–SR7 stay open. It goes with the marketplace work because both should share one sync loop (review S12). | 📌 |
| – | **Labels:** no label API, for Shopee or TikTok Shop: labels are printed from each seller dashboard. Headless printing is an optional feasibility check on device day (V2_DEVICE_DAY_TODO). | ✅ |
| – | **Closing v2.** v2 stops being a label once a selection of the remaining todo features is done (not necessarily the whole plan), in line with the v1 sunset (Q8); that is the last large v2 refactor. Closing means a docs clean-up and archive pass and a trimmed backlog. Afterwards, new features follow the same planning and implementation flow (CLAUDE.md), named as normal features of the current version, without the `V2_` prefix. Marketplace integration and the Shopee sync refactor come in as **v3**. | ✅ |
| Q87 | Which remaining features close v2? | Open (see the table below). | before the close-out | ❓ |


## Delta 18 (2026-12-05): v2 closed

| Ref | Decision | Status |
|---|---|---|
| Q87 | **v2 closes now**, without a further selection of features. Everything not fully done (open tracker rows, acceptance waits, open questions, parked work and the backlog) is carried in [TODO.md](../../TODO.md), which the maintainer reviews. Nothing in it counts as done unless it is explicitly marked done. | ✅ |
| – | **After v2:** new features are normal features of the current version (v2): no `V2_` prefix, same planning flow (CLAUDE.md). | ✅ |
| Q8 | ⚠️ Revisited: **v1 retires with the v3 release**, not after one observed operating week (Delta 15). The v1 clean-up (V2_PICKING_DELTA R1.4, KNOWN_LIMITATIONS #8 "Cleanup when v1 is sunset", T7.11, the console moving to `/`) goes with it. | ✅ |
| – | ⚠️ Revisits Delta 17: **the marketplace review and sandbox continue now**, not parked: the TikTok Shop developer approval came through, so real sandbox calls can be made ([MARKETPLACE_SANDBOX_SPEC.md](../MARKETPLACE_SANDBOX_SPEC.md)). Building the integration is not decided by this round (Delta 17 put it in v3). | ✅ |
| – | **Docs close-out:** the v2 specs, deltas and reviews whose work is built move to [archive/](README.md) with a dated banner; the active guides stay. The plan's backlog (§5) moves to TODO.md. | ✅ |

### Consequences

- This file moves to the archive with this round. Its open-questions table below is frozen as
  of today; the rows still open (Q20, Q21, Q22, Q43, Q84) are carried in TODO.md.
- The release that carries this close-out also ships Android 2.5.0 (versionCode 9) and steps
  8 and 13; their acceptance waits for device day 2 (TODO.md).

---

## Open questions and things to revisit

"When" says by when an answer is needed: **before planning** (the plan step can't be written
without it), **before device day** (it decides what the first APK must contain), or **later**.

| Ref | Question | Working default (recommendation) | When | Status |
|---|---|---|---|---|
| Q1 | ~~Scanner model / delivery~~ | Newland MT67, keyboard wedge ("simulate keystroke"); Newland broadcast API optional later (D2.2) | – | ✅ |
| Q2 | ~~Number of devices~~; device-owner/MDM possible? | Two devices (D1). MDM: see Q15. | – | ✅ / Q15 |
| ~~Q3~~ | ~~Release for the `/v2` backend~~ | v0.6.0 (D4) | – | ✅ |
| ~~Q4~~ | ~~Admin API vs static path~~ | `/console/` (D1) | – | ✅ |
| ~~Q5~~ | ~~Update endpoints: auth? metadata?~~ | No user token; `latest.json` beside the APK (D4) | – | ✅ |
| ~~Q6~~ | ~~Client server address~~ | Option C, stage 1 now; stage 2 runbook in V2_SERVER_ADDRESS §7 (D4) | – | ✅ |
| ~~Q7~~ | ~~Directory names~~ | `frontend/client-android/`, `frontend/admin-web/` (D3) | – | ✅ |
| Q8 | Criteria and date for retiring v1 and the Flutter admin | ⚠️ **Delta 18: v1 retires with the v3 release.** Earlier draft: v1 retires after both devices run v2 for 2 weeks with no fallback; the Flutter admin after every v1 admin operation is covered in Vue (D5) and used for 2 weeks; then one major backend release removes v1. Picking clean-up for that release: [V2_PICKING_DELTA.md](V2_PICKING_DELTA.md) R1.4. | later | 📌 |
| ~~Q9~~ | ~~Device credential~~ | Device token issued at enrollment (D3) | – | ✅ |
| ~~Q10~~ | ~~Instant revocation for v1~~ | Yes, by design of Q19 + Q24; conditions in D4.2 | – | ✅ |
| ~~Q11~~ | ~~Local JWKS verification in v2~~ | Dropped (D3) | – | ✅ |
| ~~Q12~~ | ~~Android dependencies~~ | Approved list (D3) | – | ✅ |
| ~~Q13~~ | ~~Vue dependencies~~ | Approved list, Naive UI (D3) | – | ✅ |
| ~~Q14~~ | ~~Typed client source~~ | Committed OpenAPI files per surface (D3) | – | ✅ |
| ~~Q15~~ | ~~Device-owner mode on device day~~ | No, first round (D2) | – | ✅ |
| ~~Q16~~ | ~~USB debugging / Google Play services~~ | Owned devices, `adb` available; GMS present (D2) | – | ✅ |
| ~~Q17~~ | ~~Rehearsal target~~ | Emulator **and** spare handset (D2) | – | ✅ |
| ~~Q18~~ | ~~`applicationId` and keystore~~ | `com.bakingholic.orderchecker`; your keystore; guide spec §12 (D2) | – | ✅ (⚠️ CI signing later, §12.7) |
| ~~Q19~~ | ~~Session store~~ | PostgreSQL (D3.2, D4) | – | ✅ |
| Q20 | Pilot order | First round: one device (D5). The second follows after a full day on v2 without falling back. | later | ✅ / 📌 |
| Q21 | Google developer registration before the 2027 global enforcement (spec §12.6) | Register the package (full distribution) once the key exists; fallback: the per-device advanced flow. | before 2027 | 📌 |
| Q22 | Newland broadcast scan API (`nlscan.action.SCANNER_RESULT`) | Later and optional; verify the names on the spare MT67 first. Wedge stays the default. | later | 📌 |
| ~~Q23~~ | ~~Fix the v1 release build~~ | Skip (D4) | – | ✅ |
| ~~Q24~~ | ~~`sid` rollout~~ | Required at once, one planned relogin (D4) | – | ✅ |
| Q25 | Review the Shopee sync flow and its optimizations (4–5 s today, on the request path) | Reviewed in [SHOPEE_SYNC_REVIEW.md](../SHOPEE_SYNC_REVIEW.md); the refactor is parked for v3 with the marketplace work (Delta 17). | v3 | 📌 |
| ~~Q26~~ | ~~Port or rebuild the Flutter screens~~ | Rebuild iteratively for better UX (D5) | – | ✅ |
| ~~Q27~~ | ~~Device day before parity?~~ | Postponed; parity for client and admin first (D5) | – | ✅ |
| ~~Q28~~ | ~~Per-screen design loop~~ | Accepted (D6) | – | ✅ |
| ~~Q29~~ | ~~Client vs admin order~~ | Accepted (D6) | – | ✅ |
| ~~Q30~~ | ~~v1 / Flutter admin UX pain points~~ | Kept as a shared reference, answered in later iterations (D8) | – | ✅ |
| ~~Q31–Q38~~ | ~~Client shell scope, admin naming, device status, nav~~ | Decided (D8) | – | ✅ |
| ~~Q39–Q42~~ | ~~Admin Orders: hand-ticks, history filters, close all, previous close~~ | Decided (D9) | – | ✅ |
| Q43 | "Disable worker" that keeps history (deleting erases a worker's outbound scans and their name on completed orders) | Kept as is for now (D10); disable needs an additive column and a contract check. | later | 📌 |
| ~~Q44–Q50~~ | ~~Orders round 4: label case, courier fallback, picking states in Android, desktop layout, auto-sync, history search, housekeeping~~ | Decided in [V2_ORDERS_DELTA.md](V2_ORDERS_DELTA.md) Round 2 (with F4: the ship-by cutoff is removed) | – | ✅ |
| ~~Q51–Q58~~ | ~~Orders: auto-close on SHIPPED, History by day, time zone, night pause of auto-sync~~ | Decided in [V2_ORDERS_DELTA.md](V2_ORDERS_DELTA.md) Round 4 (exact label matching replaces Q44) | – | ✅ |
| Q84 | Finder: who uses it, when, and what should it answer? | Proposal in [V2_UX.md](../V2_UX.md) §3.1 (questions F1–F4 there). | before its brief | 📌 |
| Q9 | ⚠️ Revisited for the worker switch: device calls use Keystore key signatures now; the device token waits for T8.2 | [V2_WORKER_SWITCH_DELTA.md](V2_WORKER_SWITCH_DELTA.md) W3 | – | ✅ ⚠️ |
| ~~Q85~~ | ~~BOM deprecation scope~~ | The admin view only; the BOM backend stays (Delta 13). The v2 console has no BOM page (Delta 14) | – | ✅ |
| ~~Q86~~ | ~~Localization scope~~ | Both apps, Android first (Delta 13) | – | ✅ |
| ~~Q87~~ | ~~Which remaining todo features close v2?~~ | None more: v2 closes now, the rest is carried in TODO.md (Delta 18) | – | ✅ |
