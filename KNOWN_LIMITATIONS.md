# Known Limitations

This document tracks known architectural, library, and system limitations within the codebase, along with recommended countermeasures and guidance for agents and developers.

---

## Agent Guidelines for Known Limitations

1. **Consult Prior to Debugging**: When debugging or completing tasks, review this document first to see if an issue or pattern has already been identified and has a recommended countermeasure.
2. **Mandatory Updates**: Whenever you encounter a new issue or implement a fix prompted by a user, you **must** update this file. Record the problem, the countermeasure, and a short reference to the fixed code. This maintains historical context and increases efficiency for subsequent agent invocations.
3. **Do Not Fix Blockers Unless Instructed**: If task completion is blocked by a known limitation, **DO NOT** attempt to fix the underlying limitation unless explicitly requested by the user. Instead, report the issue and provide a direct reference to the code affected by the limitation.

---

## Active Limitations & Countermeasures

### 1. SQLAlchemy ORM Session & Lazy Loading
- **Issue**: The project is not yet thoroughly tested for SQLAlchemy ORM usage. Operations may encounter runtime errors such as:
  ```text
  <object> is not bound to a session on attr read/update
  ```
  This typically occurs when attributes or relationships are lazily loaded on a detached instance outside an active session context.
- **Countermeasure**:
  - Update the query or ORM model implementation to use **eager loading** (e.g., `selectinload`, `joinedload`, or relationship configuration `lazy="selectin"`) rather than relying on default lazy loading.
  - Ensure operations accessing model relationships occur within the scope of an active database session.
- **Code References**:
  - *Add references here when fixes/patterns are implemented.*

---

