# System reference

Header checked **2026-12-13** at `dev` `c746bc2` (release v2.0.0): backend `2.0.0`
(`backend/pyproject.toml`), console `0.4.0` (at `/`), operator client contract **v2** only
(`/v2`, §10A; v1 removed, §10), Alembic head `c4a7e2f9d1b6` (the picks table's v2 shape,
T21.3), Android app 3.1.0 (versionCode 12; 3.0.0 in the field until it is published). Sections carry their own dates where they
were last brought up to date.

This file describes what the code does now, precisely enough to reason about behaviour
without reading the source. It complements the other guides and does not repeat them:

| Topic | Authoritative place |
|---|---|
| HTTP endpoint list, error codes, size limits, datetime format | [API.md](API.md) and `/openapi.json` |
| Configuration keys, deployment, secrets, logging, backups | [OPERATIONS.md](OPERATIONS.md), `backend/.env.example` |
| Layering rules, high-level flows | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Test layers and commands | [TESTING.md](TESTING.md) |
| Release checklist / deploy window and rollback | [RELEASE.md](RELEASE.md) / [DEPLOY_RUNBOOK.md](DEPLOY_RUNBOOK.md) |
| Policies, known limitations | [../KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md) |
| Task plan and tracker | [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) |
| Everything not fully done (since v2 closed) | [../TODO.md](../TODO.md) |
| Reviews and decision logs (history, not maintained) | [archive/](archive/README.md) |

When this file and the code disagree, the code wins; fix this file in the same change.
IDs such as `F-M8`, `A-10b`, `D4.3`, `T4.5` in code comments refer to the archived reviews
and the implementation plan.

---

## 1. Glossary

