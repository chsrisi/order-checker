# Code rules

> Rules for new and changed code in the backend, the console and the scanner app, and the
> architecture changes recommended next. Written 2026-12-19 from a review of
> `feat/history-shipped-orders` and of the code around it (checked against `11ecce1`).
> [ARCHITECTURE.md](ARCHITECTURE.md) describes the system; this file says how code is placed
> and written in it. When they disagree, fix the one that is wrong in the same change.

## 1. Backend: routers, services, queries, managers

```text
routers/            HTTP and WebSocket: validation, auth dependencies, status codes
  → services/       workflows: rules, error translation, notifications, payloads
    → services/queries/   SQL: one short transaction per function, ORM rows out
    → services/managers/  process state: keys, tickets, caches, tokens, sockets
      → models/, domain/ (§1.1), config, timezone
```

| Layer | Does | Does not |
| --- | --- | --- |
| `routers/` | Declare the route (summary, description, `responses`), check scope (`require_admin`, `get_current_user`), call **one** service function, set headers. A plain read may call `queries.*` directly, plus a pure response mapping. | Open a session, import `sqlalchemy`, hold rules, loop over business data, call Shopee/TikTok. |
| `services/` | Business rules and workflows, `DomainException` with a code, WebSocket broadcasts after the commit, building response models (`order_payload.py` builds the order and pick payloads). | Import from `routers/`, open sessions (ask a query; `item_parts(sku, db=None)` shows the pattern). Raise FastAPI's `HTTPException` (§3 R5). |
| `services/queries/` | One transaction per function (`with get_db()`), optional `db` argument to join a caller's transaction, ORM rows or plain tuples/dicts out, `LookupError`/domain `ValueError`s for the service to translate. | Import a service, a manager or a router; build Pydantic responses; broadcast. |
| `services/managers/` | Long-lived per-process state (`conn_mgr`, `token_mgr`, `cache_mgr`, …). | Hold business rules that belong to a service. |

Rules that go with it:

- **Errors:** services raise `DomainException(status, detail, code, params)` with a stable
  `snake_case` code listed in `docs/API.md` ("Error codes"). Routers raise `CodedHTTPException` only for transport-level checks
  (auth, version gate, a malformed request).
- **Sync and async** ([ARCHITECTURE.md](ARCHITECTURE.md), `tests/test_event_loop.py`): a route
  that only does blocking work is a plain `def` (FastAPI's threadpool). Use `async def` only
  when it awaits something (a broadcast, an HTTP call), and then every blocking call goes
  through `asyncio.to_thread`.
- **One implementation per answer:** a payload built in two places (WS frame and REST route)
  comes from one builder. Example: `order_payload.pick_entry_responses` feeds both the
  `pick_item_entries_update` frame and `GET /admin/orders/{sn}/picks`.
- **Reuse a query before writing one:** extend the existing filter function
  (`get_pie_data(order_sn=…)`) rather than adding a second query for the same rows.
- **Mirrored constants say where the original is**, for example `LEFT_ORDER_STATUSES` in
  `queries/history.py` ↔ `LEFT_STATUSES` in the console's `lib/orders.ts`.
- **Tests patch a name where it is looked up.** If `connection_manager` calls
  `order_payload.pick_entry_responses`, which calls `item_names_for`, patch
  `order_payload.item_names_for`. Patching `queries.item_names_for` misses, and the test then
  reaches a real database. A full-suite hang on 2026-12-19 came from this.

Enforced by `tests/test_layering.py`: queries import no service, manager or router; routers
import no `sqlalchemy` and no session; services import no router; pure modules stay pure. Its
`ALLOWED` set lists the known exceptions, each with its reason. Shrink it; never grow it
without a reason written beside the entry.

### 1.1 Models and pure modules

- **`models/`** is one package, imported as `src.models` (every name is re-exported):
  - `common.py`: enums, value sets, size limits, `UTCDateTime`. These are shared by the tables
    and the schemas.
  - `orm.py`: the tables. A change here comes with an Alembic migration.
  - `api.py`: the request and response schemas. A change here regenerates `openapi/*.json`;
    operator-facing ones are contract v2, additive only.
  - `shopee_wire.py`: Shopee's own response shapes.

  Put a new name in the file for what it is. The import order is
  `common` ← `orm`, `api`, `shopee_wire`: a table never imports a schema, and the other way
  round.
- **`domain/`** holds rules and data shapes with no I/O (no session, HTTP, Redis or manager):
  `order_times.py`, `tiktok_mapping.py`, `layout_data.py`. Any layer may import them; they
  import nothing above `config` and `timezone` (`test_layering.test_domain_stays_pure`). A new
  pure package, such as label rendering on `feat/labels`, goes under `domain/` too.

## 2. Frontends: shared implementations

### 2.1 Console (`frontend/admin-web`)

```text
views/          one per page: layout, which components, route query
components/     shared building blocks; components/<area>/ for one area's parts
lib/            logic without Vue (pure functions, tested in *.test.ts) and composables (use*)
stores/         Pinia: server state and its live updates
api/            the typed client (schema.d.ts is generated: npm run gen:api)
i18n/           every visible text, en.ts and id.ts with the same keys
```

- **One component per UI concept, used everywhere it appears.** Before adding markup, look for
  an existing component:

  | Concept | Component |
  | --- | --- |
  | A list page with a frozen head and foot | `FrozenPage.vue` |
  | A tray (item, location, order, task opened from a list) | `TrayPanel.vue` |
  | An order's lines (picked / required) | `orders/OrderLines.vue` |
  | An item's title (SKU, name, barcode) | `stock/ItemTitle.vue` |
  | Marketplace mark, worker dot, search highlight | `orders/MarketplaceMark.vue`, `WorkerDot.vue`, `orders/HighlightText.vue` |

- **Shared logic goes in `lib/`**, not in a component's script. Examples: tag colours
  (`ORDER_STATE_TAG`, `LINE_STATE_TAG`), status lists, time formatting, `progress()`. A rule
  coded in two components is a bug waiting to happen.
- **Shared styles:** use the global `oc-*` classes in `App.vue` (`oc-mono` for SNs, tracking
  numbers and labels; `oc-strip` for one-line banners) instead of copying a scoped rule. Sizes
  use `calc(Npx * var(--oc-scale, 1))`.
- **Both layouts** (`docs/UX.md` §1.3): `useIsMobile()` decides the layout. A phone layout is
  cards and stacked controls, and trays follow §1.1.
- **Test hooks:** new markup uses `data-test="…"`. The 35 older `data-testid` attributes stay
  until their area is touched (§3 R9).

### 2.2 Scanner app (`frontend/client-android`)

- Screens live in `ui/ops/*Screen.kt`. Shared composables sit beside them:
  - `TrayPanel` (every tray)
  - `ScanField` (the scan input, `ui/scan`)
  - `UnassignDialog`
  - `MarketplaceTag`
  - `noKeyFocus()` (anything tappable next to the scan field)
- State and server calls go through `OpsController` and the repositories. Logic without
  Compose (`ops/OrderLogic.kt` …) is plain Kotlin with JVM unit tests.
- Compose UI tests run on Robolectric in `testDebugUnitTest` (`docs/TESTING.md`); tags are
  `snake_case` (`tray_close`).

### 2.3 Across the two frontends

Kotlin and Vue can't share code, so they share three things instead:

1. **The server's answer.** Compute it once on the server and send the field (`day`,
   `orders_unscanned`, the expanded order lines) rather than re-deriving it in both apps.