### 2. API Stability & Production Hardening
- **Issue**: The admin API and backend internals still change between releases. Production hardening is tracked in `docs/IMPLEMENTATION_PLAN.md`. Startup rules per environment (`APP_ENV`), the production compose override, Redis auth, login throttling and request size limits are in place (step 2).
- **Countermeasure / Impact**:
  - The **operator client** API is contract v2, which only grows and is protected by contract tests (see #8). Only the admin API and backend internals may change freely.
  - When making backend changes, keep `docs/API.md` updated with the latest endpoint specifications to prevent contract mismatches.
- **Code References**:
  - Backend API routers: `backend/`
  - API documentation: `docs/API.md`

---

### 3. Backend Settings & Version Metadata Synchronization to Frontends
- **Issue**: Backend settings, runtime configuration flags, and active bypass schemes (such as `MOCK_ORDER_BYPASS` and `STOCK_LOCATION_MODE`) are not synchronized to the frontend applications (Client and Admin). Furthermore, frontends have no built-in mechanism for discovering backend application update/version metadata or server configuration states.
- **Countermeasure / Impact**:
  - Frontends operate under default architectural assumptions and cannot dynamically reflect backend bypass modes (e.g. automatically adjusting single-location vs. multi-location stock UX or displaying active bypass banners).
  - Developers and operators testing the system must ensure frontend workflows align with the server's configured `.env` flags.
- **Partly resolved (v0.5, T4.7)**: the backend now publishes `GET /meta`: API version,
  supported client contract range, `app_env`, `stock_location_mode` and feature flags. The
  console and the operator app (`/v2/meta`) read it. Pushing changes in real time remains open.
- **OTA resolved for the v2 operator app (v0.6.0, T6.5)**: the backend serves
  `GET /v2/client/latest` and the APK; `min_supported_version_code` forces updates (426 /
  close 4426). (The v1 Flutter client, which could not, was removed in 2.0.0.)
- **Future High-Level Plan & Context**:
  - Resolving this synchronization gap is scheduled as a primary objective of the upcoming **Sync Milestone**.
  - In the Sync Milestone, the architecture will introduce:
    - **Over-The-Air (OTA) Updates**: Automated version check, compatibility negotiation, and OTA distribution of client/admin app updates.
    - **Dynamic Settings Synchronization**: Real-time broadcast and REST query capabilities for server-side settings, feature flags, and active bypass schemes, allowing frontends to dynamically adapt their UI and display active bypass states.
- **Code References**:
  - Backend configuration: `backend/src/config.py`, `backend/src/services/queries/stocks.py`, `backend/src/services/shopee_service.py`
  - Frontend state: `frontend/admin-web/src/stores/`, `frontend/client-android/app/src/main/kotlin/com/bakingholic/orderchecker/meta/`

---

### 4. Client Frontend Screen Real Estate & Card Layout Design
- **Issue**: Mobile and handheld scanner client devices operate under very limited screen real estate. When UI components implement fixed/frozen card headers above nested scrollable lists within constrained containers, the remaining scrollable area becomes too small to view useful item details or progress efficiently.
- **Countermeasure / Design Guideline**:
  - Avoid freezing card headers or nesting inner `ListView`s under fixed headers within constrained vertical layouts on the client frontend.
  - Build composite cards so that the entire card scrolls as a single unified scroll view (e.g. placing header padding, dividers, and item tiles together in a `ListView` or `SingleChildScrollView`). This allows the header to scroll out of view when operators need to inspect long item/BOM lists.
  - Maintain compact vertical padding and prioritize whole-card scrolling across all client scanner views.
- **Code References**:
  - Operator app screens: `frontend/client-android/app/src/main/kotlin/com/bakingholic/orderchecker/ui/`

---

### 5. Inventory Is Deduct-at-Pick, Not Reserved (resolved for restores in v0.5 / T4.3)
- **History**: picks once deducted stock without recording where it came from, so a deleted
  pick could not be restored and a concurrent pick could lose an update.
- **Now**:
  - One engine (`backend/src/services/queries/stocks.py`) with a `LocationPolicy` per
    `STOCK_LOCATION_MODE`.
  - Row locks, per-bin allocations (`orders.pick_stock_allocations`) and a structured
    `stocks_log`.
  - A delete restores exactly what was deducted.
  - Shortfalls still never block a pick (HTTP 200, logged `pick_shortfall`; see #14). See OPERATIONS
    "Inventory".
- **Remaining limits**:
  - Stock is *deducted* at pick time, not reserved until outbound close (stock Q6). Revisit
    only if the Integration milestone needs available versus on-hand stock.
  - There is no shortfall or reconciliation report yet (stock Q5: admin-only, later).
  - There is no per-item default bin. Deduction uses location order only.
  - A concurrent restore that recreates the same deleted bin can fail one request on the
    unique index. It is rare; retrying succeeds.
- **Code References**: `queries/stocks.py` (`apply_stock_update`, `deduct_for_pick`,
  `move_pick_quantity`, `restore_for_pick`), `queries/pick_items.py`,
  `tests/integration/test_stock_engine_pg.py`.

---

### 6. Environment File Inspection & Secret Isolation
- **Issue**: Active `.env` files in `backend/` and `frontend/admin/` contain live runtime secrets, database passwords, API signing keys, and production endpoints. Inspecting, grepping, or listing `.env` files via automated tools can trigger permission denial errors or risk leaking sensitive credentials into chat transcripts and logs.
- **Countermeasure**:
  - Automated agents, subagents, and tools **must never inspect, read, grep, or print active `.env` files**.
  - All automated agents must exclusively inspect `.env.example` templates (`backend/.env.example` and `frontend/admin/.env.example`) to discover available configuration keys, format specifications, and defaults.
  - Active `.env` files are strictly reserved for production use and manual local deployment.
- **Code References**:
  - Backend configuration template: `backend/.env.example`
  - Frontend configuration template: `frontend/admin/.env.example`
  - Agent instruction files (`CLAUDE.md`) point here; this file is the source of the rule.

---

### 7. Flutter Web Cross-Platform WebSocket Channel (admin web only)
- **Scope**: only the **admin** app runs in a browser. The operator client's web build was
  dropped (delta D2.1), so its `IOWebSocketChannel.connect` (`dart:io`) is correct for its
  Android target (the Windows build was dropped too, TH.3). Earlier review item F-H7 no longer applies to it.
- **Rule for browser code**: `IOWebSocketChannel.connect` (from `package:web_socket_channel/io.dart`)
  crashes with `UnsupportedError` in a browser. Use `WebSocketChannel.connect(uri)` from
  `package:web_socket_channel/web_socket_channel.dart`, which picks `HtmlWebSocketChannel` on
  web and `IOWebSocketChannel` elsewhere.
- **Code References**: `frontend/admin/lib/app_state.dart` (uses `WebSocketChannel.connect`).

---

### 8. Operator Client API: Contract v2 Only Grows
- **Issue**: The operator app (`frontend/client-android`) updates over the air, but not every
  scanner installs an update at once: a backend release must keep working with every app build
  still in use (down to the published `min_supported_version_code`).
- **Policy**:
  - The operator API is **contract v2**, under `/v2` (`docs/API.md`, `docs/SYSTEM_REFERENCE.md`
    §10). Only **additive** changes: new optional response fields, new endpoints, new WebSocket
    event types. Guarded by `tests/test_client_contract_v2.py` (snapshot
    `tests/contracts/client_v2.json`) and `tests/test_ws_contract_v2.py`.
  - **Breaking changes need a new contract** served side by side (as v1 and v2 were from v0.6.0
    to 2.0.0), or a forced update through `min_supported_version_code` once every device can take
    it. One planned narrowing: the old "shopee" order names (T18.3), removed by T21.5 once every
    scanner runs 3.0.0.
  - Supported targets: the operator app on **Android** only; the console in a browser (desktop
    and phone). The console ships with the backend, so the admin API and the root routes it uses
    (`/auth/admin`, `/auth/refresh`, `/auth/logout`, `/auth/ws-token`, `/meta`, `/items/find`,
    `/outbound/close`, `/shopee/reset-cache-state`, `/ws`) may change between releases.
  - **Production is not strictly uptime-sensitive.** Short outages and maintenance windows are
    acceptable.
  - Deploy constraints: do not change `JWT_ISSUER`/`JWT_AUDIENCE` (or `APP_ENV`, which sets their
    defaults) and do not replace `data/keys` outside a planned forced-relogin window
    (`docs/DEPLOY_RUNBOOK.md`).
- **History**: contract v1 (the root operator routes, the Flutter client, frozen since
  `docs/archive/BRANCH_SPLIT_DELTA.md`) was served beside v2 from v0.6.0 and **removed in
  2.0.0** (IMPLEMENTATION_PLAN step 21, `V1_CLEANUP_DELTA.md`), with registration and the public
  JWKS endpoint.
- **Versioning**: the backend (server) version and the API contract version are separate. The
  server version is SemVer per release (`pyproject.toml`, `server_version` in `/meta`); the
  contract version is an integer (`client_contract` in `/meta`, now `{min: 2, max: 2}`) that
  changes only on a breaking operator-API change. The admin API is unversioned.
- **Cleanup when v1 is sunset**: the `config.API_VERSION` alias and the `API_VERSION`
  environment name (renamed `SERVER_VERSION`) go with T21.4. `api_version` stays in `/meta` and
  `/v2/meta` as a permanent alias of `server_version` (V1_CLEANUP_DELTA Q8): the app 3.0.0
  requires it.
- **Code References**:
  - Contract inventory: `docs/SYSTEM_REFERENCE.md` §10
  - Contract tests: `backend/tests/test_client_contract_v2.py`, `backend/tests/test_ws_contract_v2.py`;
    the console socket: `backend/tests/test_ws_console.py`

### 9. Dormant Password Minimum Length (Admin-Created Accounts)
- **Issue**: Passwords set through the admin app (`POST /admin/users`, `POST /admin/users/{username}/password`) accept any length from 1 character. A minimum length rule is written in the code but **commented out**.
- **Countermeasure**: The rule is a dormant hardening switch tagged `HARDENING(password-min-length)` in `backend/src/models.py` (`AdminUserCreate`, `AdminPasswordReset`), with a matching commented-out test in `backend/tests/test_admin_users.py`. Enable it by following `docs/OPERATIONS.md` → "Dormant Hardening Switches". Enabling it is a normal backend release with no client impact.
- **Scope**: It applies only to **new or reset** passwords. Existing passwords keep working at login, and the login requests (`UserAuth`) are unaffected.
- **Code References**: `backend/src/models.py`, `backend/tests/test_admin_users.py`

### 10. (Removed) v1 Operator Client Ran as a Debug Build
- Resolved by removal: the Flutter operator client left in 2.0.0 (IMPLEMENTATION_PLAN T21.1).
  The Kotlin app declares `INTERNET` in its main manifest and ships signed release APKs.

### 11. Console Sends a Wrong Shopee-Config Password Twice
- **Issue**: In the Vue console (Settings), one wrong admin password at "Unlock" reaches
  `POST /admin/shopee-config/unlock` **twice**, so the backend logs two failed unlock attempts
  (`Shopee config unlock failed: Incorrect password ...`) for one try. The user sees one
  "Incorrect password".
- **Cause**: The unlock endpoint answers a wrong password with **401**, the same status as an
  expired access token. The console's `HttpClient.send` treats every 401 as an expired session:
  it refreshes the tokens once and retries the request, which fails again with 401.
- **Impact**: Harmless today: no lockout counts unlock attempts, and the refresh succeeds.
  Keep it in mind when reading the logs, or before adding a lockout or rate limit to the unlock
  endpoint, since each wrong password would count double.
- **Countermeasure (not applied)**: either let the client skip the refresh-and-retry for this
  call (for example a per-request flag), or have the backend answer a wrong password with
  another status such as 403. The second is an admin API change: the Flutter admin
  (`config_view.dart`) would need checking too.
- **Code References**: `frontend/admin-web/src/api/http.ts` (`send`),
  `frontend/admin-web/src/stores/shopeeConfig.ts` (`unlock`),
  `backend/src/routers/admin_shopee.py` (`unlock_shopee_config`)

### 12. Orders That Can Never Show "Picked", and Orders That Stay Ongoing
- **Issue (a)**: An order with a BOM line that has no SKU (a custom item: `component_sku` is
  empty, shown as "No SKU") stays *Picking* in the console and the Android client: a pick always
  resolves to a catalog SKU, so that line can never be picked.
- **Issue (b)**: Since the ship-by cutoff was removed (V2_ORDERS_DELTA F4), an order stays
  ongoing until the sync sees it leave READY_TO_SHIP / PROCESSED / RETRY_SHIP, or a close
  completes it. An order whose detail Shopee stops returning, or a synthetic order from
  `scripts.seed_dev` under `MOCK_ORDER_BYPASS`, stays ongoing for good.
- **Impact**: Visible, not hidden: (a) each no-SKU item is its own line labelled "No SKU"
  (before 2026-12-01, all of an order's no-SKU items merged into the first one's line:
  BOM_RESOLUTION_TEST_REVIEW §6); (b) the card is tagged *Late*. The admin can hand-tick either one.
- **Countermeasure (not applied)**: (a) let the BOM name a catalog SKU for custom items;
  (b) if stuck orders show up in practice, a console action to mark one done, or a long safety
  cutoff (for example 30 days past ship-by).
- **Code References**: `frontend/admin-web/src/lib/orders.ts` (`progress`),
  `frontend/client-android/.../ops/OrderLogic.kt` (`progress`),
  `backend/src/services/task_service.py` (`order_tasks`),
  `backend/src/services/queries/orders.py` (`active_orders_query`, `local_active_order_sns`)

### 13. An Order Shipped on Shopee Locks Its Picks Without an Admin
- **Issue**: A Shopee sync closes an open outbound scan whose order is SHIPPED,
  TO_CONFIRM_RECEIVE or COMPLETED, and marks the order done (V2_ORDERS_DELTA C1). Operators can
  then no longer create or assign picks for it (409), even when it was packed but not fully picked.
- **Impact**: None where packed means done and ready to ship (the maintainer's operation, F11).
  In a strict operation, where every pick must be recorded before dispatch, the missing picks
  (and their stock deduction) can no longer be entered on the order.
- **Countermeasure (not applied)**: only auto-complete fully picked orders and leave the others
  for an admin to close, or allow picks on done orders.
- **Code References**: `backend/src/services/queries/outbound.py` (`close_shipped_outbound`),
  `backend/src/services/queries/pick_items.py` (`OrderClosedError`)

### 14. Picks Can Exceed Recorded Stock (Shortfall)
- **Issue**: By default a pick never fails for lack of stock. What is available is deducted; the rest is
  logged as `pick_shortfall` and has no allocation, so it is never restored. An order can
  therefore show more picked than was deducted, and a mistyped quantity can empty every bin of a SKU.
- **Impact**: By design: recorded counts can be behind the shelf, and picking should not stop.
  There is no shortfall report (#5); use the `stocks_log` rows with `reason = pick_shortfall`.
- **Countermeasure**: `STOCK_STRICT=1` rejects such picks (off by default, OPERATIONS "Strict
  stock"). v2 unassign removes the shortfall first, so undoing a mistyped quantity is exact.
- **Code References**: `backend/src/services/queries/stocks.py` (`deduct_for_pick`,
  `move_pick_quantity`, `restore_for_pick`)

### 15. Picks of a Cancelled Order Keep Their Stock Deducted
- **Issue**: An order cancelled on Shopee leaves the operator's list with its picks still on it.
  The stock stays deducted, and neither client shows those picks, so nobody can return them there.
- **Impact**: Recorded stock is too low once the goods are back on the shelf. An operator can
  correct the count in Stockkeeping. Deleting the pick afterwards would count it twice.
- **Countermeasure (not applied)**: a list of cancelled orders with picks, where the operator
  unassigns them (`docs/archive/V2_PICKING_DELTA.md` Q65). Not automatic: only a person knows whether the
  goods are back.
- **Code References**: `backend/src/services/queries/orders.py` (`active_orders_query`),
  `backend/src/services/queries/pick_items.py` (`_active_order`)

### 16. The Bin of a Pick Is Assumed, Not Recorded (`multi` Mode)
- **Issue**: The operator never says which bin an item came from. The server deducts by location
  name, unlocated stock last, and stores that as the pick's allocation. Deleting a pick, and v2
  unassign, return stock to that **assumed** bin.
- **Impact**: If the item came from, or goes back to, another bin, the per-bin counts drift from
  the shelf. The SKU's total stays right. `single` mode is not affected.
- **Countermeasure**: transfer the stock in Stockkeeping. For future reference, not planned:
  (a) determine the bin when picking (scan or choose it), or (b) have the operator choose the bin
  when unassigning (`docs/archive/V2_PICKING_DELTA.md` Round 2, Q68).
- **Code References**: `backend/src/services/queries/stocks.py` (`deduction_order`,
  `deduct_for_pick`, `restore_target`)

### 17. A Network Error During a Shopee Token Refresh Stops Sync Until an Admin Acts
- **Issue**: `refresh_shopee_token` returns no tokens for every failure: Shopee rejecting the
  refresh token, but also a network error, a 5xx or a reply that is not JSON. Each one trips the
  token circuit, so every Shopee call fails fast with 503 `shopee_reauth_required` and the
  auto-sync skips its runs.
- **Impact**: One transient failure while the access token expires (every few hours) stops
  syncing until an admin saves new tokens or uses *Reset sync state*. New orders, shipments and
  cancellations stop arriving meanwhile.
- **Countermeasure (not applied)**: trip the circuit only when Shopee rejects the refresh token,
  and retry other failures later. Care needed: Shopee issues a new refresh token on every
  refresh, so if the refresh succeeded but its reply was lost, the stored refresh token is
  already dead and only re-authorization helps.
- **Code References**: `backend/src/services/shopee_service.py` (`refresh_shopee_token`,
  `shopee_request`), `backend/src/services/managers/shopee_cache_manager.py`

### 18. The Order List Step Can Miss Some Orders
- **Issue**: A sync lists orders with `create_time` in the last `SHOPEE_SYNC_WINDOW_DAYS` (2)
  days in `READY_TO_SHIP`, `PROCESSED`, `SHIPPED`, `COMPLETED` and `CANCELLED`, plus every order
  still open locally. That misses:
  (a) an order that goes to `RETRY_SHIP` after the database stopped treating it as open (for
  example closed as shipped): `RETRY_SHIP` counts as active but is never listed;
  (b) an order whose cancellation request is rejected (`READY_TO_SHIP` → `IN_CANCEL` →
  `READY_TO_SHIP`) when it was created more than 2 days ago: at `IN_CANCEL` it left the active
  list, and `IN_CANCEL` is not listed;
  (c) orders that became ready to ship while no sync ran for more than 2 days.
  Late payment is not a cause: Shopee cancels an order unpaid after 1 day.
- **Impact**: Such an order is not on the operators' lists, and its later statuses never reach
  the database. Rare in practice. **Scanning it still works** since T12.1: a claim the
  database misses asks Shopee for that order alone (if the code has Shopee's 14-character
  shape) and stores it (SYSTEM_REFERENCE §7.2), so
  case (c) and new orders past the window no longer give "Order not found". Once claimed it is
  open locally, so later syncs refresh it.
- **Countermeasure (not applied)**: also list `RETRY_SHIP` and `IN_CANCEL`, keep `IN_CANCEL`
  orders in the local refresh set, or widen the window after a long outage (Shopee allows up
  to 15 days per list call).
- **Code References**: `backend/src/services/shopee_service.py` (`sync_shopee_orders`,
  `fetch_sns_for_status`), `backend/src/services/queries/orders.py` (`local_active_order_sns`)

### 19. Orders Stop Refreshing Once They Are SHIPPED
- **Issue**: A sync refreshes the orders listed by `create_time` in the last
  `SHOPEE_SYNC_WINDOW_DAYS` (2) days, plus every order the database still treats as open
  (`done = false` and `READY_TO_SHIP`, `PROCESSED` or `RETRY_SHIP`). Once an order is stored as
  `SHIPPED` and is older than the window, nothing fetches it again.
- **Impact**: Its later statuses never arrive: it stays `SHIPPED` instead of `COMPLETED`, and its
  packages stay at `LOGISTICS_PICKUP_DONE` instead of `DELIVERY_DONE`. A package change after
  that (a re-arranged shipment) is not reconciled either, so a stale package row can survive on
  such an order. Nothing in the app depends on `COMPLETED`; packing and the outbound close use
  the shipped state. Found 2026-12-06 on two live orders (IMPLEMENTATION_PLAN step 16).
- **Countermeasure (not applied)**: the incremental sync by `update_time` (SHOPEE_SYNC_REVIEW
  Step C), or keep `SHIPPED` / `TO_CONFIRM_RECEIVE` orders in the refresh set for a few days.
  `scripts.reconcile_packages` repairs the multi-package orders once (OPERATIONS.md).
- **Code References**: `backend/src/services/shopee_service.py` (`sync_shopee_orders`),
  `backend/src/services/queries/orders.py` (`local_active_order_sns`, `ACTIVE_ORDER_STATUSES`)

### 20. Tokopedia and TikTok Shop Orders: What the Sync Leaves Out (v3, step 18)
- **Issue**: (a) With `TIKTOK_SYNC=off` after orders were stored, those orders no longer change
  by themselves: a cancelled or shipped one stays open in the lists. (b) When the sync is
  switched on, it reads the orders changed in the last 2 days; an open order unchanged for longer
  is fetched only when its 18-digit id is scanned (SYSTEM_REFERENCE §7.2). (c) One order is one
  parcel: a split or combined parcel is only logged (P-280), and a line cancelled inside an
  order is simply left out of the quantity (MQ13). (d) Whether a Tokopedia label claims its
  order by scan is not known yet (MQ8, device day): operators type the order id meanwhile.
  (e) The authorization ends after about 90 days on a fixed date; only the seller approving
  again extends it. (f) `GET /admin/bom/tree?shopee_id=` resolves Shopee listing BOMs only.
- **Impact**: (a) is the way back after switch-on (DEPLOY_RUNBOOK "v3", stage 5), so the open
  orders are checked against Seller Center by hand. (b) is rare: orders normally ship within 2
  days. (c) has not happened in the real-shop runs except combined parcels (findings F34).
  (e) is warned to devs from 14 days before. (f) nothing in the console uses it.
- **Countermeasure (not applied)**: (b) a one-off wider first read; (c) with the Shopee sync
  refactor (TODO.md); (d) claim by a stored tracking number (T18.11); (e) none possible, it is
  TikTok's rule; (f) a `source` + `listing_id` selector, added to the route when something needs it.
- **Code References**: `backend/src/services/tiktok/sync.py`, `tiktok/mapping.py`,
  `tiktok/tokens.py`, `backend/src/routers/bom.py` (`get_bom_tree`)