| Term | Meaning in this codebase |
|---|---|
| **Operator / client** | A user with `scope = "client"`, using the operator app on Android (`frontend/client-android`; the v1 Flutter client left in 2.0.0). |
| **Admin** | A user with `scope = "admin"`, using the console (`frontend/admin-web`; the Flutter admin left in 2.0.0). The startup seed creates `ADMIN_USERNAME`; a dev creates others (T11.3). |
| **Dev** | A user with `scope = "dev"` (T11.3): everything an admin does plus managing admin accounts and the dev tools; never works orders. Created only by `scripts.create_account`. |
| **Order** | A Shopee order, key `order_sn` (string, starts with `YYMMDD`). Table `marketplace.orders`. |
| **Package / info** | One Shopee package of an order (`marketplace.packages`). A real split has several *live* packages; a re-arranged shipment leaves a dead or superseded one beside the live one (T16.3). Carries tracking number, pickup code, logistics status and buyer note. |
| **Active order** | `done = false` AND `status IN (READY_TO_SHIP, PROCESSED, RETRY_SHIP)` (`queries/orders.py: active_orders_query`). Only active orders appear in order lists. There is no ship-by cutoff (V2_ORDERS_DELTA F4): a late order stays active until the sync sees it leave those statuses. |
| **Claim / acquire** | Setting `marketplace.orders.owner_user` to an operator. Atomic; see §7.2. |
| **Pick entry (PIE)** | Row in `orders.pick_item_entries`: "user U picked `qty` of resolved SKU S" for an order O (one row per order and SKU, unique index since T21.3) or for a task line (`task_line_id`: a **task pick**, §7.10, which no order path ever sees); exactly one of the two (CHECK). v1's general (unassigned) picks without either are gone (2.0.0). |
| **Allocation** | Row in `orders.pick_stock_allocations`: which bin a pick's deducted stock came from. Sum of allocations ≤ entry qty; the difference is a *shortfall*. |
| **Bin / location** | `warehouse.stocks.location` (free text, may be `NULL` = "unlocated"). At most one row per `(sku, coalesce(location, ''))`. |
| **Outbound scan** | Row in `orders.outbound_items`: a scanned shipping label (`content`), with tags. *Open* until closed by period closure. |
| **Period closure** | Admin action `POST /outbound/close` with the list of label values physically handed over; closes matching scans and completes matching orders. |
| **Standard BOM** | `warehouse.bom_headers` (+ `bom_details`): an internal SKU made of component SKUs. Recursive. |
| **Marketplace BOM** | `warehouse.listing_boms` (+ `listing_bom_parts`): a listing (`listing_id` = the marketplace's `model_id` or `item_id`, as text) made of internal SKUs. Rendered with the pseudo-SKU `MP:<listing_id>`. |
| **Location mode** | `STOCK_LOCATION_MODE` = `multi` (default) or `single`; selects a `LocationPolicy` (§7.6). |
| **Contract v1** | The frozen API surface the shipped operator client depends on (§10, KNOWN_LIMITATIONS #8). |

---

## 2. Repository map

```text
backend/
  src/main.py                 app factory, lifespan, request-ID/log middleware, CORS, router wiring
  src/config.py               config lookup (secret files → env → default), APP_ENV, versions, JWT iss/aud,
                              stock_location_mode()
  src/settings_guard.py       startup rules per APP_ENV (refuses unsafe production settings)
  src/logging_config.py       JSON/text logging, request_id context, rotating file handler
  src/exceptions.py           DomainException(status, detail, code) → {"detail", "code"?, "params"?};
                              with_code() tags a lower-layer error; code only on /v2, /admin (T10.3)
  src/dependencies.py         re-exports get_current_user / require_admin
  src/models/                 one package, re-exported as `src.models` (CODE_RULES R3):
    common.py                 enums, value sets, request size limits, UTCDateTime type
    orm.py                    SQLAlchemy tables (a change comes with a migration)
    api.py                    Pydantic request/response models (openapi/*.json)
    shopee_wire.py            Shopee Open Platform response shapes
  src/domain/                 pure rules, no I/O (CODE_RULES §1.1): order_times.py,
                              tiktok_mapping.py, layout_data.py
  src/routers/                HTTP/WS transport only (no sessions, no Shopee calls)
    auth.py                   /auth/* (console); v2_source: the operator login, served under /v2
    admin.py                  /admin/users*, /admin/history/*, /admin/export/*, /admin/clear/*;
                              mounts bom.py (/admin/bom/*) and admin_shopee.py (/admin/shopee-config*)
    outbound.py  items.py  stocks.py  orders.py  shopee.py  meta.py  websocket.py
                              (stocks/orders: v2_source only; P-299)
  src/services/               workflows: error translation + WS notifications after commit
    auth_service.py           tokens, login (+throttle), refresh rotation, user admin
    shopee_service.py         Shopee signing/transport/retry/circuit, sync orchestration, acquire
    order_payload.py          order and pick payloads (orders resolve through queries/catalog.py)
    outbound_service.py  pick_item_service.py  stock_service.py  bom_service.py
    retention_service.py      daily recipient-data purge
    redis_service.py          async Redis wrapper (lazy connect from REDIS_URL)
    queries/                  one short transaction per public function, returns detached rows
      engine.py               engine + get_db() (SQLite fallback only when DATABASE_URL is missing)
      catalog.py              batched BOM/item loader and order-line resolution (orders, tasks)
      users.py orders.py outbound.py pick_items.py stocks.py warehouse.py bom.py csv_export.py
    managers/                 process-level singletons (see §3)
      key_manager.py ticket_manager.py connection_manager.py shopee_token_manager.py
      shopee_cache_manager.py login_throttle.py
  alembic/versions/           8 migrations (§4.3)
  scripts/                    maintenance CLIs (§11)
  tests/                      unit/contract tests; tests/integration/ = PostgreSQL layer
  compose.yaml / compose.prod.yaml / compose.test.yaml, Dockerfile(.test), init-scripts/init.sql
frontend/client-android/      operator app (Kotlin, contract v2)
frontend/admin/               admin web image: Dockerfile + nginx.conf.template (serves the console)
frontend/admin-web/           the console (Vue): src/{api,components,lib,stores,views,i18n}, nav.ts
.github/workflows/ci.yml      path-filtered jobs, security scans, ci-ok (TESTING.md "Continuous integration")
```

---

## 3. Runtime model

**One process owns everything.** Uvicorn runs one worker. The following state is per process
and is lost on restart; running several workers would split it (see §14):

| Singleton (`services/managers/__init__.py`) | State |
|---|---|
| `conn_mgr: ConnectionManager` | open WebSockets per username, scope per socket |
| `cache_mgr: ShopeeOrderCacheManager` | last successful sync time (TTL `SHOPEE_CACHE_TTL_SECONDS`, 120), sync `asyncio.Lock`, Shopee token circuit flag |
| `key_mgr: KeyManager` | JWKS cache (refresh from disk every `KEY_CACHE_TTL_SECONDS`, 300), active signer, rotation context |
| `ticket_mgr`, `token_mgr`, `login_throttle` | stateless wrappers over Redis |
| `shopee_service.TOKEN_REFRESH_LOCK`, `SHOPEE_SEMAPHORE` (`SHOPEE_MAX_CONCURRENCY`, 5) | Shopee call coordination |

**The internal app** (step 24, T24.3, P-335) is a second process with a different entry point,
`uvicorn src.internal_app:app --port 8001`, in its own container `oc-internal`
(`compose.sister.yaml`). It serves only `/internal/auth/handoff/redeem`,
`/internal/auth/introspect` and `/healthz` (`src/routers/internal/`), with docs and OpenAPI off.
Its lifespan runs `enforce_startup_rules()` and nothing else: no background task, and it never
imports `services.managers`, so it builds no singleton and never touches `data/keys` (a test
pins both). It agrees with the main app through the database (sessions, users, service keys)
and Redis (handoff codes, rate counters) only. The main app has no `/internal/*` route.

**Startup (`main.lifespan`), in order:**

1. `enforce_startup_rules()`: under production rules, refuses to start on any violation
   (list in OPERATIONS "Environment Profiles").
2. Background tasks: key rotation (`key_mgr.rotate_keys_task`), refresh-token cleanup
   (every `REFRESH_CLEANUP_INTERVAL_SECONDS`, 3600; deletes expired rows), recipient retention
   (at startup, then every `RECIPIENT_RETENTION_INTERVAL_SECONDS`, 86400).
3. One shared `aiohttp.ClientSession` for Shopee.
4. Admin seed: creates `ADMIN_USERNAME` (default `admin`) with `ADMIN_PASSWORD` **only if
   missing**. Changing the secret later needs `python -m scripts.set_admin_password`.

Migrations are not run by the app; the container command runs `alembic upgrade head` first.

**Per HTTP request (`main.log_requests`):** `X-Request-ID` is taken from the request (first
128 chars) or generated, bound to a context var used by every log line, and echoed on the
response. Logs `request_started` / `request_completed` (status, duration) or
`request_failed`.

**Threading rule.** SQLAlchemy and Argon2 are synchronous. Sync routes/dependencies are plain
`def` (threadpool); async services call queries via `asyncio.to_thread`; WS payloads are built
in a thread. Guarded by `tests/test_event_loop.py`.

**Unit of work.** Each public `queries.*` function opens its own session (`get_db()`,
`expire_on_commit=False`) and commits once. Services publish WebSocket events only after it
returns. Functions in `queries/stocks.py` that take `db` never commit.

---

## 4. Data model

PostgreSQL, five schemas (`alembic`, `auth`, `marketplace`, `orders`, `warehouse`), all created
by Alembic: `env.py` makes `alembic`, the migrations the rest. `init-scripts/init.sql` only
creates the `bh_backend` role with `CONNECT` and `CREATE` on the database. Timestamps are `timestamptz` and every connection runs in
UTC (`queries/engine.py`); the API serializes them as `...Z` (`models.UTCDateTime`). Exception:
the imported dates on `warehouse.items`, the listing BOM tables are naive,
zone unknown, and unused. `src/timezone.py` holds the business clock: one fixed
`BUSINESS_UTC_OFFSET` (default +07:00) for History days, the auto-sync pause and exports. Column types: `str` = `VARCHAR`, `float` = double precision.

### 4.1 Tables

**`auth.users`**: `username` PK; `password_hash` (Argon2 via passlib); `scope` (`"admin"` |
`"client"` | `"dev"`, the role: see "Roles and permissions" in §5; CHECK `ck_users_scope`,
T11.3); `language` (T10.7: `'id'` | `'en'` | NULL,
CHECK `ck_users_language`; NULL = Indonesian).

**`auth.audit_log`** (T11.3, P-51): `id` bigint PK; `at` (indexed); `actor` (username, or `cli`
for a server script); `action` (`account.create.admin`, `account.create.dev`,
`account.reset.admin`, `account.reset.dev`, `account.remove.admin`, …; `order.take_over`,
`order.release`, `order.reassign` with `inputs` `{order_sn, from, to}`, T12.4; device actions
since T8.4b (`services/device_audit.py`, DC11), target = device id: `device.approve`,
`device.revoke`, `device.rename`, `device.config`, `device.assign`, `device.assign_cancel`,
`device.logout`, `device.command`, `device.command_cancel`, and `device.command_ack` with actor
`device:<id>`, `ok` false for a failed command, `result` its detail; login requests stay
log-only; `service_key.create` and `service_key.revoke` with actor `cli`, target = key id,
T24.1); `target`; `inputs`
JSONB (never a password, token or code); `ok`; `result`. Written by the service functions
(`services/account_service.py`), so the console and the scripts leave the same rows. Kept
indefinitely.

**`auth.service_keys`** (T24.1, P-332, UNIFIED_LOGIN_SPEC F3): the keys sister services
(routers) present to the internal app as `Authorization: Bearer ocs_<id>.<secret>`. `id` PK (12
lower-case base32 characters, public); `name` (indexed, not unique: two live keys may overlap
during a rotation); `secret_hash` (SHA-256 hex of the 32-byte secret; the secret itself is
printed once by `scripts.create_service_key` and never stored); `audience` (default
`ROUTERS_AUDIENCE` = `routers.bakingholic:<APP_ENV>`); `scopes` text[] (`auth.handoff.redeem`,
`auth.introspect`, `routes.read` reserved); `created_at`; `last_used_at` (written at most once
per 60 s); `revoked_at`. Not users: no password, no role, in no account list.
`services/service_key_service.py` checks a key: every refusal is the same 401
`invalid_service_key`; failures count per source address (`SERVICE_AUTH_FAIL_LIMIT`, 10 a minute,
then 429 for `SERVICE_AUTH_LOCK_SECONDS`, 300); Redis down → 503 `service_auth_unavailable`
(fails closed, unlike the login throttle).

**`auth.sessions`** (T6.2): one row per login. `id` PK (= the `sid` token claim);
`username` FK → users (indexed); `created_at`; `expires_at` (indexed; extended to the newest
refresh token's expiry on every rotation); `last_seen_at` (written at most once per 60 s);
`revoked_at` nullable (set on logout, password reset, "log out everywhere"); `ip_address`,
`agent` (from the login request, agent ≤ 256 chars). Live = `revoked_at IS NULL`. Deleted by
the refresh-cleanup task once `expires_at` passed, and with the user.

**`auth.devices`** (T6.6): `id` PK (uuid hex); `public_key` UNIQUE (base64 DER SPKI, P-256);
`status` `pending`|`active`|`revoked` (CHECK); `label`, `model`, `android_version`,
`app_version_code`; `token_hash` (SHA-256 hex of the device's update token, T8.2: written when
an `active` device asks with `needs_token`, replaced on each new issue, cleared on revoke);
`config` JSONB nullable (T8.5: the settings pushed to the app, only the keys set:
`server_profile` `{primary, fallback}`, `scan_input` (`wedge` or `camera`, step 23), `scan_suffix`, `warehouse_map` (T13.8)); `current_username` FK → users
`ON DELETE SET NULL` (the SQL word `current_user` is reserved); `enrolled_at`, `last_seen_at`.
`auth.sessions.device_id` FK → devices `ON DELETE SET NULL` (indexed, NULL for v1 and admin).

**`auth.refresh_tokens`**: `jti` PK; `username` FK → users; `session_id` FK → sessions
`ON DELETE CASCADE` (indexed); `created_at`; `expires_at` (indexed); `revoked_at` nullable
(never set: revocation deletes rows); `ip_address`, `agent` nullable (never written; the
session holds them).

**`marketplace.orders`** (schema `shopee` before `8c1f5d3e7a92`): `order_sn` PK, one number across
all marketplaces; `source` (the connection: `shopee`; a sync touches only its own source's
orders); `platform` (where the buyer ordered, for people: `shopee`, `tokopedia`, `tiktok_shop`);
`marketplace_status` nullable (the marketplace's own status where `status` holds its Shopee
equivalent); `delivery_option` nullable; `split_up` bool; `ship_by` (from Shopee `ship_by_date`;
column was `created_at` before migration `bcc1283662c5`); `owner_user` FK → users, nullable
(claim); `status` (Shopee order status string); `shipping_carrier` nullable (carrier of the
first package); `done` bool default false; `done_at` nullable; order times (T19.3, P-290,
`domain/order_times.py`, all nullable): `marketplace_created_at` and `paid_at` (the
marketplace's; COD has no payment), `first_seen_at` (our clock when a sync first stored the
order; empty for orders from before `bf4a8c6d0e35`), `ready_at` (when it became processable,
set once and never moved: Shopee `pay_time`, else `create_time`, once past `UNPAID`; TikTok the
`update_time` of the first sync that sees it `AWAITING_SHIPMENT` (TikTok's hold of about 8½
minutes ends with that update), the payment (`paid_time`, else `create_time`) when that update is
before it or more than an hour after it, or when the order is first seen past awaiting
shipment; CONSOLE_COMPACT_DELTA round 5). The payload adds the four and `after_cutoff`:
`ready_at`, else `first_seen_at`, is at or after `ORDER_DAY_CUTOFF` (business time, default
17:00) on its day; the console shows its chip only while that day is today (`lib/orders.ts`
`showsAfterCutoff`). `/meta` gives the cut-off as `order_day_cutoff`.

**`marketplace.packages`** (one row per package, unique `(order_sn, package_number)`): `id` PK; `order_sn` FK; `package_number`;
`logistics_status`; `superseded_at` (nullable: Shopee stopped returning the package, T16.2);
`tracking_number` (indexed); `pickup_code`; `note` (buyer note, copied to
every package row; cleared by retention).
`logistics_status` is stored as Shopee sent it (a plain string, never validated).
`ShopeeLogisticsStatus` in `models/common.py` lists Shopee's 13 values (one-L `REQUEST_CANCELED`);
`DEAD_LOGISTICS_STATUSES` (`INVALID`, `REQUEST_CANCELED`) marks a replaced or cancelled
package, which is not a parcel to pack (step 16, P-259). `split_up` is not a split signal:
Shopee also sets it on a re-arranged shipment.

**`marketplace.recipients`**: `id` PK; `order_sn` FK; `name`; `city`. One row per
order at most (relationship is scalar). Deleted by retention.

**`marketplace.order_lines`**: `id` PK; `order_sn` FK; `item_id`, `model_id` (**text**, as every
id a marketplace issues, P-285; `model_id`
is stored `NULL` when Shopee sends `0`); `item_name`, `item_sku`, `model_name`, `model_sku`;
`model_quantity_purchased`; `image_url`. Replaced wholesale on every sync of the order.
`MarketplaceOrder.item_list` loads in `id` order (Shopee's line order).

**`orders.outbound_items`**: `id` PK; `content` (indexed, stripped scan text); `created_at`;
`owner_user` FK; `closed` default false; `closed_at`.

**`orders.tags`**: `id` PK; `outbound_id` FK → outbound_items `ON DELETE CASCADE`; `content`.
Exposed as `OutboundItem.tags: list[str]` (association proxy, eager-joined).

**`orders.pick_item_entries`**: `id` PK; `sku` (indexed; always a resolved warehouse SKU);
`qty`; `order_sn` FK → marketplace.orders, nullable; `timestamp` (bumped on every change);
`owner_user` FK, nullable since T9.1 for task picks only (CHECK `ck_pick_item_entries_owner`:
`owner_user IS NOT NULL OR task_line_id IS NOT NULL`); `task_line_id` FK → task_lines, nullable
(indexed): set on a task pick. Since T21.3: exactly one of `order_sn` and `task_line_id` (CHECK
`ck_pick_item_entries_target`) and one row per `(order_sn, sku)` (partial unique index
`uq_pick_item_entries_order_sku`, `WHERE order_sn IS NOT NULL`).

**`orders.tasks`** (T9.1): `id` PK; `type` `count` | `pick`; `status` `open` | `blocked` |
`done` | `cancelled` (CHECKs; indexed); `assigned_to` FK → auth.users `ON DELETE SET NULL`
(indexed); `assigned_name` (the worker's name as text, kept after deletion); `created_by`,
`created_at`; `note`; `reference` (pick tasks); `blocked_reason`; `closed_at`, `closed_by`.

**`orders.task_lines`**: `id` PK; `task_id` FK → tasks `ON DELETE CASCADE` (indexed); `kind`
`count` | `entered` | `leaf`; `sku`; `qty` (NULL on a count); `location` (a count's bin, `multi`
mode only); `counted_qty` (a done count). A pick task has its lines as entered plus one `leaf`
per SKU after BOM expansion, stored at creation.

**`orders.pick_stock_allocations`**: `id` PK; `pick_entry_id` FK → pick_item_entries
`ON DELETE CASCADE` (indexed); `sku`; `location` nullable; `qty`; `created_at`.

**`warehouse.items`**: `sku` PK plus ~60 descriptive columns imported from the ERP (names,
prices, dimensions, packing, flags). Columns the code reads: `sku`, `item_name`,
`supplier_barcode` (barcode pipeline), `note` (the items sheet's `Note`, a general ERP field; read by the
BOM headers endpoint, `get_bom_headers()`), `label_note` (the label's default note, console only,
D41), the label fields (§7.12:
`desc_label`, `uom`, `category`, `qty_per_pack`, `qty_per_box`, `whole_uom`, `whole_deno`) and
`console_fields` (T22.4: which of those eight, with `item_name`, the console owns; the import's
upsert keeps an owned column, `CASE WHEN '<col>' = ANY(console_fields)`, and reports
`console_owned_kept`; `services/item_edit_service.py`, `PATCH /admin/items/{sku}`, audited
`item.edit` and `item.console_field.release`). `location` is **not** a column:
it is a Python property joining the item's distinct non-null bin names with `", "`.

**`warehouse.stocks`**: `id` PK; `sku` FK → items; `stock` int; `location` nullable. Unique
index `uq_stocks_sku_location` on `(sku, coalesce(location, ''))`. Rows never hold 0: a row
reaching 0 is deleted.

**`warehouse.stocks_log`**: `id`; `message` (legacy free text, still written); `timestamp`;
structured since T4.3: `sku` (indexed), `location`, `delta`, `before`, `after`, `reason`,
`actor`, `ref_type`, `ref_id`. Reasons: `adjust_set`, `adjust_add`, `transfer_out`,
`transfer_in`, `pick`, `pick_shortfall`, `pick_restore`, `mode_merge`, `cutover_clear`,
`migration_merge`, `task_cancel_keep`, `drop_empty` (meanings: OPERATIONS "Stock audit log"). `ref_type`:
`pick_entry` (order and v1 picks), `task` (every stock change a task causes), `transfer`,
`pick_entries` (cutover).

**`warehouse.bom_headers`**: `id` PK; `sku` FK → items, unique; `quantity_standard`,
`factor_f5` (not used by expansion).
**`warehouse.bom_details`**: `id`; `bom_header_id` FK; `component_sku` FK → items;
`quantity_standard` NOT NULL (multiplier per parent unit); `is_not_primary_child`.
**`warehouse.listing_boms`**: PK `(source, listing_id)`, both text (`source`: `shopee`);
`item_name`, `model_name`; `quantity_standard` (listing multiplier, `NULL` → 1); `created_date`.
**`warehouse.listing_bom_parts`**: `id`; `(source, listing_id)` FK; `component_sku` FK → items;
`quantity_standard` (`NULL` → 1); `is_not_primary_child`; `created_date`.

BOM, item and ERP tables are populated outside this application (no API writes them).

### 4.2 Relationships that matter

- Deleting an order is never done by the app. Deleting a user (§7.8) unassigns its orders.
- `MarketplaceOrder.info` is a list ordered by `order_info.id` (creation order).
- Sync and packages (T16.3): `sync_shopee_orders_to_db` matches packages on
  `(order_sn, package_number)`. For an order whose `get_order_detail` answer has a non-empty
  `package_list`, stored packages missing from it get `superseded_at = now` (kept as history,
  never deleted); a package that is returned again loses the mark. A failed chunk, an empty
  list or a package whose tracking lookup failed supersedes nothing. The upsert's transaction
  first takes the PostgreSQL advisory lock `SYNC_UPSERT_LOCK_KEY` (`pg_advisory_xact_lock`), so
  writers in other processes (`scripts.reconcile_packages`, a second worker) take turns; the
  in-process `cache_mgr.lock` does not reach them.
- `WarehouseItem.stocks` loads with `selectin`, so `item.location` is available on detached
  rows.

### 4.3 Migration chain

| Revision | Change |
|---|---|
| `e09271f5005e` | initial schema (auth, orders, shopee, warehouse) |
| `bcc1283662c5` | `shopee.orders.created_at` → `ship_by` |
| `e2d7906a02ff` | indexes on `outbound_items.content`, `order_info.tracking_number` |
| `aa5a426a95ff` | `shopee.orders.shipping_carrier` |
| `9383471fa90d` | `outbound_items.tag` column → `orders.tags` table |
| `4e6ef916e20d` | BOM tables, `shopee_items`, ERP columns on `warehouse.items` |
| `d862d86e8707` | `bom_details.quantity_standard` NOT NULL; `items.barcode_supplier` → `supplier_barcode` |
| `b7c4e1a9d2f3` | `pick_stock_allocations`, structured `stocks_log` columns, duplicate-bin merge (`migration_merge`), unique `uq_stocks_sku_location` |
| `c3f8a2d5e6b1` | drops the never-used `orders.pick_item_entries_log` (downgrade recreates it empty) |
| `d4a7e2c9b1f0` | `auth.sessions`, `refresh_tokens.session_id`; deletes pre-session refresh tokens (one relogin) |
| `e5b8f3a1c2d4` | `auth.devices`, `sessions.device_id` (additive) |
| `f6c9a4b2d3e5` | app-written timestamps become `timestamptz` (values kept as UTC) |
| `a7d1c3e5f2b4` | `orders.tasks`, `orders.task_lines`, `pick_item_entries.task_line_id`; `owner_user` nullable for task picks only (CHECK). Downgrade deletes task picks without returning stock |
| `d7e9a1c3b5f2` | `auth.devices.config` JSONB nullable (T8.5, additive; downgrade drops the pushed settings, the apps keep what they applied) |
| `a8c2e4f6b1d3` | `shopee.order_info.superseded_at` (nullable) and unique `(order_sn, package_number)` (T16.2); the upgrade stops with a message if duplicates exist; downgrade drops both |
| `8c1f5d3e7a92` | Order tables move from schema `shopee` to `marketplace` (`orders`, `packages`, `order_lines`, `recipients`); `warehouse.listing_boms`, `listing_bom_parts` (were `bom_*_marketplace`); marketplace ids as text; drops `warehouse.shopee_items` (T18.1). Code before it can't run on the result; downgrade first (recreates `shopee_items` empty) |
| `9d2e6f4a8b13` | `marketplace.orders`: `source`, `platform` (existing orders: `shopee`), `marketplace_status`, `delivery_option` (T18.2); the downgrade stops while another marketplace's order is stored |
| `ae3f7b5c9d24` | `marketplace.order_issues` (T18.5) |
| `bf4a8c6d0e35` | `marketplace.orders`: `marketplace_created_at`, `paid_at`, `first_seen_at`, `ready_at`, all nullable (T19.3); existing rows stay empty until the next sync fills what it can; downgrade drops them |
| `c4a7e2f9d1b6` | `orders.pick_item_entries`: CHECK `ck_pick_item_entries_target` (an order or a task line, not both) and unique `(order_sn, sku)` where `order_sn` is set (T21.3). The upgrade stops, changing nothing, on a v1 pool pick, a pick with both, or an order line picked twice by different owners; same-owner duplicates merge into the oldest (quantities added, allocations moved). Downgrade drops both; merged rows stay merged |
| `f1c6d8b2a4e7` | `warehouse.items.label_note` nullable text: the default note on an item's labels (LABEL_PRINTING_DELTA D41). Downgrade drops it with the saved notes |
| `d5e8a1c3f7b2` | `warehouse.items.console_fields` `text[] NOT NULL DEFAULT '{}'`: the label fields edited in the console, kept by the import (T22.4, P-312). Downgrade drops it; the edited values stay |

Integration tests build the schema from empty with `alembic upgrade head`, check the full
down/up round trip and assert no autogenerate drift. CI's migration gate upgrades from the
previous release tag.

### 4.4 Redis keys (complete)

| Key | Value | TTL | Written by |
|---|---|---|---|
| `shopee:access_token`, `shopee:refresh_token` | Shopee tokens | none | admin config save, token refresh; seeded on first read from `SHOPEE_ACCESS_TOKEN` / `ACCESS_TOKEN` (and `..._REFRESH_TOKEN`) config |
| `shopee:current_ip` | egress IP Shopee reported as undeclared (read by the unlocked token view) | none | `shopee_ip.note_response` on `source_ip_undeclared` |
| `shopee:ip_status` | JSON `{ip, undeclared_since, last_seen_at}` (ISO UTC) | none | `shopee_ip.note_response` on every parsed Shopee answer (T11.1) |
| `ws_token:<urlsafe32>` | JSON `{username, sid}` | `WS_TICKET_TTL_SECONDS` (30) | `POST /auth/ws-token`; consumed with `GETDEL` |
| `cfg_token:<hex64>` | admin username | `SHOPEE_CONFIG_UNLOCK_TTL_SECONDS` (120) | `POST /admin/shopee-config/unlock` |
| `login_fail:<lowercased username>` | failure count | `LOGIN_LOCKOUT_SECONDS` (900), reset to a full window at the locking failure | failed logins |
| `login_req:<id>` | login request (JSON, no tokens) | `LOGIN_REQUEST_TTL_SECONDS` (120); on a decision `LOGIN_REQUEST_COLLECT_SECONDS` (30) | asking device |
| `login_req_decision:<id>` | `approved:<admin>` / `denied:<admin>`, set once (NX) | both of the above | admins |
| `login_req_device:<device>`, `login_req_rate:<device>`, `login_req_nonce:<scope>:<nonce>`, `login_req_index` | current request, rate counter, seen nonces, open requests by expiry | request TTL; 600 s; 600 s (create: 30 days); none (pruned) | asking device |
| `device_assign:<device>` | worker switch (JSON: id, username, mode, admin, credential fingerprint, times; no tokens) | `DEVICE_ASSIGNMENT_TTL_SECONDS` (600) | admins (assign); taken with `GETDEL` by the device's poll or a cancel |
| `device_assign_index` | sorted set of the assignments' JSON by expiry | none (members removed on collect, cancel, replace, expiry) | admins; the expiry sweeper |
| `device_assign_last:<device>` | last assignment's outcome (JSON) | 3600 s | admin actions, polls, sweeper |
| `device_logout_reason:<device>` | `{kind: logout\|switch, admin, username}` | 24 h; read once (`GETDEL`) | admin logout or switch that ended a session |
| `device_state_rate:<device>`, `device_state_nonce:<device>:<nonce>`, `device_seen:<device>` | poll limit, seen nonces (polls and acks), "reachable" | 2 s; 600 s; 30 s | device state polls |
| `device_cmd:<device>:<kind>` | a waiting command (JSON), one per kind, until acked | `DEVICE_COMMAND_TTL_SECONDS` (86400) | admin commands (T8.4b), acks |
| `device_cmd_last:<device>` | how the last command ended (JSON) | 3600 s | acks, cancels |
| `device_enroll:<code>`, `device_enroll_admin:<admin>`, `device_enroll_rate:<ip>` | an enrollment code (admin, time), the admin's live code, attempts | 600 s; 600 s; 60 s | `POST /admin/devices/enrollment-code`, `/v2/device/enroll` (T8.3) |
| `svc_auth_fail:<address>`, `svc_auth_lock:<address>` | failed service-key attempts from one source address; the lock | 60 s; `SERVICE_AUTH_LOCK_SECONDS` (300) | the internal app's service-key check (T24.1) |
| `sso_code:<sha256 of the code>` | JSON `{username, sid, aud, issued_at}` (the code itself is never stored) | `HANDOFF_CODE_TTL_SECONDS` (60) | `POST /auth/handoff` (T24.2); taken with `GETDEL` by the internal redeem |
| `handoff_rate:<username>` | codes asked this minute (more than 5 → 429) | 60 s | `POST /auth/handoff` |
| `svc_redeem_fail:<key id>` | failed redeems of one service key (30 → 429) | 60 s | the internal redeem (T24.3) |

Redis needs ≥ 6.2 (`GETDEL`). Compose ships `redis:8.8-alpine`.

---

## 5. Authentication and sessions

**Tokens.** RS256 JWTs signed by `key_mgr` with header `kid`. Claims: `sub` (username),
`sid` (session id), `type` (`access` | `refresh`), `jti` (random hex), `iat`, `nbf`, `exp`,
`aud`, `iss`; access tokens also `lang` (T10.7, P-40: the account's resolved language, `id`
when unset). Every pair is minted by `auth_service.get_tokens` from the user row (login, admin
login, refresh, an approved login request, a direct switch), so `lang` follows a change from
the next pair on. The server never reads `lang`; the apps apply it at session start
(V2_LOCALIZATION_DELTA LQ15, LQ19). The console (`frontend/admin-web`, T10.9) applies it on
login and on a reload's session restore, keeps the language on screen across refreshes, returns
to Indonesian on logout, and keeps nothing per browser (LQ16, LQ20). The Android app
(`frontend/client-android`, T10.8) applies it when a session starts (password login, an
approved login request, the admin's direct switch, and a restart with stored tokens, from the
stored token's claim), before Home shows; a refresh keeps the language on screen, and a save
from Device info is followed by one refresh so the stored claim is current; logout, a revoked
device, a session the server ended and no session at start return to Indonesian (P-41). The worker changes it on Device
info (`PUT /v2/me/language`, applied only once saved, P-42), shown only when `/v2/meta` has
`features.worker_language` (P-43). The hidden settings have no language choice any more.
`aud`/`iss` default to `api.bakingholic:<APP_ENV>` / `auth.bakingholic:<APP_ENV>`
(overridable with `JWT_AUDIENCE`/`JWT_ISSUER`); a token from another environment is rejected.
Verification requires all claims, checks `type`, allows `JWT_LEEWAY_SECONDS` (30) of skew.
Access TTL `ACCESS_TTL_SECONDS` (900); refresh TTL `REFRESH_TTL_SECONDS` (86400). Scope is
**not** in the token: every request loads the user row **joined with its live session**
(`queries.get_user_for_session`, one query), so a scope change, a user deletion or a revoked
session applies to the very next HTTP request (401). Endpoints that need the session use the
`get_current_principal` dependency (`Principal(user, sid)`).

**Roles and permissions** (T11.2, DEV_SCOPE_DELTA DQ1, P-47). `auth.users.scope` is the
account's role; `src/permissions.py` maps each role to fixed permissions (`ROLE_PERMISSIONS`,
code, not data): `client` → `orders.work`; `admin` → `console`, `shopee.ip`,
`warehouse.import` (DQ19), `labels.print` (T22.3, LABEL_PRINTING_DELTA D12); `dev` → the admin's plus `shopee.credentials` (T11.4: admins kept only `shopee.ip`),
`admins.manage`, `audit.read` (T11.3), `logs.read` (T11.5: `services/log_service.py` reads
`$LOG_DIR/backend.log*` backwards, masked), `marketplace.alerts` (T18.8: the marketplace
connections' technical warnings). `routers.admin` (step 24, UNIFIED_LOGIN_DELTA U1) is in the
admin's set, so admins and devs open routers as its admin; `routers.view` (routers' read-only
`viewer`) is defined but given to no role (Q-R1). `permissions.routers_role(who)` answers
`admin`, `view` or `None`. Imports (T11.6, `warehouse.import`, admins and devs):
`services/import_service.py`, Excel → warehouse tables, dry run = the apply rolled back;
OPERATIONS "Importing warehouse data". Listing BOMs take their marketplace from the workbook's
`MarketPlace` column (`to_source`, blank = Shopee) and are keyed `(source, listing_id)`; the
checks of T18.7 (ids Excel stored as numbers, SKUs with spaces or differing only in case, items
without a name, bad quantities, an item twice) are errors with their row numbers. An unknown
role has none (fail closed). A dev is never the target of an admin's worker actions (list,
reset, delete, log out everywhere, language, switch, login requests: they all need
`orders.work`), and the console's Dev → Accounts acts on `admin` rows only (create, reset,
remove; the seeded `ADMIN_USERNAME` can't be removed, nor your own account). Every guard asks for a
permission: `auth_service.require(perm)` (403 `account_not_allowed`, or
`admin_cannot_work_orders` for `orders.work`); `require_admin` = `require(console)` and
`require_operator` = `require(orders.work)` keep their names. Inline checks use
`permissions.has(user_or_role, perm)`; the worker-only queries (`get_all_user_data`, delete,
reset, log out everywhere, language by an admin, task assignees, login requests, device
switches) mean "has `orders.work`". `/auth/admin` logs in only accounts with `console`.
`broadcast(scope="admin")` reaches every socket whose role has `console`; the admin payload
(`is_admin`) likewise. `GET /admin/me` returns the account with its `permissions`, which the
console uses to show pages (`nav.ts` `perm`) and actions instead of role names.
`tests/test_route_roles.py` keeps a snapshot (`tests/contracts/route_roles.json`) of every
route's login requirement and which roles its guards let through; a new route without an entry
fails.

**Sessions** (`auth.sessions`, T6.2). Login and registration start one; refresh rotation stays
in it (a refresh token whose session is gone, revoked or different fails with 401). Ending a
session revokes it and deletes its refresh tokens in one transaction, then closes its sockets
(1008): logout ends that session only (`ConnectionManager.disconnect_session`); password reset,
`POST /admin/users/{username}/logout` and user deletion end all of the user's sessions;
revoking a device (T8.1) ends every session bound to it, and only those.
`scripts.set_admin_password` revokes the admin's sessions. v1 clients see a 401, fail their one
refresh and return to the login screen.

**Login** (`/auth/login` any scope, `/auth/admin` only roles with `console`). Username `^[a-zA-Z0-9_]+$`,
1–64 chars; password 1–256. Unknown users still pay one Argon2 verify (timing). Wrong scope,
unknown user and wrong password all return 401 "Incorrect username or password". Throttle:
`LOGIN_MAX_FAILURES` (10) failed attempts per lowercased username within the window → 429
with `Retry-After`; success resets; Redis down → throttle fails open.

**Login requests** (T6.21, `login_request_service`): a registered, not revoked device asks for a
worker; an admin approves in the console; the device collects one session. Every device call is
signed with the device key over `oc-login-request:<create|poll|cancel>:<username or id>:<nonce>`
and each nonce works once. One request per device (a new one replaces it), 5 per device in 10
minutes, 20 pending. Unknown usernames and admin accounts get a request no admin sees. At
collection the account must still exist with the same password, and the device must not be
revoked. Deciding is one NX, collecting one GETDEL, so at most one session results. A password
lockout does not block requests. Redis down → 503 (password login still works).

**Device approval and revocation** (T8.1, `device_service.set_status`,
`queries.set_device_status`). `POST /admin/devices/{id}/approve`: `pending` → `active`.
`/revoke`: `pending` or `active` → `revoked`, final (V2_WORKER_SWITCH_DELTA W7). Both are
idempotent (200 with the device); approving a revoked device is 409 "Device is revoked"; 404
for an unknown id. Revoking marks the device and revokes its live sessions and their refresh
tokens in one transaction (row lock), then closes their sockets (1008); the same workers stay
logged in on other devices, and v1 sessions (no `device_id`) are untouched. A revoked device
can't register (`/v2/device/register` answers 403 **and revokes the calling session**, W9, so a
password login on it ends within one request), ask for a login, or collect one. `pending`
devices work as before (password login, login requests). Each action is logged
(`device.approved` / `device.revoked` with `admin`, `device_id`, `username`, `changed`,
`sessions_revoked`); no audit table. The Android app logs out locally on that 403 and shows
"This device was revoked by the admin."

**Per-device logout and worker switch** (T8.4a, `device_assignment_service`,
`managers/device_assignment_manager.py`; V2_WORKER_SWITCH_DELTA). Admin side:
- `POST /admin/devices/{id}/logout` ends every session on the device (sockets closed), drops a
  waiting assignment (`cancelled`) and leaves the reason `logout` for the device. Works without
  Redis (then without the reason). 409 on a revoked device.
- `POST /admin/devices/{id}/assign` `{username, mode}`: `direct` (default) needs an `active`
  device (409 "Device is not approved", W2); `preselect` also works on `pending`. Client accounts
  only (404 for unknown and admin accounts); 409 on a revoked device. The assignment is stored
  **first** (Redis down → 503 and nothing changes), then the device's sessions end and the reason
  `switch` (with the new worker) is left. One per device: a new one replaces the old (`replaced`,
  last admin wins). The new worker's sessions on other devices are untouched.
- `DELETE /admin/devices/{id}/assign` cancels; idempotent.
- Revoking a device (T8.1) drops its assignment (`invalid`).
- `PATCH /admin/devices/{id}` `{label}` names the device for the console (T8.6; at most 40,
  trimmed, empty clears it; log event `device.renamed`).

Device side: `POST /v2/device/state` `{device_id, nonce, signature}`, ECDSA over
`oc-device:state:<device_id>:<nonce>` with the registered key (P-25). The nonce is
`<unix seconds>-<random>`: more than 300 s off the server's clock → 400 "Nonce out of time";
each nonce works once (kept 600 s), so a captured poll can't be replayed. Unknown device → 403
"Device not registered"; after the signature, revoked → 403 "Device revoked"; more than one poll
per 2 s → 429. A poll marks the device reachable for 30 s and writes `last_seen_at` at most once
per 60 s (P-27). It returns the logout reason once and the assignment once (`GETDEL`, so racing
polls yield at most one session). At hand-over the worker must still exist as a client account
with the same password fingerprint (as login requests), and a `direct` assignment needs the
device still `active`; otherwise the outcome is `invalid` and nothing is handed over. `direct`
issues a session (agent `device-assignment`) bound to the device, like an approved login request
(`device_service.start_bound_session`); `preselect` hands over only the name.

Outcomes (`last_assignment.outcome`): `collected`, `expired` (the background sweeper,
every 5 s, from `device_assign_index`), `replaced`, `cancelled`, `invalid`. Each change sends
admins `devices_update`. Log events `device.logout`, `device.assignment.{created, replaced,
cancelled, collected, expired, invalid}` with `admin`, `device_id`, `old_worker`, `new_worker`,
`mode`; tokens are never logged or stored.

**Refresh.** `consume_refresh_token` deletes the row by `jti` with `RETURNING` (single use even
under races), then checks expiry, the session (same `sid`, still live) and user existence, and
issues a new pair in that session. Logout ends the whole session (400 if the token does not
verify; see **Sessions**).

**Key rotation** (`key_manager.py`, files `<KEYS_DIR>/key_YYYYmmdd_HHMMSS.{pub,key}`,
default `data/keys`):

1. Hourly check; when the active key is older than 24 h, write the new `.pub` only and
   reload, so JWKS publishes it.
2. Wait `KEY_CACHE_TTL_SECONDS + 30` s, write the `.key`; the newest complete pair now signs.
3. A key is deleted once its successor is older than
   `KEY_RETENTION_SECONDS` (default refresh TTL + access TTL + leeway) + cache TTL + 30 s.
   The newest complete pair is never pruned. Cancellation mid-rotation completes the pair.

Verification looks the `kid` up in the cached JWKS, then forces a disk reload once before
failing. Both apps cache JWKS client-side for 15 min and force-refresh after a failed
verification. Replacing `data/keys` invalidates every token (forced relogin).

**WebSocket ticket.** `POST /auth/ws-token` (bearer) stores a one-use ticket in Redis with the
caller's username and `sid` (503 if Redis fails). `WS /ws?token=<ticket>` consumes it with
`GETDEL`, loads the user for that live session, and accepts; a missing/used/expired ticket, a
pre-session ticket or a revoked session is rejected **before accept** with HTTP 403 (contract
v1 relies on this). The socket remembers its `sid` so it can be closed with its session.

**Shopee config session.** `POST /admin/shopee-config/unlock {password}` re-verifies the
admin's password (401 otherwise) and returns `{token, expires_in: 120}`. `GET`/`POST
/admin/shopee-config` and `POST .../lock` require header `X-Config-Token` whose Redis value
equals the calling admin's username (401 otherwise). `GET` returns both Shopee tokens and
`current_ip`. `POST` stores both tokens, clears the circuit flag and invalidates the sync
cache. Since T11.4 these routes need `shopee.credentials`, which only the `dev` role has.
`POST /admin/shopee-config/exchange {code, shop_id?}` (same header) exchanges the one-time code
from Shopee's authorization redirect at `/api/v2/auth/token/get` (`services/shopee_auth.py`,
signed `partner_id + path + timestamp` like the legacy `shopee_get_token.py`) and stores the
pair exactly like a save; the tokens are never returned or logged. `GET
/admin/dev/shopee/auth-link?redirect=` signs the `/api/v2/shop/auth_partner` link. The script
`python -m scripts.shopee_get_token <code> [--shop-id N]` does the same exchange from the
server shell; it can't clear a stopped sync in the running server's memory (save from the
console, or restart, for that). Saves and exchanges are audited (`shopee.tokens.save`,
`shopee.code_exchange`; never the code or the tokens).

**Shopee connection status** (Dev → Marketplaces, `GET /admin/shopee-connection`, dev only, no
unlock, never a token): the shop name, region and authorization end come from GetShopInfo
(`/api/v2/shop/get_shop_info`, `services/shopee_shop.py`; its fields are top-level, so
`shopee_request(model=ShopeeShopInfo)`). The read is read-only (`retry_on_expiry=False`, no 429
retries, nothing while the sync's circuit is open) and cached in Redis `shopee:shop_info` for
6 hours; a code exchange or a save drops it. The tokens' time left: a code exchange and every
refresh note `shopee:access_expires_at` (now + `expire_in`, 4 hours) and
`shopee:refresh_issued_at` (the refresh token lasts 30 days from it; every refresh issues a new
one, so it stays near 30 while the sync runs); a save by hand forgets both (unknown).

**TikTok Shop connection from the console** (`routers/admin_tiktok.py`, dev only like the
Shopee tokens): `GET /admin/tiktok-connection` answers the stored shop and the days left (no
unlock, no token). Under the same `X-Config-Token` unlock, `POST …/auth-link` makes our link
with a one-time `state` kept in Redis 30 minutes for the requesting account
(`tiktok_auth_state:<state>`), and `POST …/connect {address | code+state, shop_id?, dev_shop?}`
takes that state once (this account's, unless `dev_shop`), exchanges the code with the
server's own token store (`tiktok.sync.app_tokens()`, shared with the sync, so the refresh
back-off resets) and audits `tiktok.connect` like `scripts.tiktok_connect`. Console: Dev →
Marketplaces (`DevMarketplacesView`; one card per marketplace, `ShopeeConnectionCard` and
`TikTokConnectionCard`, both on the shared `MarketplaceConnectionCard` layout;
`lib/redirectAddress.ts`).

**Shopee IP status (T11.1, DEV_SCOPE_DELTA R1–R2).** Shopee Open API only accepts declared
IPs and the server's IP isn't fixed. `services/shopee_ip.note_response(error, message)` runs on
every parsed Shopee answer, in `shopee_request` and in `refresh_shopee_token` (the gateway 429
path returns before parsing and says nothing). `source_ip_undeclared` stores the IP named in
the message (IPv4 or IPv6, else `unknown`), keeps `undeclared_since` from the first refusal of
a run and updates `last_seen_at`; any other answer (a success, a token or rate-limit error)
clears `undeclared_since` and keeps the IP as last seen. Admins get `shopee_ip_update` only
when the run starts, the IP changes or the run ends. Redis or socket failures are logged and
never break the Shopee call. `GET /admin/shopee-config/ip` reads it without the unlock. The
console shows a warning banner in the shell while `undeclared_since` is set (dismissable per
tab and per run) and the IP line on Settings → Shopee.

---

## 6. Authorization matrix

"Operator" is a role with `orders.work`, "Admin" a role with `console` (§5, "Roles and
permissions"). The per-route guard table is `backend/tests/contracts/route_roles.json`.

| Capability | Operator | Admin |
|---|---|---|
| List active orders (HTTP and WS) | **only orders it claimed** | all active orders |
| Claim an order | yes | v1 routes: yes (same rules); `/v2`: no (403) |
| Pick entries: list | own | all |
| Pick entries: create/assign/unassign | own, only for orders it claimed | same rule (admin must own the order too) |
| Pick entries: delete | own | any |
| `/v2` order picks and unassign | own orders | no (403) |
| `/v2/tasks`: list, count, pick, unassign, can't finish | own (assigned) tasks; others' are 404 | no (403) |
| `/admin/tasks`, `/admin/order-tasks`: create, list, detail, cancel, reassign, close | – | yes |
| `/v2/items/{sku}/parts` (T13.3), `GET /v2/layout` (T13.6) | yes | yes |
| `POST /v2/events` (T13.6) | yes | yes |
| `/admin/stock/unrecorded` (T13.2) | – | yes |
| Outbound scans: list (open) | own | all open |
| Outbound: create scan | yes | v1 route: yes; `/v2`: no (403) |
| Outbound: close period, clear all, history, exports | – | yes |
| Stocks: read, adjust, transfer | yes | yes |
| Item search | yes | yes |
| Users, devices (approve, revoke), BOM, Shopee config, sync reset | – | yes |
| WS `get_users` | error frame "Forbidden" | yes |

`require_admin` returns 403 "Not authorized" for operators.

---

## 7. Domain behaviour

### 7.1 Shopee synchronization (`shopee_service.sync_shopee_orders`)

Triggered by `GET /orders[?refresh=true]` (operator and admin), by the console's *Sync orders*
(`POST /admin/orders/sync`, T19.1, P-288: `tiktok.sync.sync_for_console()` under the button's 30 s
guard, then this sync with `refresh`; it answers `{shopee: ok|failed, shopee_error, tiktok:
ok|shadow|recent|running|off|failed, orders}`, a Shopee 502/503 reported as `failed` with its code
instead of an error status), and by the background
`auto_sync_task` every `SHOPEE_AUTO_SYNC_SECONDS` (default 300, 0 = off; V2_ORDERS_DELTA Q48),
which runs as admin with no requesting user, skips while the token circuit is open and in the nightly
`SHOPEE_AUTO_SYNC_PAUSE` (default 21:00-06:00 business time, start included, end excluded; other
syncs still run then), and logs a failed run without stopping. Not triggered by the WebSocket `get_orders` command, which
only reads the database.

1. Without `refresh`: if the cache is still valid (last full sync < 120 s ago) the database is
   read and returned; no WS broadcast. `refresh=true` invalidates the cache and goes on.
2. Take `cache_mgr.lock`. Inside it, a plain call re-checks validity; a `refresh=true` call
   returns early only if the last **successful** sync **started** after the refresh was asked
   (`cache_mgr.synced_since`, monotonic clock; T12.1, P-56). A sync that was already running
   when the refresh arrived doesn't count: it may have read the order list before the
   worker's order appeared.
3. For each status in `READY_TO_SHIP, PROCESSED, SHIPPED, COMPLETED, CANCELLED`, page through
   `/api/v2/order/get_order_list` (`time_range_field=create_time`, window
   `SHOPEE_SYNC_WINDOW_DAYS` (2) days, `SHOPEE_PAGE_SIZE` 100). Any failed page → 502 `shopee_fetch_failed`.
4. Add every locally open order (`done = false`, status active) not in that list, whatever its
   age, so cancellations/shipments of old orders reach the database.
   Only `source = shopee` orders are ever asked for. A number of 15 or more digits (another
   marketplace's) is dropped from the request and logged as `shopee.foreign_order_sn`; a Shopee
   answer for a number another source holds is skipped and logged as `marketplace.order_conflict`
   (T18.2).
5. Fetch details in chunks of `SHOPEE_ORDER_CHUNK_SIZE` (50) via `get_order_detail`
   (recipient, note, items, split_up, carrier, packages, `pay_time`; T19.3). For orders **not** in
   `READY_TO_SHIP`, fetch tracking numbers via `logistics/get_mass_tracking_number` in chunks
   of `SHOPEE_PACKAGE_CHUNK_SIZE` (50). A failed tracking chunk marks its packages as failed.
6. Store all successful chunks in one transaction (`sync_shopee_orders_to_db`):
   - new order: insert order (unowned), recipient, items, packages;
   - existing order: refresh `status`, `ship_by`, `split_up`, `shipping_carrier`, replace items;
     recipient and note are updated only while the order is inside retention, and a purged
     recipient row is never recreated;
   - package rows keyed by `package_number`: failed-tracking packages are skipped (keep old
     values); for non-`READY_TO_SHIP` orders tracking/pickup code are overwritten.
   - Orders are never deleted.
   Then, also after a partial sync, `close_shipped_outbound` (V2_ORDERS_DELTA C1): every open
   scan whose label is exactly the SN or a tracking number of an order in `SHIPPED`,
   `TO_CONFIRM_RECEIVE` or `COMPLETED` is closed and the order marked done. It matches the
   database, not this sync's batch; cancelled and returned orders and unscanned ones are left
   alone. If it closed any, admins get `outbound_update`, and the
   claimers of the orders it completed get `orders_update` (Q81), as do
   the claimers of orders this sync took off the active list (cancelled, shipped; Q83). Logged as `outbound.auto_closed`.
7. If any detail chunk failed: the rest is stored, the cache is **not** marked synced, 502 `shopee_fetch_failed`. Invalid Shopee tokens (refresh failed, circuit open) are 503 `shopee_reauth_required`.
   Otherwise `mark_synced(started)` (also clears the circuit flag). A failed detail request
   logs `shopee.order_chunk.failed` with Shopee's `shopee_error` and `shopee_message`.
8. Broadcast `orders_update` to admins and to the caller, then return the caller's view.

**Transport rules (`shopee_request`).** HMAC-SHA256 signing with `PARTNER_KEY`; params
`partner_id, timestamp, access_token, shop_id, sign`. HTTP 429 and payload errors
`request_limit_exceeded`/`frequency_limited` retry `SHOPEE_MAX_RETRIES` (3) times with
exponential backoff from `SHOPEE_BACKOFF_DELAY` (1.5 s). Token errors
(`invalid_access_token`, `invalid_acceess_token`, `error_access_token`) trigger one refresh
under `TOKEN_REFRESH_LOCK` (skipped if another caller already rotated the token) and one
retry. A failed refresh trips the **circuit** (`cache_mgr.set_token_fatal`): every Shopee call
then fails fast with **503** until an admin saves new tokens or `POST
/shopee/reset-cache-state`. Logged URLs and exceptions are redacted (`redact()`). Missing
configuration (host, partner, shop, token) makes the call return `None`, which surfaces as 502.

**Mock bypass.** With `MOCK_ORDER_BYPASS` on (refused under production rules), any failure in
steps 3–7 is swallowed: database orders are served (e.g. from `scripts.seed_dev`) and the
sync is not marked complete.

### 7.2 Order visibility and claiming

- Lists use `active_orders_query()` ordered by `ship_by DESC`. A **late** order (ship-by passed)
  stays listed until Shopee reports it shipped or cancelled, or a close completes it: the sync
  re-fetches every locally open order whatever its age (`local_active_order_sns`, §7.1), so
  statuses stay current without a ship-by cutoff (removed in V2_ORDERS_DELTA F4).
- `POST /orders/acquire?order_sn=` (query parameter) runs one conditional `UPDATE ...
  WHERE owner_user IS NULL OR owner_user = caller AND done = false RETURNING`. Results: 200
  (claimed, or already the caller's); 404 order unknown; 409 "Order already completed" or
  "Order is already assigned to another operator" (on v2 and `/admin` with `params.owner`, the
  holder's username, T12.3; v1's body is unchanged). Claiming ignores `status` and `ship_by`.
  On success the sync cache is invalidated and the caller plus admins get
  `orders_update`.
- **Claim by tracking number** (T18.11, 2026-12-19; backend 2.1.0): when the scan is not an
  order number on record, `queries.order_for_tracking` looks for a stored package whose
  `tracking_number` is exactly the scan; an open order wins over a done one, the same number on
  two open orders names none. That order is claimed by the same `UPDATE` (logged
  `order.claimed_by_tracking`), before any marketplace lookup. TikTok Shop and Tokopedia regular
  labels carry only the courier's tracking number (QR and Code 128, no order id), and a Shopee
  regular label's second Code 128 is the courier's too. The answer's `order_sn` is the order
  claimed, and a 409 `order_claimed_by_other` names it in `params.order_sn`; the app (3.1.1)
  selects that order and takes it over by its number. A label scanned before the sync stored its
  tracking number answers 404, and the app's sync-and-retry finds it.
- **One-order lookup** (T12.1, P-57; T18.6, P-281): when the claim finds no row, the code's
  shape picks the marketplace to ask, and nobody else is asked: 14 characters starting with six
  digits (`\d{6}[0-9A-Z]{8}`) → Shopee; 18 digits → TikTok Shop; anything else (a 12-digit
  J&T Cargo number, a 19-digit package id, a SKU) → nobody, 404. **TikTok:** only while
  `TIKTOK_SYNC` is `on`, under the TikTok sync's lock: claim again, `tiktok.sync.lookup_order`
  reads that order by id, stores it with `store_tiktok_orders` (same rules and frames as a
  run), and the claim succeeds only if the order is now stored and active; a stub, a
  cancelled or shipped order, `NEEDS_ATTENTION` or any failure answers 404 (logs
  `tiktok.claim_lookup` with `found`, or `tiktok.claim_lookup.failed`). **Shopee:** if the
  token circuit is closed, the server takes
  `cache_mgr.lock`, claims again (a sync may have stored it meanwhile), then asks Shopee for
  that order alone (`fetch_chunk_details([sn])`, tracking numbers included) and stores it with
  `sync_shopee_orders_to_db` (claimers of orders it took off the active list get
  `orders_update`, as after a sync). It claims the order only if its status is active;
  one already shipped or cancelled is stored but answers 404. Shopee's `error_not_found`
  (CLAIM DELTA CQ8) or an empty answer → 404 and `shopee.claim_lookup` `found: false`; any
  other failure (Shopee error, network, a token refresh that trips the circuit) → 404 and
  `shopee.claim_lookup.failed` with the error, never a 502/503 on `acquire`. A stored order
  logs `shopee.claim_lookup` `found: true` with its `order_status`. Orders outside the sync's
  2-day window (KNOWN_LIMITATIONS #18) are therefore found on the first scan.
- **Takeover, release, reassign** (T12.4, P-64–P-68): `queries.transfer_order` locks the order
  row (as picks do), refuses a completed order (409 `order_completed`), and moves the order's
  `owner_user` **and every order pick entry of the order** (task picks never) to the new holder
  in one transaction; stock and allocations don't change, and duplicate entries by SKU are
  merged on the next pick or unassign. A worker takes an order with
  `POST /v2/orders/{sn}/takeover` (any worker, after the app's confirm naming the holder;
  an unclaimed order is claimed, one already theirs changes nothing). Admins
  `POST /admin/orders/{sn}/release` (owner NULL; 409 `order_has_picks` while it has
  picks, since a pick must have an owner) or `/reassign {username}` (worker accounts only, 404
  `worker_not_found`). Each change is audited (`order.take_over` / `order.release` /
  `order.reassign`) and sends `orders_update` and `pick_item_entries_update` to the old
  and new holder and admins. Otherwise orders lose their owner only when the user is deleted.
- Operators therefore find orders by **scanning the order number**: the client calls acquire;
  on 404 it calls `GET /v2/orders?refresh=true` and retries once. Since the lookup, that 404
  means Shopee doesn't have the order (or couldn't be asked), so the retry rarely changes the
  answer (P-58: clients unchanged). The v2 app queues order scans and sends
  them one at a time (`ops/ScanQueue`, T12.2); a failed claim is a red line under the scan
  field, not an alert. Outbound labels are queued the same way, and its `duplicate_scan` 409 is
  shown as neutral (the label is recorded).

### 7.3 Order payload (`order_payload.build_order_responses`)

`ShopeeOrderResponse` = order fields + `info` (all packages, by id, each with `live`: not
superseded and not `INVALID`/`REQUEST_CANCELED`; additive, never filtered, T16.4) + `recipient_address` +
`item_list`, where `item_list` is **expanded to warehouse components**:

1. For each sold item: `sku = model_sku or item_sku`, `listing_id = model_id or item_id`,
   `qty = model_quantity_purchased or 1`. BOMs are looked up by the order's `source` too.
2. If a marketplace BOM exists for `listing_id`: total = `qty × header.quantity_standard`;
   each detail contributes `standard_leaves(component, detail.quantity_standard × total)`.
   A marketplace BOM with no details yields one leaf `MP:<listing_id>`.
3. Else if a standard BOM exists for `sku`: `standard_leaves(sku, qty)`.
4. Else the item itself is the leaf (name from warehouse item, else the Shopee listing name
   plus its variant, `item_name · model_name`, so two variants stay two lines).
5. `standard_leaves` recurses through `bom_details` multiplying quantities; a cycle or empty
   BOM makes the node a leaf. Each leaf carries the warehouse item's name (else the SKU) and
   `location` (the derived bin list).
6. Leaves are summed per `(sku, name, location)` in first-seen order.

The builder uses a bounded number of queries regardless of how many orders are built. The
admin BOM endpoints (`/admin/bom/tree`) build the **unflattened** tree with the same
multipliers (`queries/bom.py`).

### 7.4 Barcode / SKU resolution (`queries/warehouse.resolve_barcode_to_item`)

Used by item search, pick creation and stock updates. Input is a raw scan.

1. Take the first non-empty line, then its first whitespace-separated token.
2. **SKU candidate**: the part before the first `*`; if it fully matches `[a-zA-Z]\d{2}_\d{3}`
   (e.g. `A01_001`), look up `items.sku` case-insensitively (exact, not `LIKE`). Hit → done.
3. **Supplier barcode**: if the token matches `<alnum>:<middle>:<alnum>`, use `<middle>`.
   Then: four dash-separated alphanumeric groups → keep as is; three parts → last two joined
   with `-`; two parts → the second; otherwise unchanged. Look up `items.supplier_barcode`
   case-insensitively. Hit → done.
4. Exact case-insensitive match of the token on `items.sku`.

`GET /items/find?query=` returns `[resolved item]` on a hit, else up to 50 items whose SKU or
name contains the query (`ILIKE`, with `\ % _` escaped).

### 7.5 Pick lifecycle (`queries/pick_items.py`, one transaction each)

Lock order everywhere: order (v2 picks and worker deletion) → pick entry → allocations → stock
rows. Every query in this module filters out task picks (`task_line_id IS NULL`, `NOT_TASK`):
they are never listed or cleared here (§7.10). The v1 operations (`/pick-items`: the pool,
assign, unassign to the pool, delete) left in 2.0.0 (T21.1); since T21.3 the table can't hold a
pick without an order or task, nor two lines of one order and SKU, so a pick adds to the one line
(none was left in the pool, V1_CLEANUP_DELTA Q7).

**Contract v2** (`pick_for_order`, `unassign_from_order`; V2_PICKING_DELTA): the order is locked
`FOR NO KEY UPDATE`, so picks, unassigns and closes of one order run one at a time. Entries never
have `order_sn = NULL`; a duplicate row left by v1 is merged.

| Operation | Rules | Stock effect | Errors |
|---|---|---|---|
| `POST /v2/orders/{order_sn}/picks {sku, qty>0}` | order claimed by the caller, not done, and active on Shopee; `sku` resolved via §7.4 | deduct (§7.6) | 404; 409 done, not active, or strict stock |
| `POST /v2/orders/{order_sn}/picks/unassign {sku, qty>0}` | order claimed by the caller and not done (a cancelled one is allowed); `sku` is the stored SKU | `restore_pick_quantity` (§7.6) | 404; 409 done, or more than is picked |

### 7.6 Inventory engine

`queries/stocks.py`. All rows of a SKU are locked (`ORDER BY sku, location FOR UPDATE`);
pre-migration duplicate rows are folded on load.

| Decision | `multi` (default) | `single` |
|---|---|---|
| target of set/add | requested `location`; else the SKU's only bin; else the unlocated bin | requested `location`; else the SKU's first bin |
| before set/add | – | merge every other bin into the target (`mode_merge`) |
| transfer source | requested bin (same rule as target), requested quantity | all bins, everything |
| pick deduction order | `location` ascending, unlocated last | same (normally one row) |
| restore target | the allocation's original bin (recreated if deleted) | the SKU's current first bin, else the original |

`POST /stocks/update {sku, stock≥0, mode: set|add, location?, move_to?}`:

- `location`/`move_to` are trimmed; empty → `NULL`.
- Without `move_to`: `set` writes `stock` (delta = stock − current), `add` adds it. An
  adjustment that changes nothing is still logged (`adjust_set` / `adjust_add`, delta 0).
- With `move_to` (transfer): `stock` must be > 0 and `location != move_to` (422). Source ==
  destination after resolution → no-op. Source has nothing → 400 "Source location has no
  stock"; not enough → 400 "Insufficient stock at source location". In `single` mode the
  whole stock moves regardless of `stock`.
- Unknown item → 404. Response: `{success, sku, stock, item_name, location}`; a deleted (0)
  row is returned as `stock: 0`.
- Broadcasts `stocks_update` to everyone.

**Picks:** deduction takes bin by bin in deduction order, writing one allocation and one
`pick` log row per bin. Unmet quantity is logged `pick_shortfall` (log row with `delta = 0`
and a warning) and is never restored. A pick never fails for lack of stock unless
`STOCK_STRICT=1` (then 409 and nothing changes: `InsufficientStockError`, checked on the locked
rows). Stock never goes negative. `restore_pick_quantity` is the exact reverse of a pick: the
shortfall first, then the newest allocations. Stock is *deducted* at pick time; there is no reservation (KNOWN_LIMITATIONS
#5).

### 7.7 Outbound scans and period closure

`POST /outbound {content, tags?}`: `content` is trimmed. 409 "Duplicate scan detected" if the
caller already has an **open** scan with the same content (other users may scan the same
label). If `content` equals an order's `order_sn` or any package `tracking_number`, that
order's `shipping_carrier` is appended to the tags. Events: admins + the scanning user get
`outbound_update`.

`POST /outbound/close [values…]` (admin, ≤ 10,000 × 1024 chars):

1. Trim, drop empties, de-duplicate preserving order. Matching is **exact**
   everywhere below (V2_ORDERS_DELTA Q57), like the console's pairing.
2. Close all **open** scans (any user) whose `content` is in the list: `closed = true`,
   `closed_at = now`.
3. `unknown` = submitted values that closed no scan.
4. Orders matched by `order_sn`; values that are not order numbers are matched against
   `tracking_number`. Matched orders with `done = false` get `done = true`, `done_at = now`.
   Orders are completed even when no scan matched.
5. Returns `{outbound, unknown, orders_done}`; invalidates the sync cache; broadcasts
   `outbound_update` and `orders_update` to admins, and `orders_update` to each
   operator who claimed an order it completed (V2_PICKING_DELTA Q81; operators' scan lists
   update on their next request).

`DELETE /admin/clear/outbound-items` deletes every scan (open and closed) and their tags;
admins get `outbound_update`. `/admin/history/outbound` lists closed scans; exports: §9.

### 7.8 User administration

- `POST /admin/users {username, password}` creates a `client` user (409 if taken); the only way
  since registration left with v1 (2.0.0).
- `POST /admin/users/{username}/password` (client accounts only, else 404): new hash, all
  refresh tokens deleted, sockets closed (code 1008).
- `DELETE /admin/users?username=` (client accounts only, else 404), in one transaction:
  delete the user's pick entries (`restore_for_pick`: allocated stock
  restored, `pick_restore` rows with the deleting admin as actor), its outbound scans and
  refresh tokens; unassign its orders; delete the user. Its **tasks stay** (P-32):
  `assigned_to` becomes NULL (`assigned_name` keeps the name), and its task picks stay with
  their task, stock untouched, with `owner_user = NULL`. Then its sockets are closed and
  `pick_item_entries`, `outbound_items` and `shopee_orders` go to admins, `stocks_update`
  to everyone.
- `PUT /admin/users/{username}/language` (client accounts only, else 404 `worker_not_found`),
  `PUT /admin/me/language` and `PUT /v2/me/language` (the caller's own) set `language`
  (T10.7, P-39); they don't touch sessions.
- All of these broadcast `users_update` (`[{username, scope, language}]`) to admins.
- Admin accounts cannot be created, reset or deleted through the API.
- Password minimum length is a dormant switch (KNOWN_LIMITATIONS #9).

### 7.9 Recipient data retention

Cutoff = now − `RECIPIENT_RETENTION_DAYS` (default 30, max 90 under production rules). An
order is past retention when `done_at < cutoff`, or `done = false AND ship_by < cutoff`. The
purge deletes its recipient row and clears `note` on its packages; order numbers, items and
tracking numbers stay. Sync never writes buyer data back for such orders. Only counts are
logged.

### 7.10 Tasks (`queries/tasks.py`, T9.1; V2_TASKS_SPEC, V2_TASKS_DELTA)

An admin assigns a task to a worker (a client account); it completes implicitly. Lock order:
task → its pick entries → allocations → stock rows. Every stock change a task causes is logged
with `ref_type = task`, `ref_id` = its id (`pick_ref` for task picks).

| Operation | Rules | Effect |
|---|---|---|
| create count | the item by exact SKU; `multi`: the bin is required; `single`: no bin taken (P-29) | `open` task, one `count` line |
| create pick | lines of internal SKUs, qty > 0; bundles expand through the standard BOM (`catalog.expand_lines`, the same `Catalog.expand_line` orders use); zero leaves dropped | `open` task; `entered` lines plus one `leaf` per SKU (snapshot, P-28) |
| count (worker) | the assignee's open count; scanned item must be the task's SKU; `multi`: scanned bin must be the task's; `single`: a scanned location must match the item's current one (if any); locations match after trim and upper-case only (no format, `_same_location`); and `set` runs **without** a location, so stock is never merged into a scanned place | `apply_stock_update(set)`; `counted_qty`; `done` |
| pick (worker) | the assignee's open pick task; SKU or barcode resolved (§7.4) and on the task; over-pick allowed | `deduct_for_pick` into the leaf's entry (`order_sn` NULL, `task_line_id` set); `done` when `is_picked` (every leaf exact, nothing else) |
| unassign (worker) | as v2 order unassign (`restore_pick_quantity`); more than picked → nothing changes | stock back; `done` if now exact |
| can't finish (worker) | `open` → `blocked` with a non-empty reason | – |
| cancel (admin) | `open` or `blocked`; return stock (default) or keep it | return: picks restored and deleted; keep: picks stay, one `task_cancel_keep` row per SKU |
| reassign (admin) | `open` or `blocked` → `open` for another worker; `blocked_reason` cleared | the picks' `owner_user` moves too (T12) |
| close as picked (admin) | pick tasks, `blocked` only (T8) | `done`, picks kept |

Another worker's task is "not found" (404); a wrong state is `TaskStateError`, a wrong scan
`TaskScanError` (both 409); other `ValueError`s are 400. "In progress" is derived from the picks, never stored.
Claimed orders show as tasks too, derived, never stored (P-30). Done and cancelled tasks keep
their picks as history; task picks never reach `get_pie_data`, order pick payloads or
`clear_open_pick_entries`.

### 7.11 TikTok Shop connection (`services/tiktok/`, T18.4)

One TikTok Shop Partner API connection serves Tokopedia and TikTok Shop. Only the order sync
(below) calls it, and only when `TIKTOK_SYNC` isn't `off`; with `TIKTOK_APP_KEY`/
`TIKTOK_APP_SECRET` unset the client refuses to start (`TikTokNotConfigured`).

- **Client** (`client.py`). Calls to the API host are signed (202309: sorted query without
  `sign`/`access_token`, path in front, body after, wrapped in the app secret, HMAC-SHA256);
  the access token goes in the `x-tts-access-token` header. Token calls go unsigned to the auth
  host with the app key and secret in the query. **Success is HTTP 200 with `code` 0 only**;
  several errors come with HTTP 200 (`TikTokApiError` carries status, code, request id). HTTP
  429 or code 36009002 is retried after `Retry-After` (at most 30 s, 3 attempts, signed
  afresh). Only five calls are allowed (`ALLOWED_CALLS`: token get, token refresh, shops, order
  search, order detail); anything else raises `TikTokCallRefused` before it is sent, whatever
  the app's permissions allow (P-273). Order detail takes at most 50 digit-only ids and returns
  only orders whose `id` was asked for: TikTok answers unknown ids with id-less stubs and
  `code` 0. URLs, tokens and the secret are never logged; a network error is re-raised without
  its cause, whose text may hold the URL.
- **Tokens** (`tokens.py`). One JSON value in Redis, `tiktok:auth`: both tokens, their expiry
  (Unix timestamps from TikTok), the shop id, cipher, name and region, the granted scopes.
  `TikTokTokens.current()` refreshes the access token (7 days) once less than 2 days are
  left, under a lock and after re-reading Redis. A refresh rotates both tokens but the old ones
  keep working, so a failed refresh keeps the stored pair, logs `tiktok.token.refresh_failed`
  and is tried again after 10 minutes; only an access token that has actually run out raises
  `TikTokNotConnected`. The authorization ends on a fixed date (about 90 days) that refreshing
  doesn't move; from 14 days before, `tiktok.authorization.ending` is logged once a day (T18.8
  shows it to devs).
- **Connecting** (`scripts/tiktok_connect.py`): prints the authorization link with a random
  `state`, reads the redirect address without echo, refuses another `state`, exchanges the
  code, refuses a non-seller authorization, reads the shops (one, or `--shop-id`) and stores
  everything at once. Audited as `tiktok.connect` (the shop id; never the code or a token).
- **Sync** (`sync.py`, T18.5). `TIKTOK_SYNC` = `off` (default: no call), `shadow` (reads and
  maps, logs `tiktok.sync.done` with counts per status, platform and issue; writes nothing to
  the database) or `on`. A run searches the orders whose `update_time` lies between the last
  good run's start minus 10 minutes (the first run of a mode: 2 days back) and now, every page;
  the cursor (`tiktok:sync:cursor:<mode>` in Redis, one per mode so shadow never makes `on`
  skip anything) moves only after every page was read and stored. Once an hour (`on` only) the
  open TikTok orders we have (`open_tiktok_order_ids`: not done, active or `NEEDS_ATTENTION`)
  that the search didn't return are read by id, 50 per call; ones TikTok doesn't return get a
  `not_found` issue. Runs every `TIKTOK_AUTO_SYNC_SECONDS` (300) outside the Shopee sync's
  nightly pause, and from the Sync button (`GET /orders?refresh=true`, before the Shopee sync,
  skipped if a run finished in the last 30 s or one is running). A failed run is logged
  (`tiktok.sync.failed`) and moves nothing; it never fails the request. The first Tokopedia
  order ever is logged at WARNING (`tiktok.tokopedia.first`); `tiktok:sync:last_good` holds the
  last good run for T18.8's alarms.
- **Mapping** (`domain/tiktok_mapping.py`, pure). `status` holds the Shopee twin (P-277:
  `AWAITING_SHIPMENT` → `READY_TO_SHIP`, `AWAITING_COLLECTION` → `PROCESSED`, `IN_TRANSIT` →
  `SHIPPED`, `DELIVERED` → `TO_CONFIRM_RECEIVE`, `COMPLETED`, `CANCELLED`), `marketplace_status`
  TikTok's own; `platform` is `tokopedia` or `tiktok_shop` from `commerce_platform`, anything
  else as it came. `UNPAID` and `ON_HOLD` are skipped quietly. An unfamiliar status, a virtual
  bundle line or an open order without lines becomes `NEEDS_ATTENTION`: stored, not in
  `active_orders_query`, never closed by itself. `ship_by` is `rts_sla_time`, else
  `shipping_due_time`; without either an open order is not stored. `create_time`, `paid_time`
  and `update_time` give the order times (§5 `marketplace.orders`, T19.3). Lines are folded per
  `sku_id` (TikTok sends one line per unit), cancelled lines (`display_status`) left out;
  `product_id`/`sku_id`/`seller_sku` go where Shopee's item id, variant id and SKU go, so a
  listing BOM is keyed `(tiktok, sku_id)` or `(tiktok, product_id)` like Shopee's. One package
  row per `packages[].id`, tracking and status from its lines; `split_up` is always false
  (P-280) and `split_or_combine_tag` is only logged (a split at WARNING).
- **Storing** (`queries/tiktok_orders.store_tiktok_orders`). Shopee's rules: the
  `SYNC_UPSERT_LOCK_KEY` advisory lock, retention for the recipient and note, superseded
  packages (T16.3), owners of an order that left the active list told. Also: an order first
  seen already delivered, completed or cancelled isn't stored; a missing tracking number keeps
  the stored one; a number another source owns is a `number_conflict` issue and is never
  touched (P-286). The run then calls `close_shipped_outbound` and sends the same frames as the
  Shopee sync.
- **Issues** (`marketplace.order_issues`, P-279): one row per source, order and reason
  (`unknown_status`, `missing_deadline`, `missing_field`, `bundle`, `number_conflict`,
  `not_found`, `unknown_platform`), with first and last seen. Opened or reopened issues are
  logged once at ERROR (`marketplace.order_issue`); when the order is read again without that
  reason, the issue is resolved. No buyer data: `detail` is a status, a field name or a source.
- **What needs attention** (T18.8; P-279, LQ1, LQ2, CD3). `GET /admin/order-issues` (console
  accounts) answers `{issues, unmapped, warnings}`. `issues`: the open rows above, newest first,
  with the stored order's platform (`stored` false for an order not stored, such as one without
  a deadline); `unknown_platform` only with `marketplace.alerts`. `unmapped`
  (`catalog.unmapped_lines`): lines of orders not done and active or `NEEDS_ATTENTION`,
  from every marketplace, that resolve to no item: no listing BOM with parts for their
  `(source, model_id or item_id)`, and their SKU is neither an item nor a standard BOM. Ids are
  text. `warnings` (`tiktok/alerts.py`), only with `marketplace.alerts` and never while
  `TIKTOK_SYNC` is off: `tiktok_not_connected`; `tiktok_authorization_ending` (14 days or
  fewer); `tiktok_sync_failing` (no good run for 3 intervals or 30 minutes, whichever is
  longer); `no_tokopedia_orders`, only while the sync is healthy, after 2 whole business-time
  calendar days without one, counted from the newest Tokopedia order's create time
  (`tiktok:sync:last_tokopedia`) or, if none yet, the first good run (`tiktok:sync:since`).
  The console shows them above Orders (`OrderAttention.vue`, reloaded after `orders_update`
  frames at most every 10 s and on reconnect).

### 7.12 Labels (`backend/src/domain/labels/`, step 22)

*Added 2026-12-13 (T22.1).* Item, carton and location labels drawn from one layout in
millimetres (LABEL_PRINTING_DELTA; plan P-305–P-308, P-313).

- **Configuration**, versioned beside the code and read-only on the server: `stocks.json` (per
  roll: label size, labels across, gap, left offset, `thermal_transfer` / `direct_thermal`,
  optional darkness and speed, the CUPS queue; `small` = 50 x 20 mm 2 across with a 3 mm gap
  (measured, delta D26), `big` = 100 x 150 mm) and `templates.json` (per label type the code payload, its
  presets and how a short last row is filled; layouts per type and stock: `text`, `qr`,
  `code128` and `rule` elements). Shipped layouts (delta D24, one stock per type): `item_small`
  and `item_small_sku` (small), `carton_big` (big), `location_small` (small: the code
  on top, 6.5 mm, and the cluster name filling the rest on up to 2 lines (delta D40), or the code
  alone, large, when the map has no name; QR on the right). The item name leads, bold; the SKU is smaller; the note is
  bold (delta D28); on `item_small` the bare quantity (`25 Pcs`) follows the name, larger than the SKU (D30). Captions are Indonesian (D27). `labels/config.py` checks both together
  (`model.py`): elements inside the label, only the type's fields (`model.FIELDS`), plain
  `{field}` placeholders, `below` naming an earlier text element. An element is hidden when
  disabled, when a field it names (or lists in `requires`) is empty, or when a field in
  `unless` has a value. A text element with `below` moves up to `gap` mm under that element's
  last line when it takes fewer lines or is hidden; its `y` is the lowest place, so the bounds
  check uses it.
- **Values** (`data.py`): every value is cleaned once (control characters, `^`, `~`, at most 120
  characters). Item and carton labels: `desc` = `desc_label`, else `item_name`; `qty` =
  `qty_per_pack` on an item label, `qty_per_box` (text as stored) on a carton label;
  `packs_per_carton` only when `qty_per_box` is a plain number that `qty_per_pack` divides.
  `note` = `label_note` (D41). Values typed on the page override them, an empty one clears. `location_label` = `name · code` for each of the item's
  locations (or the one typed) that has a name on the warehouse map, else the code, several
  joined with `, ` (the carton's line takes two lines and the note follows it, `below`); `date` = the
  print date in business time, `19 Des 2026`. Location labels: `location` as stored, `cluster`
  from the warehouse layout.
- **Code payload**: default `{sku}` (locations `{location}`); preset `access` =
  `{sku}*{qty}*{uom}***`, the old MS Access format. A value with anything but
  `A-Z a-z 0-9 space _ - . / : # + , ( ) &`, or an empty one, is an error and the label isn't
  drawn. §7.4's resolver reads both formats. QR at error level M, the largest module that fits
  (2–10 dots); the item and location layouts' 13.5 mm box (location since 2.1.1) gives a SKU 5 dots (0.625 mm, a 13.1 mm QR) and a
  25-module payload 4 dots, the least a phone camera reads reliably from clean print (step 23,
  2026-12-21); Code 128 subset B, the widest module from the element's `max_module` down to 2
  dots that fits, else an error.
- **Text fitting** (`fit.py`, Helvetica widths from `metrics.py`): one line at the largest size
  from `size` down to `min_size` (0.25 mm steps), else wrapped into `max_lines`, else cut at
  `min_size` with "…" and a warning. An element with `h` fills a box instead: the largest size
  whose lines fit it, on one line or several. Line pitch 1.15 x size.
- **Renderers** draw what the layout step decided: `svg.py` (one SVG per row, true size, outline
  rectangles with `stroke="none"` and classes `oc-label-outline` / `oc-element-outline`),
  `pdf.py` (one page per row, Helvetica, vector shapes, standard library only), `zpl.py` (one
  `^XA` block per row at 8 dots/mm: `^CI28`, `^MTT`/`^MTD`, `^MNY`, `^PW` = row width, `^LL` =
  label height; each text line placed with `^A0`, `^FB` only to centre or right-align a single
  line; consecutive identical rows folded with `^PQ`).
- **Printing** (`services/label_print.py`, T22.2): `LABEL_PRINT` `off` (default) / `dry_run` /
  `cups`; ZPL to the stock's raw queue on `LABEL_CUPS_SERVER` with `lp -o raw`, CUPS's job id
  answered; one `labels.print` log line per job, no table. The A4 warehouse map
  (`denah-gudang-a4.pdf` in `WAREHOUSE_DATA_DIR`, delta D36) goes as a PDF to the Epson's driver
  queue `epson` (`send_map`, logged `labels.map.print`). OPERATIONS "Label printers".
- **API** (`routers/admin_labels.py`, `services/label_service.py`, T22.3; API.md): `/admin/labels`
  config, locations, preview, render, print and queues, all behind `labels.print`. A job names a
  layout, a payload (default, preset or format) and items (by SKU, exact, case ignored;
  `queries.label_items`) or locations (`queries.stock_locations` plus the map's locations without
  stock, D38; cluster labels from `layout_service.label_lookup`), each with a count and typed values. An edited copy of the
  layout or the stock (same id) applies to that request only, and printing always uses the
  configured queue. At most 1000 labels per job. Render and print refuse a job with an entry
  error (422 `labels_invalid`).

---

## 8. WebSocket protocol in detail

Frame: `{"type": <event>, "data": [<object>, ...]}`. `data` is **always a list of objects**,
including errors (`[{"detail": "..."}]`). Unknown commands → error frame
`Unknown command: <first 64 chars>`.

Two endpoints share one `ConnectionManager` and one command loop (`routers/websocket.py`,
T6.4): `/ws` (the console's; console accounts only since 2.0.0, rejection = HTTP 403 before
accept, frames without `ts`) and `/v2/ws` (contract v2:
`X-Client-Version` header; failures close after accept with 4400 / 4401 / 4426). Each socket
is tagged with its contract (`socket_contracts`) and its session (`socket_sessions`).
`ConnectionManager.frame()` wraps the shared payload per socket: v1 `{type, data}`, v2
`{type, data, ts}`. Payloads are still built once per audience, whatever the mix of contracts,
so every event reaches v1 and v2 devices and both admins alike.

**Commands → reply to this socket only:**

| Command | Reply |
|---|---|
| `get_items` | `outbound_update` (open scans: own; admins all) |
| `get_orders` | `orders_update` (active orders: claimed by caller; admins all), then `pick_item_entries_update` (own; admins all) |
| `get_stocks` | `stocks_update` (all bins with item name; same for everyone) |
| `get_users` | `users_update` (admins) or error `Forbidden` |

**Old names (T18.3), removed in 2.1.0 (T21.5).** `/v2/shopee/orders…`, `/admin/shopee/orders…`,
`/admin/history/shopee/orders`, the command `get_shopee_orders` (now an unknown command: an
`error` frame) and the second copy of every order frame as `shopee_orders_update` are gone
(`tests/test_old_names_gone.py`). The one deliberate shrink of contract v2 (V1_CLEANUP_DELTA
round 3).

**Server pushes (after commit):**

| Trigger | Event | Recipients |
|---|---|---|
| user created/registered/reset/deleted | `users_update` | admins |
| login request created, decided or cancelled | `login_requests_update` (all pending ones) | admins |
| Shopee starts or stops refusing the server IP, or names a new one | `shopee_ip_update` (`[{ip, undeclared_since, last_seen_at}]`) | admins |
| device approved, revoked, renamed or logged out; assignment created, replaced, cancelled, collected, expired or invalidated | `devices_update` (the whole `GET /admin/devices` list) | admins |
| outbound scan created | `outbound_update` | admins + the scanning user |
| period closed | `outbound_update`, `orders_update` | admins |
| claimed order leaves the active list (period close or sync) | `orders_update` | the operator who claimed it |
| all scans cleared | `outbound_update` | admins |
| sync performed (cache miss) | `orders_update` | admins + the requesting user |
| order claimed | `orders_update` | the claimer + admins |
| pick create / delete | `pick_item_entries_update`; `stocks_update` | caller + admins; everyone |
| v1 pick assign / unassign | `pick_item_entries_update` | caller + admins |
| v2 pick / unassign | `pick_item_entries_update`; `stocks_update` | caller + admins; everyone |
| stock update / transfer | `stocks_update` | everyone |
| task created, cancelled, reassigned, closed, counted, picked, unassigned or blocked | `tasks_update`; `stocks_update` when stock changed | the assigned worker's **v2** sockets (both workers on a reassign) + admins; everyone |

Each recipient's payload is computed for its audience: one shared payload for all admins,
one per operator, one for scope-independent events (`users_update`, `stocks_update`). Payload
items use the same response models as HTTP (`OutboundResponse`, `ShopeeOrderResponse`,
`PickItemEntryResponse` with `item_name`, `StockResponse`, `UserResponse`). Socket closure on
user deletion/reset uses code 1008. A failed send drops that socket.

---

## 9. Exports and history

- `GET /admin/export/scans`: CSV of every scan (open and closed), newest first.
- `GET /admin/export/stocks`: inventory CSV. Both are `StreamingResponse` text/csv built in
  `queries/csv_export.py`. The console saves them through a Blob URL and a hidden
  `<a download>`.
- `GET /admin/history/outbound`, `/admin/history/orders`: `limit` 1–2000 (default
  500), `offset`; total in `X-Total-Count`; the body stays a list. The console no longer
  calls them (2.1.0: History shows days only). History orders (`history.in_history`) are every
  order a close completed (`done`), whatever its status, and every order that left
  (`LEFT_ORDER_STATUSES`: `SHIPPED`, `TO_CONFIRM_RECEIVE`, `COMPLETED`, `TO_RETURN`) even if no
  close completed it (`done: false`). Sorted `COALESCE(done_at, ship_by) DESC, order_sn`. The
  auto-close still uses `SHIPPED_ORDER_STATUSES` (no `TO_RETURN`).
  Optional server-side filters (`queries/history.py`, V2_DELTA D9): `closed_from`/`closed_to`
  on the close time (`closed_at` / `done_at`, inclusive), `day_from`/`day_to` on business days, and
  `q` (ILIKE with `%`/`_` escaped) over label, worker and tags, or SN, worker, tracking number,
  pickup code, courier and buyer name (V2_ORDERS_DELTA Q49; buyer names exist only within
  `RECIPIENT_RETENTION_DAYS`). Orders only: `platform` keeps one marketplace's orders (T18.9;
  `HistoryFilter.platform`); scans and days have no marketplace.
- `GET /admin/history/days` and `/days/{day}` (V2_ORDERS_DELTA C2, R4.2): one row per business
  day, and all of one day unpaged. A closed scan belongs to the day it was **made**; a History
  order is on every day one of its closed scans was made; with none, on the day it was done, else
  on its ship-by day (`_order_days`). `orders_done` counts a day's History orders (the name is
  older than the change), `orders_unscanned` those of them with no closed scan; the console flags
  them, since operations scan every order. The lookup's `day` covers an order that left unclosed.
  A past day can grow when its scans close later. With `q`, only days holding a matching scan or
  order are listed, with their full counts.
- `GET /admin/stock-changes` (`queries/stock_changes.py`, T7.13): `stocks_log` newest first,
  `limit` 1–500 (default 100), `offset`, total in `X-Total-Count`. Filters: `sku` and `actor`
  (exact, case-insensitive), `reason` (repeatable), `from`/`to` (inclusive). Each row carries
  the item name and, for a `ref_type = pick_entry` row, the entry's `order_sn` while the entry
  exists. `task_id` names the task: from `ref_id` on a `ref_type = task` row (a count), or
  through the pick entry's task line (a task pick, its return, `task_cancel_keep`). Legacy rows (before T4.3) have only `message`. The console's Stock & finder reads it.
- `GET /admin/stock/unrecorded` (`queries/stock_coverage.py`, T13.2, P-80): one recursive SQL
  statement resolves the order lines with `ship_by` in the last `days` the way
  `catalog.order_leaves` does (the listing's marketplace BOM by `model_id or item_id`, else
  the line's `model_sku or item_sku`, then standard BOMs with at least one detail down to parts)
  and reports which parts have stock > 0 at a location. This is the location coverage of
  V2_STOCK_DELTA MQ9; `test_stock_coverage_pg.py` checks it against the payload code on the dev
  seed. A BOM cycle ends the expansion (the payload code instead keeps the repeated item as a
  part).
- `GET /admin/orders/{order_sn}/picks` (`queries.order_pick_entries`): every pick of one order,
  ongoing or done, by SKU, shaped like the `pick_item_entries_update` frame (with item names);
  404 `order_not_found`. The History order drawer sets them against `item_list`.
- `GET /admin/lookup?label=` (`queries/history.lookup_label`): orders whose SN or a tracking
  number equals the label and the scans of it, open or closed; trimmed, then exact, at
  most 10 orders and 20 scans, and the History `day` it left on. The console's History answers "did it leave?" from it.

---

## 10. Root routes (the console) and the removed contract v1

Since 2.0.0 (T21.1, P-299) the root serves only what the console calls: `/auth/admin`,
`/auth/refresh`, `/auth/logout`, `/auth/ws-token`, `/auth/handoff` (GET and POST, T24.2: the
routers login handoff, `services/handoff_service.py`; the console's account menu uses it, T24.5,
UX.md), `/meta`, `/items/find`, `/outbound/close`,
`/shopee/reset-cache-state`, `/ws` and `/admin/*`. They change with the console (same image,
same release). `tests/test_v2_routes.py` pins the list and checks that every removed root route
answers 404; `tests/test_ws_console.py` guards `/ws` (frames carry `data` as a list of objects;
a bad ticket, a revoked session or an operator's ticket → HTTP 403 before accept).

**Contract v1** (the Flutter operator client, frozen from v0.4 to 1.x) was served at the root
beside v2 from v0.6.0 and removed in 2.0.0 with the client (`archive/V1_CLEANUP_DELTA.md`): `/auth/login`,
`/auth/register`, `/.well-known/jwks.json`, `/orders` and `/shopee/orders` (+ `/acquire`),
`/outbound` (list and create), `/stocks` (list, `/update`), `/pick-items` (pool, assign, unassign,
delete), the WS command `get_shopee_orders` on `/ws` for operators. Its full inventory is in the
git history of this section (before 2.0.0) and `docs/archive/BRANCH_SPLIT_REVIEW.md` §2.
`client_contract` in `/meta` is `{min: 2, max: 2}`.

---

## 10A. Operator client contract v2 (`/v2`)

Since v0.6.0 (T6.3); the only operator contract since 2.0.0. It only grows (KNOWN_LIMITATIONS
#8): `tests/test_client_contract_v2.py` (snapshot `tests/contracts/client_v2.json`, additive
unless regenerated on purpose) and the committed export `backend/openapi/v2.json`.

- `src/routers/v2/__init__.py` serves the operator operations at `/v2<path>` (list in API.md
  "Operator-client contract v2") **reusing endpoint functions**, response models, summaries and
  error declarations of a root router (`/auth`, `/items`, `/meta`) or of a `v2_source` router
  that is mounted nowhere else (`auth.v2_source` login, `outbound`, `orders`, `stocks`); tags
  are prefixed `v2 · `. No register, JWKS or admin operations.
- Gate (`require_client_version`): `X-Client-Version` integer required (400 otherwise); below
  `min_supported_version_code` from `<CLIENT_RELEASES_DIR>/latest.json` → 426
  `{detail, min_supported_version_code}` (`exceptions.ClientUpgradeRequired`). `/v2/meta` is
  ungated. The metadata file is re-read only when its mtime changes
  (`services/client_releases.py`).
- Order picks (T6.18, `routers/v2/order_picks.py`, rules in §7.5): the v1 pool, assign and
  delete never existed in v2 and left the root in 2.0.0. Claim, pick, unassign and outbound require an operator
  (`require_operator`, `OPERATOR_ONLY`).
- Tasks (T9.2, `routers/v2/tasks.py`, `routers/admin_tasks.py`, `services/task_service.py`;
  rules in §7.10): `/v2/tasks` for the assigned worker (`require_operator`), `/admin/tasks` and
  `/admin/order-tasks` for admins. Order-tasks are derived per request (`task_service.order_tasks`,
  the apps' R4.3 rule: every required SKU exact, none extra). `tasks_update` is sent with
  `send_to_user(..., min_contract=2)`, so v1 sockets never get it; admins get the default list.
- Warehouse layout (T13.5, T13.6; `domain/layout_data.py`, `services/layout_service.py`,
  `routers/v2/layout.py`; the files are made in `tools/warehouse-layout/`, codes like `2G` since
  2.2.0): `GET /v2/layout` (any login, not version-gated, so the console can
  read it) serves `warehouse-layout.json` merged with `cluster-locations.json` from
  `WAREHOUSE_DATA_DIR`. Both are validated together on every change (by size and mtime); a
  pair that breaks a rule answers 503 `layout_invalid` and is never served in part. ETag = hash
  of the served bytes. `features.warehouse_map` in `/meta` (`WAREHOUSE_MAP`) only tells the
  app and the console (Stock & finder, step 17) whether to draw the map. `POST /v2/events` (version-gated) writes `client_event` log
  lines for the map trial.
- `config.CLIENT_CONTRACT = 2`, `/meta` reports `{min: 1, max: 2}`.
- OTA (T6.5, `routers/client_release.py`): `GET /v2/client/latest` and
  `GET /v2/client/apk/{version_code}`, ungated, no user login. They read `X-Device-Token`
  (T8.2, `update_access` in the router): the token of an `active` device (checked in
  PostgreSQL only, so Redis being down never blocks an update). `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN`
  (default false) decides whether a request without one is still served; an unknown token while
  it is off is logged at most once an hour. A download logs `client_update.download` with the
  device. The app collects its token through `needs_token` on register or the state poll and
  keeps it AES-GCM encrypted with its own Keystore key (`oc_update_token`). Files in `CLIENT_RELEASES_DIR`
  (`orderchecker-<code>.apk`, `latest.json`), written only by `scripts.publish_client_release`
  (higher versionCode required, SHA-256 checked after copy, metadata replaced atomically last);
  compose mounts `RELEASES_VOLUME` read-only.
- QR enrollment (T8.3, `services/device_enroll_service.py`, `managers/device_enroll_manager.py`):
  the console's code (Crockford base32, one per admin, 10 min) is shown as a QR drawn with
  `bwip-js` (`frontend/admin-web/src/lib/qr.ts`). `/v2/device/enroll` checks the rate limit and
  the key's signature, refuses a revoked key without using the code, then consumes it and
  `queries.enroll_device` makes the device `active` (no session bound), issues its update token
  and answers its config. Audited as `device.enroll` under the admin who made the code. The app
  (`device/DeviceEnroller.kt`, hidden settings → Enroll by QR) posts to the QR's address, stores
  token and registration, takes the QR's address as its server when no profile is pushed, and
  applies the config.
- Device commands (T8.4b, `services/device_command_service.py`,
  `managers/device_command_manager.py`): `update_now` and `refresh_config` wait in Redis until the
  device acks them; delivered by `conn_mgr.send_to_sessions` to the v2 sockets of the device's
  live sessions (`queries.session_ids_of_device`), on a v2 socket's connect
  (`routers/websocket.py` `_deliver_device_commands`), and in every state answer. The ack is
  signed like the poll and shares its nonce store. The app (`device/DeviceCommandRunner.kt`)
  skips ids it handled, waits for an idle scan queue before an update, and acks before the
  install starts.
- Device config (T8.5, `services/device_config_service.py`): `PUT /admin/devices/{id}/config`
  stores the settings (validated by `DeviceConfigSettings`, only set keys kept);
  `GET /v2/device/config` answers them to the device holding a valid update token (always
  required), adding `DEVICE_ACCESS_CLIENT_ID`/`_SECRET` to a pushed profile at answer time (never
  stored per device). `version` = first 12 hex of SHA-256 over the canonical answer (label
  included); register and state answers carry it as `config_version`. The app
  (`device/DeviceConfigSync.kt`) fetches at start and when the version changes, applies scan
  keys at once and a profile only after `probeProfile` reached one of its addresses.
- Devices (T6.6, `routers/device.py`, `services/device_service.py`, `queries/devices.py`):
  `POST /v2/device/register` verifies an ECDSA P-256 signature over the caller's `sid`
  (`cryptography`), upserts by public key (new → `pending`, `revoked` → 403 and the calling
  session revoked (T8.1), row lock + retry on a first-registration race) and sets `sessions.device_id`. The gate stores the version in
  `request.state.client_version`; `get_current_principal` passes it to
  `get_user_for_session`, which updates the device in the same transaction: `last_seen_at` on
  the 60 s throttle, `app_version_code` at once when it changed. Root (v1) requests never touch
  devices. `GET /admin/devices` lists them (`AdminDeviceResponse`: the device plus `online`,
  true when a live session of the device has an open WebSocket right now, from
  `conn_mgr.live_session_ids()` → `queries.device_ids_for_sessions`; V2_DELTA Q35). `last_seen_at`
  moves only on HTTP requests, so `online` is what the console shows as status. Approve and
  revoke: §5 "Device approval and revocation". The list also carries `reachable`, `assignment`
  and `last_assignment` (§5 "Per-device logout and worker switch").
- Device state (T8.4a, `routers/device.py`, `services/device_assignment_service.py`):
  `POST /v2/device/state`, gated, no user token, signed with the device key (§5). The only
  `/v2/device/*` operation behind the version gate.

---

## 11. Maintenance scripts (`backend/scripts`, run as `python -m scripts.<name>`)

| Script | Purpose |
|---|---|
| `set_admin_password` | apply the configured `ADMIN_PASSWORD` to the existing admin; refuses defaults; revokes its refresh tokens |
| `clear_open_pick_entries --confirm` | one-time T4.4 cutover: delete all order and v1 pick entries and their allocations **without** restoring stock (task picks are kept); logs `cutover_clear` |
| `stock_merge_single [--confirm]` | merge multi-bin SKUs onto their first bin before switching to `single` (dry run without `--confirm`) |
| `stock_drop_empty [--confirm]` | remove stock rows at exactly 0 with no location, each logged `drop_empty`; counts (and the kept negatives and located zeros) only without `--confirm` (T13.1) |
| `shopee_order_probe [--times] [ORDER_SN ...]` | read-only: ask Shopee's `get_order_detail` for the given SNs (default a made-up one) and print the error envelope and each order's number and status, never buyer data (SHOPEE_CLAIM_DELTA CQ8); `--times` adds its timestamps, `cod` and `payment_method` (T19.2, OPERATIONS) |
| `tiktok_order_probe [--awaiting N] [ORDER_ID ...]` | read-only: TikTok Shop / Tokopedia orders by id, and/or the N latest awaiting shipment: status, marketplace, COD and timestamps, never buyer data (T19.2, OPERATIONS) |
| `shopee_format_report [--days N] [--no-api]` | read-only: formats of Shopee ids, tracking numbers and outbound scans, and the state of item and BOM data, all masked (OPERATIONS) |
| `seed_dev [--reset] [--scenario picking]` | synthetic orders/items for development; refuses under production rules |
| `ci_migration_gate.sh` | CI: upgrade from the previous release tag to head |

---

## 12. Frontends

The two Flutter apps (the operator client, the admin) were removed in 2.0.0 (T21.1, T21.2). The
console (§12.3) and the Kotlin operator app (§12.4, §12.5) remain.

### 12.1 Operator client (`frontend/client`): removed

The Flutter operator client (contract v1) was removed in 2.0.0 (T21.1). The operator app is
`frontend/client-android` (§12.4, §12.5; behaviour per screen in `docs/UX.md`).

### 12.2 Admin app (`frontend/admin`): removed

The Flutter admin was removed in 2.0.0 (T21.2). `frontend/admin` now holds only the image that
serves the console at `/` (Dockerfile, `nginx.conf.template`): `/assets/*` immutable, every other
path `no-cache` with `index.html` as fallback; `/auth /admin /outbound /items /shopee /meta /v2`
and `/ws` proxied to `BACKEND_HOST:BACKEND_PORT` (same origin, no CORS; a page path must not
start with one of them, `test_nginx_proxy.py`), resolved at request time through the container's
DNS (`resolver ${NGINX_LOCAL_RESOLVERS}`, a variable in `proxy_pass`), so a recreated `server`
is found without restarting nginx; `/console/...` → 301 to the root and a
self-removing `/flutter_service_worker.js`, for one release (P-300). OPERATIONS "Console Web
Hosting & Deployment".

### 12.3 Console (`frontend/admin-web`)

- **Overviews and Dashboard** (step 20): `lib/overview.ts` builds each app's alerts (with a
  rank, lower first) and numbers from the stores the pages use (`orders`, `orderAttention`,
  `tasks`, `devices`, `workers`, `shopeeIp`, `stock`, `unrecorded`), so live frames keep them
  current and there is no endpoint of their own; `OverviewPage` and `OverviewAlerts` draw them;
  the Dashboard merges every app's alerts and shows each app's first numbers. `nav.ts`
  `overviewPages(app)` lists an overview's pages (its own group only). App colours per theme:
  `lib/appColors.ts`.
- **Browser title** (`lib/pageTitle.ts`, T19.7): *Bakingholic Console* on the Dashboard (and the
  login); another page is *[page] · [its app]* (*Orders · Order Checker*, *Logs · Admin*), or
  *[page] · Bakingholic Console* outside the apps (Server). A ` (dev)` suffix when the public
  `GET /meta` reports an `app_env` other than `production` (`development`, `staging`). It follows
  the route and the language; while `/meta` is unreachable or `app_env` is empty there is no
  suffix. The favicon (`public/favicon.svg`) is the Android launcher
  icon's checkmark tile in #335C92.
- **Version:** `package.json`'s version, injected at build time (`vite.config.ts` `define`
  `__CONSOLE_VERSION__`, `lib/version.ts`), at the foot of the sidebar and the phone drawer and on
  the Server page next to `/meta`'s `server_version`. Bumped with the first console change
  after a release; CI's `versions` job checks it (CLAUDE.md).
- **Worker colours** (T15.1, CONSOLE_UX_DELTA, P-92): `lib/workerColor.ts` hashes a username
  (FNV-1a) to one of 12 palette entries (light and dark variants, each at least 3:1 on the
  card background). `stores/workerColors.ts` walks the sorted worker list (`/admin/users`, loaded
  once if no page has) and moves a clash to the next free entry; a name outside the list uses
  the plain hash. Nothing is stored, so a colour can change when a worker is added or deleted.
  Shown as the order card's left line (`cardLineStyle`) and as `WorkerDot.vue` before names.
- **Deep links into Orders:** `?find=<order or label>` opens History with that search (Stock &
  finder, Changes tab). `?sn=<order_sn>` (T15.2, Tasks) waits for the orders, then
  `ordersBoard.reveal(sn)` clears only the filters that hide it, opens its status group and card
  and sets `focus`; the view switches to Ongoing, scrolls to `[data-jump=sn]` (the paired row, or
  the card in the other layouts), outlines it (`.oc-jump`, 2 s fade) and drops `sn` from the
  URL. Not ongoing: History with that search.
- **Marketplaces** (T18.8, T18.9): *Orders need attention* above Orders (§7.11).
  `MarketplaceMark.vue` names an order's `platform` (`lib/orders.marketplaceName`: Shopee,
  Tokopedia, TikTok Shop, else as it came) on cards, paired rows, History and day groups. The
  marketplace filter (`ordersBoard.platform`) shows once the ongoing orders span two
  marketplaces. History has no marketplace filter since 2.1.0 (days only). `isInstant` reads
  `delivery_option`, then `shipping_carrier`, for "instant", "same day" or "sameday", hyphens
  and underscores read as spaces; the card tags such orders *Instant / same day* and shows the
  delivery option after the courier. The Sync button says *Sync orders* and calls
  `POST /admin/orders/sync` (T19.1, §7.1). TikTok Shop's mark is black, white in the dark theme.
- **Size** (T19.4, P-287, P-293): `lib/size.ts` holds the choice (Small 80 %, Medium 90 %,
  Large 100 %; `localStorage` `oc.console.size`, the default not stored). The default is Medium
  on a phone (below 768 px when the console loads, `defaultSize()`) and Small otherwise, like `lib/theme.ts`.
  `lib/tokens.ts` builds Naive UI's `themeOverrides` from it (every component's `self()`
  variables that are pixel lengths, times the factor; colours and corner radii untouched, so one
  set serves both themes; text to 0.1 px, other lengths to whole pixels) and the console's CSS
  variables (`--oc-bar-h`, `--oc-side-w`, `--oc-pad`, `--oc-pad-phone`, `--oc-font`,
  `--oc-font-small`, `--oc-title`, `--oc-gap`, `--oc-scale`), which `App.vue` sets on `<html>`.
  `useFillHeight` leaves `--oc-pad` below a filling page; the phone's sticky headers reach over
  `--oc-pad-phone`.