2. **The UX rules in `docs/UX.md`.** The same concept behaves the same way in both apps (the
   tray rule, §1.1) and is drawn by one component in each.
3. **The names.** The same thing has the same name in both apps, the API and the docs (tray,
   picks, History order).

## 3. Recommended architecture changes (not done)

The current shape (routers → services → queries/managers, views → components → lib/stores) is
sound and stays. These changes remove the places where it is bent, roughly in order of value
for effort.

| # | Change | Why | Size |
| --- | --- | --- | --- |
| R1 ✅ | **Done 2026-12-19.** A `src/domain/` package for pure modules (`order_times`, `tiktok_mapping`, `layout_data`; later `labels/`). | Queries imported them from `services/`, which read as an upward import. In `domain/`, any layer may use them and they test without a database. | Moves + imports. |
| R2 ✅ | **Done 2026-12-19.** `order_payload.py` split: the batched catalog loader and line resolution (`Catalog`, `load_for_orders`, `order_leaves`, `expand_lines`, `item_parts`, `unmapped_lines`) → `queries/catalog.py`; the payload builders stay in services. | `test_layering.ALLOWED` is now empty: no query reaches into services. | Covered by the payload and coverage oracle tests. |
| R3 ✅ | **Done 2026-12-19.** `models.py` (2 170 lines) → `models/` with `common`, `orm`, `api` and `shopee_wire` (§1.1), re-exported as `src.models`. | Tables and schemas change for different reasons: migrations versus the contract (`openapi/`, `client_v2.json`). One file mixed the reviews of both. | Mechanical; migration gate and drift check pass. |
| R4 | Services and tests import the query module (`from .queries import pick_items`) instead of the package re-export. Retire `queries/__init__.py`'s 200-line list over time. | One name per function means patches land where the call looks it up (§1, the test hang), and the import graph shows real dependencies. | Gradual, file by file. |
| R5 | Five services raise FastAPI's `HTTPException` (`auth_service`, `shopee_service`, `device_command_service`, `device_assignment_service`, `login_request_service`). Use `DomainException` instead. | Services stop depending on the transport, and every error carries a code. | Small per service; check `test_error_codes.py`. |
| R6 | Split `routers/admin.py` (≈ 800 lines) by area, as `admin_orders`, `admin_tasks` and `admin_imports` already are. | Smaller files with one tag each; easier reviews. | Small; `route_roles.json` unchanged. |
| R7 | Split `import_service.py` (≈ 1 230 lines) into read, check and apply. | It is the largest service, and one reason to change touches all of it. | Medium. |
| R8 | Serve the status groups (`LEFT_ORDER_STATUSES`, the known statuses) from the server, through `/meta` or an OpenAPI enum. | The console holds a hand copy; a new status would drift. | Small, additive. |
| R9 | One test-hook attribute in the console (`data-test`). | Two spellings (75 / 35) make selectors guesswork. | Small, tests only. |

## 4. Review of 2026-12-19: what was changed

- **Backend:**
  - The pick payload builder moved from `queries` to `services/order_payload.py`.
  - The new picks route goes through `pick_item_service.order_picks`, a plain `def`, with a
    coded 404. Its query reuses `get_pie_data(order_sn=…)`.
  - `routers/v2/items.py` no longer opens a session (`bom_service.item_parts`).
  - `queries/csv_export.py` no longer imports `layout_service`: the router passes the labels.
  - `sync_router` was renamed `new_router` (it holds every route without an old `/shopee/`
    name).
  - `tests/test_layering.py` was added.
- **Console:**
  - The task detail is drawn on `TrayPanel`. Before, a full-width drawer on phones covered
    the app bar (§1.1).
  - `OrderLines` serves OrderCard and History's order tray.
  - `ItemTitle` serves ItemCard and the Stock tray.
  - The tag colour maps live in `lib/orders.ts`.
  - Five copied `.mono` rules became `oc-mono`.
- **Scanner app:** no changes beyond formatting. Its screens already share their composables.