### 12.4 Android operator app: server profile and address switch (`frontend/client-android`, `net/`)

Checked 2026-12-06. How the app finds the backend (decided in archive/V2_SERVER_ADDRESS §4.2; the
server side is OPERATIONS "Domain access").

- **Profile** (`ServerProfile`, kept by `settings/ProfileStore`): `primary`, optional
  `fallback`, optional Access service token (`accessClientId`, `accessClientSecret`). A release
  build's default is the production LAN address (`http://192.168.1.50:8000`); debug and
  rehearsal builds default to `http://10.0.2.2:8000` (a local backend on the emulator's host),
  so a development build never starts at production. `-Poc.defaultServer` overrides both. The `CF-Access-Client-Id` / `-Secret` headers are added only when both halves are
  set, to every API call, the WebSocket upgrade, the updater and the probes. Addresses must be
  `http://` or `https://`.
- **Switch rule** (`AddressSelector`, used by `ApiClient`): the active address is the last one
  that answered; calls try it first, then the other. A **connection failure** moves to the other
  address (`ConnectionFailure`): any `IOException` (DNS, TCP, TLS, timeout), Cloudflare 520–527
  and 530, a response with `cf-mitigated`, or a redirect to `*.cloudflareaccess.com` (an Access
  block, e.g. a missing or expired token). Any other HTTP answer, 4xx included, is a real answer
  and never switches.
- **Back to the primary:** while on the fallback, the app probes `GET /v2/meta` on the primary
  at most every 3 minutes (checked every 5 s in `AppViewModel`) and moves back when it
  answers. The top bar shows a **LAN** chip while on the fallback, and Device info names the
  network in use.
- **WebSocket:** connects to the active address; the scheme follows it (`http` → `ws`,
  `https` → `wss`).
- **Connection banner** (T6.15f, `ui/ConnectionBanner.kt`, app 2.6.0): on Home only, once the
  WebSocket has not been `CONNECTED` for 5 s (the timer keys on "not connected", so the retry
  cycle does not restart it), an amber strip says the data may be out of date and the app is
  reconnecting. Live updates only, not HTTP failures; no button.
- **Updater** (`UpdateChecker`): tries **every** address of the profile, so a broken tunnel or
  token never blocks an update on the warehouse Wi-Fi.
- **Cleartext** only to `192.168.1.50` (`res/xml/network_security_config.xml`); everything
  else, the domain included, must be HTTPS.
- **How a profile changes**, never with a relogin (tokens don't depend on the host): hidden
  settings (PIN), the enrollment QR (its address becomes the primary when no profile is pushed,
  §10A), or a pushed profile (§10A "Device config"; applied only after `probeProfile` reached
  one of its addresses with its own token).

---

### 12.5 Android operator app: marketplace mark (T18.10)

`ops/OrderLogic.marketplaceMark(platform)` gives the name and colour (the console's; an
unfamiliar platform as it came, in grey; null or blank: no mark), drawn by
`ui/ops/MarketplaceTag.kt` on Picking's order card and the Tasks order row, in a `FlowRow` after
the progress line so an 18-digit id keeps the title's width on the MT67. The generated model
defaults `platform` to `shopee`, so an older server's orders show *Shopee*. Scanning is
unchanged: its six-digit rule lets TikTok ids through, and the server decides by shape (§7.2).

### 12.6 Android operator app: camera scanning (step 23)

- **Input:** `ScanPrefs.input` (`scan_input`: `WEDGE` by default, or `CAMERA`, pushed by
  `DeviceConfigSync`) and `camera_beep` (on by default) reach every `ScanField` through
  `LocalScanInput` / `LocalCameraBeep`, provided in `MainActivity`. On `CAMERA` a field takes a
  `camera: CameraPresentation` (`STRIP` by default, or `SHEET`). On `WEDGE` it is unchanged.
  `SHEET`: Picking (order scan, SKU, list search) and the Finder; the other scanning screens use
  the strip (P-319). The Tasks pick screen calls `ScanField(stripHere = false)` and places
  `ScanFieldStrip` above its SKU and quantity row; the strip submits through the field
  (`ScanFieldState.cameraRead`). The hidden settings' scanner test sets the input and the beep
  (`AppViewModel.setScanInput` / `setCameraBeep`); a console push replaces the input later.
- **Keyboard:** `MainActivity` frames the app with `appFrame()` = `systemBarsPadding().imePadding()`.
  On Android 15+ (targetSdk 35+, edge-to-edge) the window no longer shrinks for the soft
  keyboard, so the IME padding keeps a screen's primary action above it. On API 30 (the MT67)
  the window resizes and the IME inset stays zero.
- **Enrollment by camera** (T23.5, `ui/EnrollSection.kt`): on a device with any camera
  (`FEATURE_CAMERA_ANY`), whatever its scan input, the field has a camera button that opens
  `CameraSheet` with `check = isEnrollQr` (only `oc-enroll:1:<address>:<code>`); anything else
  keeps the sheet open with *Ini bukan kode pendaftaran*, the QR fills the field and enrolls.
- **Decoding** (`scan/camera/`): CameraX `Preview` and `ImageAnalysis` (about 1920×1080,
  `ANALYSIS_LONG`/`ANALYSIS_SHORT`, keep-only-latest, one background thread) in a
  `UseCaseGroup` whose `ViewPort` has the view's shape, so the analysed crop is what the screen
  shows. The camera zooms to `CAMERA_ZOOM` (2×, within what it can do) and focuses and meters on
  the aiming line for 3 s when it starts and on a tap of the picture, then goes back to its own
  continuous focus. **Quirk:** reading depends on the camera's focus, so a label held too close
  doesn't read; and a Code 128 needs about 2 px per bar, which at the old 720 px across meant
  holding it closer than the camera focuses (QR read, Code 128 didn't). The zoom and 1080 px let
  the label be held about 3× farther. The hidden scanner test, on the camera, offers a zoom
  (1×/1.5×/2×/3×, through `LocalCameraDebug`) and shows each frame's `frameReport`: upright
  size, decode time, zoom, every code found and whether it crosses the aiming line. `ZxingDecoder` (zxing-cpp, QR and
  Code 128) gives boxes as fractions of the upright crop. `chooseAimed` keeps the code crossing
  the middle line nearest the centre. `CameraRepeatRule` drops a value seen within 2 s, so a
  label held in view is read once.
- **Views** (`ui/scan/camera/`): `CameraStrip` and `CameraSheet` over a `CameraHost` (the
  CameraX surface in `CameraXSurface.kt`, and the permission). The Compose UI tests swap in a
  fake through `LocalCameraHost`. The strip runs only while the permission is granted, it isn't
  paused (20 s idle or the pause button), no `TrayPanel` is shown (`CoversCamera` /
  `LocalCameraCovers`), the window has the focus (a dialog is its own window) and the screen is
  resumed. It folds while the keyboard is open (`keyboardOpen()` reads the window's insets, since
  the activity fits the system windows on API 30). On a camera device, closing the keyboard ends
  typing. On stopping, the surface keeps the last analysed frame. A read is submitted as
  `ScanEnding.CAMERA` through the field's own `ScanGate` (300 ms double-read rule, busy
  refusal).
- **Permission:** `CAMERA` with `uses-feature android.hardware.camera required=false`. It is asked
  once per app start, when a view first opens. After a refusal the views show *Camera not
  allowed* and open the app's Android settings. The permission is checked again on resume.

## 13. Tests and CI

- `backend/tests/test_*.py`: unit, contract, OpenAPI, settings guard, event-loop guard,
  logging, managers, request limits, datetime format. No database needed.
- `backend/tests/integration/*_pg.py`: run only with `TEST_DATABASE_URL` pointing at a local
  database named `*_test`; schema from `alembic upgrade head`; covers locks, stock engine
  (both modes), sync, history, retention, outbound, migrations, seed.
- CI (`.github/workflows/ci.yml`, hardened in step 14): a PR runs only the jobs whose files
  changed. Backend: `uv sync --locked`, Ruff lint and format, `ty`, pytest with PostgreSQL;
  migration gate; Android build and tests; console ESLint, `vue-tsc`, Vitest, build; security
  scans (gitleaks, Semgrep, pip-audit, npm audit, dependency review); actionlint. `ci-ok` sums
  them up and is the only required check. Flutter jobs run but don't count; a manual
  `integration` job runs API smoke tests against a live backend. Details: TESTING.md.
- Commands: TESTING.md.

---

## 14. Open gaps observed in code

Facts verified against the source on 2026-11-21. Fixing them is not scheduled unless the
plan says so.

1. Process-local state (sockets, sync cache/lock, Shopee circuit, JWT key rotation): one worker
   only. Every process starts `key_mgr.rotate_keys_task()` on the shared `data/keys` volume, so
   several workers would each rotate and prune keys (verified 2026-12-20; TODO.md backlog).
2. ~~Access tokens stay valid until expiry after logout~~: fixed by sessions (T6.2).
3. `refresh_tokens.revoked_at/ip_address/agent` are
   never written (sessions hold IP and agent since T6.2).
4. `queries/engine.py` still falls back to SQLite when `DATABASE_URL` is missing; production
   rules refuse that at startup, development would fail on the multi-schema model.
5. Period closure pushes updates to admins only; operators see closed scans disappear on
   their next `get_items`. Orders too: the v2 app learns of a close from the 409 of its next
   pick or unassign, and then reloads its orders.
6. `AppState` in both apps holds all network and view state in one class (1–1.2k lines).

---

## 15. Change checklist

| If you change… | Also check |
|---|---|
| anything the operator client calls | §10; run the contract tests; never change success codes or WS `data` shape |
| a datetime field | use `UTCDateTime` |
| a model column | new Alembic revision; integration drift test; ARCHITECTURE "Data ownership" |
| stock logic | `LocationPolicy` only for mode differences; log every change with a reason; tests in both modes |
| a new `async def` touching the DB | `asyncio.to_thread`; `test_event_loop.py` |
| a broadcast | send only after commit; keep `data` a list of objects |
| a config key | `.env.example`, OPERATIONS, and `settings_guard` if it is unsafe in production |
| token identity (`JWT_*`, `APP_ENV`, `data/keys`) | forced relogin; DEPLOY_RUNBOOK.md window |
| an admin endpoint | admin app + API.md; nginx proxy list if it is a new top-level path |
| a screen (Android app or console) | `docs/UX.md` in the same change; Android at the MT67's size, console at 390 px and desktop |
| a user-facing error (v2, admin) | give it a `code` (`with_code` or `code=`), list it in API.md "Error codes", add it to the apps' translations (T10.4, T10.6); never reuse a code; `test_error_codes.py` checks the query layer and the list |
