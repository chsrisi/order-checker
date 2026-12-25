# API guide

The development base URL is `http://localhost:8000`. Swagger UI is available at
`/docs`, ReDoc at `/redoc`, and the machine-readable schema at `/openapi.json`.

## Authentication

Operators log in with `POST /v2/auth/login` (the operator app), the console with
`POST /auth/admin`.
Send the returned access token on protected routes:

```http
Authorization: Bearer <access_token>
```

Access tokens last 15 minutes. Every login starts a **session**; its id is the `sid` claim
of every access and refresh token of that login (required since v0.6.0). `POST /auth/refresh`
consumes a stored refresh token and rotates both tokens within the same session. Each request
checks that the token's session is still live, so ending a session (logout, password reset,
"log out everywhere", user deletion) makes its access **and** refresh tokens fail with 401 on
the next request and closes its WebSocket connections (code 1008). (The public key endpoint
`/.well-known/jwks.json` left with v1 in 2.0.0: no app verifies tokens itself.)

Access tokens also carry **`lang`**, the account's language (`id` or `en`; `id` when the account
never chose one). The apps read it at session start and switch to it (V2_LOCALIZATION_DELTA
rounds 4–5, P-40); the server never uses it. A token without `lang` (from an older server)
means `id`. A change shows up in the claim from the next token pair on (login or refresh).

## HTTP endpoints

| Method | Path | Scope | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/admin` | Public | Console login (accounts with the console permission). **429** after 10 failed attempts for a username within 15 minutes |
| POST | `/auth/refresh` | Public | Rotate refresh token pair |
| POST | `/auth/logout` | Public | End the refresh token's session (its tokens stop working at once, its sockets close) |
| POST | `/auth/ws-token` | User | Create 30-second one-use WS ticket |
| GET | `/auth/handoff` | User | `{available}`: the account has a routers permission (`routers.admin`/`routers.view`) and `ROUTERS_CONSOLE_URL` is set; the console shows "Open routers" only then (T24.2) |
| POST | `/auth/handoff` | User | A one-time code for routers' console: `{code, expires_in: 60, url}`; open `url` + `#code=<code>`. Single use, bound to this session and to `ROUTERS_AUDIENCE`. 403 `routers_not_allowed`; 429 `handoff_rate_limited` (more than 5 a minute); 503 `handoff_unavailable` (routers not configured, or Redis down). Routers redeems it through the internal API (below) |
| GET | `/meta` | Public | `{server_version, api_version, client_contract: {min, max}, app_env, stock_location_mode, features}`. `server_version` is the backend release (SemVer); the contract version is `client_contract`, not a SemVer. `api_version` is an alias of `server_version`, kept because the app 3.0.0 requires it; `client_contract` is `{min: 2, max: 2}` since 2.0.0 (`{1, 2}` from v0.6.0). `features.self_registration` is always `false` since 2.0.0. No secrets or hostnames. New clients read it to negotiate the contract and adapt the stock UX. `features.worker_language` (T10.7): the server has the `lang` claim and `PUT /v2/me/language` |
| GET/DELETE | `/admin/users` | Admin | List (`{username, scope, language}`)/delete client users. Delete restores the stock of the user's pick entries, deletes its scans and tokens, releases its orders and closes its WebSocket sessions |
| POST | `/admin/users` | Admin | Create a client-scope operator `{username, password}`; 409 if the username exists |
| POST | `/admin/users/{username}/password` | Admin | Reset a client password `{password}`; revokes all sessions and closes sockets; 404 for unknown or admin accounts |
| GET | `/admin/devices` | Admin | v2 devices, most recently seen first: `id`, `status` (`pending`/`active`/`revoked`), `current_username`, `model`, `android_version`, `app_version_code`, `enrolled_at`, `last_seen_at`, `online`, `reachable` (polled from its login screen within 30 s), `assignment` (`{username, mode, admin, created_at, expires_at}` or null), `last_assignment` (`{username, mode, admin, outcome, at}`, outcome `collected`/`expired`/`replaced`/`cancelled`/`invalid`, kept 1 h), `has_update_token` (T8.2), `config` (the pushed settings, T8.5, or null), `commands` (waiting, `[{id, kind, admin, created_at, expires_at}]`, T8.4b), `last_command` (`{id, kind, admin, outcome: done\|failed\|cancelled, detail, at}`, kept 1 h). Live: WS `devices_update` |
| POST | `/admin/devices/enrollment-code` | Admin | A one-time code to enroll a device (T8.3): `{code, qr_text, address, expires_at}`; `qr_text` = `oc-enroll:1:<DEVICE_ENROLL_ADDRESS>:<code>`, 8 characters of Crockford base32, valid 10 min, one live code per admin (a new one replaces it). 409 `enrollment_not_configured` without `DEVICE_ENROLL_ADDRESS`; 503 Redis down |
| POST | `/admin/devices/{id}/commands` | Admin | `{kind: "update_now"\|"refresh_config"}` (T8.4b). Replaces a waiting command of that kind; sent to the device's open v2 sockets at once, else in its next state poll; waits up to `DEVICE_COMMAND_TTL_SECONDS` (24 h) for the device's ack. 409 `device_is_revoked`; 404; 503 Redis down. Returns the device |
| DELETE | `/admin/devices/{id}/commands/{kind}` | Admin | Cancel a waiting command; idempotent. 503 Redis down. Returns the device |
| PUT | `/admin/devices/{id}/config` | Admin | Replace the settings pushed to the device (T8.5): `{server_profile?: {primary, fallback?}, scan_input?: "wedge"\|"camera", scan_suffix?: "enter"\|"tab", warehouse_map?: bool}` (`warehouse_map`: T13.8). A key left out or null is not pushed; `{}` clears all. Addresses are `http(s)://host[:port]` without a path; `camera` and unknown keys are 422. 404 unknown. Returns the device |
| POST | `/admin/devices/{id}/approve` | Admin | `pending` → `active` (T8.1). Idempotent on `active`; 409 `Device is revoked`; 404 unknown. Returns the device |
| PATCH | `/admin/devices/{id}` | Admin | Rename `{label}` (at most 40, trimmed; empty or null clears it) (T8.6). 404 unknown. Returns the device |
| POST | `/admin/devices/{id}/logout` | Admin | "Log out this device" (T8.4a): ends every session on it (sockets close), drops a waiting switch; the workers' other devices stay. 409 revoked, 404 unknown. `{message}` |
| POST | `/admin/devices/{id}/assign` | Admin | Switch the worker `{username, mode: direct\|preselect}` (default `direct`). Ends the device's sessions; the device collects it on its next state poll within 10 min. `direct` needs `active` (409 "Device is not approved"); 409 revoked; 404 unknown device or not a client account; 503 Redis down (nothing changed). A new one replaces the old. Returns the device |
| DELETE | `/admin/devices/{id}/assign` | Admin | Cancel a waiting switch; idempotent. 503 Redis down. Returns the device |
| POST | `/admin/devices/{id}/revoke` | Admin | `pending`/`active` → `revoked`, final. Ends every session on that device and closes its sockets (the workers' other devices stay logged in); the device can no longer register, ask for or collect a login. Idempotent on `revoked`; 404 unknown. Returns the device |
| GET | `/admin/order-issues` | Admin | What needs attention (T18.8) → `{issues: [{source, order_sn, reason, detail, first_seen, last_seen, platform, stored}], unmapped: [{order_sn, platform, listing_id, sku, name, quantity}], warnings: [{code, days, since}]}`. Order and listing ids are strings. `unknown_platform` issues and `warnings` only for `marketplace.alerts` (devs) |
| GET | `/admin/stock/unrecorded` | Admin | Parts to record (T13.2): `?days=` 7–365 (default 90) → `{days, sold, located, unrecorded: [{sku, item_name, lines, unlocated_qty}]}`. `sold` = parts the orders with `ship_by` in the window need, resolved like the order payload (marketplace BOM, else the line's SKU, then the standard BOM to parts); `located` = those with stock > 0 at a location; `unrecorded` = the others, most order lines first |
| GET | `/admin/login-requests` | Admin | Pending login requests, oldest first: `id`, `username`, `match_code`, device, IP, `created_at`, `expires_at` |
| POST | `/admin/login-requests/{id}/approve`, `/deny` | Admin | Decide. 404 expired or cancelled, 409 already decided |
| PUT | `/admin/users/{username}/language` | Admin | Set a client account's language `{language: "id" \| "en"}` → the user `{username, scope, language}`; applies at that worker's next session start; 404 `worker_not_found` for unknown or admin accounts |
| GET | `/admin/dev/accounts` | Dev (`admins.manage`) | Console accounts (admins and devs) by name: `[{username, scope, language}]` |
| POST | `/admin/dev/accounts` | Dev (`admins.manage`) | Create an **admin** `{username, password}` (password ≥ 12) → 201 the account; 409 `username_taken`, 422 `invalid_username` / `password_too_short`. Audited |
| POST | `/admin/dev/accounts/{username}/password` | Dev (`admins.manage`) | New password for an admin `{password}` → 204, its sessions end; 404 `account_not_found` for a dev or worker. Audited |
| DELETE | `/admin/dev/accounts/{username}` | Dev (`admins.manage`) | Remove an admin → 204; 409 `account_seeded` (`ADMIN_USERNAME`), `account_is_you`; 404 `account_not_found`. Audited |
| POST | `/admin/imports` | Admin, dev (`warehouse.import`, DQ19) | Multipart `file` (`.xlsx`, ≤ 20 MB), `target` (`items`, `stocks`, `bom`, `bom_marketplace`, `all`), `mode` (`update` default, `seed`) → the dry-run `ImportReport` `{import_id, target, mode, applied: false, confirm_required, sheets, tables: {"warehouse.<table>": {read, skipped, inserted, updated, deleted}}, errors, warnings}` (issues: `{code, part, count, values}`; codes in the OpenAPI schema). `import_id` is null when there are errors; the file is kept an hour. 400 `import_bad_file`, 413 `import_too_large`, 409 `import_busy`. Audited (`warehouse.import.dry_run`) (T11.6, P-53) |
| POST | `/admin/imports/{import_id}/apply` | Admin, dev (`warehouse.import`) | `{confirm?}` → applies that upload's file, target and mode in one transaction after the checks run again; returns the report (`applied: true`). 400 `import_confirm_required` (`target`) for a seed outside development without `confirm` = the target; 404 `import_not_found`; 409 `import_busy`. Audited (`warehouse.import`) |
| GET | `/admin/items/{sku}` | Admin, dev (`warehouse.import`) | The item's label fields → `ItemDetail` `{sku, desc_label, item_name, uom, category, qty_per_pack, qty_per_box, whole_uom, whole_deno, label_note, location, console_fields}` (exact SKU, case ignored). 404 `item_not_found` (T22.4) |
| PATCH | `/admin/items/{sku}` | Admin, dev (`warehouse.import`) | `ItemEdit` with any of the eight fields or `label_note` (null clears; text trimmed) → `ItemDetail`. The eight fields, when sent, become owned by the console: the import keeps them (`console_owned_kept`). Audited `item.edit` (before, after). 404 `item_not_found`; 422 on another field or a bad number |
| DELETE | `/admin/items/{sku}/console-fields/{field}` | Admin, dev (`warehouse.import`) | Hands `field` back to the import (the value stays until the next import) → `ItemDetail`. Idempotent; audited `item.console_field.release` when it was owned. 404 `item_not_found` |
| GET | `/admin/labels/config` | Admin, dev (`labels.print`, LABEL_PRINTING_DELTA D12) | Label types (payload and presets), layouts, stocks, the fields per kind and `printing` (`off`, `dry_run`, `cups`) (T22.3) |
| GET | `/admin/labels/locations` | Admin, dev (`labels.print`) | `[{location, cluster, skus}]`: every stored location, the cluster label when the warehouse layout maps it, and the map's locations without stock (`skus` 0) |
| POST | `/admin/labels/preview` | Admin, dev (`labels.print`) | `LabelJob` `{kind, layout, payload?, items: [{sku, count, values}] or locations: [{location, count, values}], layout_override?, stock_override?}` → `{rows: [SVG], row_w, label_w, label_h, columns, column_gap, left_offset, labels, results: [{subject, warnings, errors, saved_note}], payload, ok}`. `payload`: a preset name (`access`) or a format (`{sku}`). Overrides apply to this request only; an edited stock keeps its id. 400 `labels_bad_request` |
| POST | `/admin/labels/render` | Admin, dev (`labels.print`) | `LabelJob` + `format` (`pdf`, `zpl`) → the file as an attachment. 400 `labels_bad_request`, 422 `labels_invalid` |
| POST | `/admin/labels/print` | Admin, dev (`labels.print`) | `LabelJob` + `copies` (1–50) → `{mode, job_id, labels}`: ZPL to the layout stock's configured queue (an edited stock's queue is ignored), or a file in dry run. Logged `labels.print`. 400 `labels_bad_request`, 409 `printing_off`, 422 `labels_invalid`, 502 `print_failed` |
| GET | `/admin/labels/queues` | Admin, dev (`labels.print`) | `[{stock, queue, state, detail}]`, `state` `idle`, `printing`, `disabled` or `unknown` (`lpstat`; unknown unless `LABEL_PRINT=cups`). `stock` is `map` for the A4 map's printer |
| GET | `/admin/labels/map` | Admin, dev (`labels.print`) | The A4 warehouse map as a PDF (page 1 left wall, page 2 right wall). 404 `map_missing` |
| POST | `/admin/labels/map/print` | Admin, dev (`labels.print`) | `{wall: left, right or both, copies (1–20)}` → `{mode, job_id, pages}`: the map on the Epson (`epson` queue), or a file in dry run. Logged `labels.map.print`. 404 `map_missing`, 409 `printing_off`, 502 `print_failed` |
| GET | `/admin/dev/logs?level=&logger=&q=&request_id=&before=&limit=` | Dev (`logs.read`) | The backend log, newest first: `{entries, next}`; each entry is the line's JSON, masked (P-54), plus `cursor`; a non-JSON line comes as `{message, level, raw: true}`. `level` = minimum (`DEBUG`…`CRITICAL`), `logger` = name prefix, `q` = text, `before` = the previous `next` (`<inode>:<offset>`, survives a rotation), `limit` 1–500 (default 200). Read-only (T11.5) |
| GET | `/admin/dev/audit?before=&limit=` | Dev (`audit.read`) | Audit log, newest first (`limit` 1–200, default 50; `before` = smallest `id` seen): `[{id, at, actor, action, target, inputs, ok, result}]` |
| GET | `/admin/me` | Admin | Your own account: `{username, scope, language, permissions}`; `permissions` lists what the role may do (`console`, `shopee.ip`, `shopee.credentials`, sorted, T11.2). The console shows pages by these, never by role name |
| PUT | `/admin/me/language` | Admin | Set your own language (the console account menu), same body and response |
| POST | `/admin/users/{username}/logout` | Admin | "Log out everywhere": revoke every session of a client account, close its sockets; the password is unchanged; 404 for unknown or admin accounts |
| GET | `/admin/history/outbound` | Admin | Closed scans, newest first, paged like order history (`limit`/`offset`, `X-Total-Count`). Optional filters (since 2026-11-24): `closed_from`/`closed_to` (close time, inclusive; ISO 8601, UTC without an offset), `day_from`/`day_to` (business days by scan time, `YYYY-MM-DD`), `q` (label, worker or tag, case-insensitive) |
| GET | `/admin/history/orders` | Admin | History orders (since 2.1.0): every order a close completed and every order that left (`SHIPPED`, `TO_CONFIRM_RECEIVE`, `COMPLETED`, `TO_RETURN`), closed or not (`done`), newest first by close time, else ship-by time. `?limit=` (1–2000, default 500) and `&offset=`; the `X-Total-Count` header gives the total. Same optional filters, `closed_from`/`closed_to` on `done_at`; `q` matches SN, worker, tracking number, pickup code, courier or buyer name (buyer names only within the retention window); `platform` (T18.9) keeps one marketplace's orders (`shopee`, `tokopedia`, `tiktok_shop`) |
| POST | `/admin/orders/sync` | Admin | The console's *Sync orders* (T19.1): TikTok Shop / Tokopedia sync (30 s guard), then Shopee with `refresh` → `{shopee: ok\|failed, shopee_error, tiktok: ok\|shadow\|recent\|running\|off\|failed, orders}`. A Shopee failure is `shopee: failed` with `shopee_fetch_failed` or `shopee_reauth_required`, not an error status. No old `/shopee/` name |
| POST | `/admin/orders/{order_sn}/release` | Admin | Release a claimed order (T12.4) → `{order_sn, owner_user: null, previous_owner}`. 409 `order_has_picks` while it has picks (reassign instead), `order_completed`; 404 `order_not_found`. Audit `order.release` |
| POST | `/admin/orders/{order_sn}/reassign` | Admin | `{username}`: give the order and every pick made for it to that worker (T12.4) → `{order_sn, owner_user, previous_owner}`. Stock unchanged. 404 `order_not_found`, `worker_not_found`; 409 `order_completed`. Audit `order.reassign` |
| GET | `/admin/history/days` | Admin | One row per business day (`BUSINESS_UTC_OFFSET`), newest first: `{day, outbound, orders_done, orders_unscanned, tags}`. A closed scan counts on the day it was **made**; `orders_done` counts the day's History orders (an order with no scan on its close day, else its ship-by day), `orders_unscanned` (2.1.0) those with no scan. `limit` 1–500 (default 50), `offset`, `day_from`/`day_to`, `q` (only days holding a matching scan or order, with their full counts); `X-Total-Count`. Replaces `/admin/history/closes` (V2_ORDERS_DELTA C2) |
| GET | `/admin/history/days/{day}` | Admin | `{day, orders, scans}`: all of one day, unpaged |
| GET | `/admin/orders/{order_sn}/picks` | Admin | Every pick of one order, ongoing or done, by SKU, shaped like the `pick_item_entries_update` frame; 404 `order_not_found` (2.1.0) |
| GET | `/admin/lookup?label=` | Admin | Where an exact label is (V2_ORDERS_DELTA Q49): `{label, orders, scans}`, the orders whose SN or a tracking number is the label (ongoing or done; `done_at` is its close), its scans, open or closed, newest first, and `day` (the History day it left on, or null). Exact after trimming |
| GET | `/admin/tasks` | Admin | Tasks, oldest first. Filters `assigned_to`, `type` (`count`/`pick`), `status` (repeatable). Without `status`: open and blocked, plus those closed in the last 7 days (what `tasks_update` carries) |
| POST | `/admin/tasks/count` | Admin | `{sku, assigned_to, location?, note?}`: a blind count of one item. `location` (the bin) required in `multi` mode, refused (400) in `single` mode. 404 unknown item or worker |
| POST | `/admin/tasks/pick` | Admin | `{lines: [{sku, qty}], assigned_to, reference?, note?}`: a manual picking task; bundles expand by the standard BOM, stored with the task. 404 unknown item or worker |
| GET | `/admin/tasks/{id}` | Admin | The task plus `stock_log` (every row it caused) and, for a done count, `recorded_before` and `difference` (counted − recorded) |
| POST | `/admin/tasks/{id}/cancel` | Admin | `{return_stock: true}` (default) returns picked stock; `false` keeps it deducted. Open or blocked only (409) |
| POST | `/admin/tasks/{id}/reassign` | Admin | `{assigned_to}`: open or blocked → open for that worker; picks move with the task |
| POST | `/admin/tasks/{id}/close` | Admin | Close a **blocked** pick task as done with what was picked (409 otherwise) |
| GET | `/admin/order-tasks` | Admin | Claimed active orders not yet *Picked*, per worker (`?assigned_to=`): `{order_sn, owner_user, ship_by, status, state, done_skus, required_skus}`; read-only, derived |
| GET | `/admin/export/scans` | Admin | CSV of every outbound scan (open and closed), newest first |
| GET | `/admin/export/stocks` | Admin | Inventory CSV: `ID, SKU, Item Name, Stock, Location, Location Label`; the label comes from the warehouse layout (empty without one, T13.7) |
| DELETE | `/admin/clear/outbound-items` | Admin | Permanently clear scan records |
| GET | `/admin/bom/headers` | Admin | Standard and marketplace BOM roots |
| GET | `/admin/bom/tree` | Admin | Resolve one BOM: exactly one of `sku` / `shopee_id`; `qty` ≥ 1 (422 otherwise) |
| POST | `/admin/shopee-config/unlock` | Dev (`shopee.credentials`, admin until T11.4) | Create 2-minute config session |
| GET/POST | `/admin/shopee-config` | Dev + `X-Config-Token` header | Read/update Shopee tokens (the token was a `?token=` query parameter before v0.5); a save is audited (`shopee.tokens.save`) |
| POST | `/admin/shopee-config/exchange` | Dev + `X-Config-Token` header | Exchange the one-time `code` from Shopee's authorization redirect `{code, shop_id?}` (default `SHOP_ID`) for the first token pair, stored like a save; the tokens are never returned. 400 `shopee_code_rejected` (`error`), 502 `shopee_unreachable`, 503 `shopee_not_configured`. Audited (`shopee.code_exchange`, never the code) (T11.4) |
| GET | `/admin/shopee-connection` | Dev | Shopee connection: `{configured, connected, reauth_required, shop_id, shop_name, shop_region, authorization_days_left, refresh_days_left, access_days_left}`. Shop and authorization from GetShopInfo (cached 6 h, read-only: never refreshes a token); the tokens' time left from when the server got them (null for tokens saved by hand). Never a token, no unlock (Dev → Marketplaces) |
| GET | `/admin/tiktok-connection` | Dev | TikTok Shop / Tokopedia connection: `{configured, service_id_set, connected, shop_id, shop_name, shop_region, access_days_left, authorization_days_left}`; never a token, no unlock (Dev → Marketplaces) |
| POST | `/admin/tiktok-connection/auth-link` | Dev + `X-Config-Token` header | The seller authorization link `{url, expires_in}` with a one-time `state`, kept 30 minutes for this account. 409 `tiktok_service_id_missing`, 503 `tiktok_not_configured` |
| POST | `/admin/tiktok-connection/connect` | Dev + `X-Config-Token` header | `{address}` (the whole redirect address) or `{code, state}`, `shop_id?`, `dev_shop?`: checks `state` (once, this account's, unless `dev_shop`), exchanges the code, stores the shop like `scripts.tiktok_connect`; answers the connection. 400 `tiktok_code_missing`, `tiktok_state_mismatch`, `tiktok_connect_failed` (`reason`), 503 `tiktok_not_configured`. Audited (`tiktok.connect`, never the code) |
| GET | `/admin/dev/shopee/auth-link?redirect=` | Dev (`shopee.credentials`) | Signed `/api/v2/shop/auth_partner` URL; Shopee sends the owner back to `redirect` (`http(s)://…`) with `code` and `shop_id`. 503 `shopee_not_configured` |
| POST | `/admin/shopee-config/lock` | Dev + `X-Config-Token` header | End config session |
| GET | `/admin/shopee-config/ip` | Admin (no unlock) | The server IP as Shopee last saw it: `{ip, undeclared_since, last_seen_at}` (all null until Shopee first refused an IP). `undeclared_since` is set while Shopee answers `source_ip_undeclared` and cleared by the next answer with any other result (T11.1). Live: WS `shopee_ip_update` |
| POST | `/outbound/close` | Admin | Close scans and complete orders |
| GET | `/items/find` | User | Search SKU, name, or barcode (uses barcode resolution pipeline) |
| POST | `/shopee/reset-cache-state` | Admin | Reset sync circuit/cache |

These and `/admin/*` are all the root holds: what the console calls (IMPLEMENTATION_PLAN
P-299). The operator API is under `/v2` (below); its old root copies (contract v1: `/auth/login`,
`/auth/register`, `/orders`, `/outbound`, `/stocks`, `/pick-items`, JWKS) were removed in 2.0.0
and answer 404.

Request and response fields, examples, constraints, and error responses are kept
in OpenAPI so generated clients do not need to duplicate this table.

**Old names, removed in 2.1.0 (T21.5).** The `/v2/shopee/orders…`, `/admin/shopee/orders…` and
`/admin/history/shopee/orders` paths (T18.3), the command `get_shopee_orders` and the duplicate
`shopee_orders_update` frame are gone; the old paths answer 404. Every scanner runs 3.0.0 or
later, which uses only the new names.

## Internal API for sister services (`/internal`, step 24)

Served **only** by the internal app (`src/internal_app.py`, container `oc-internal`, port 8001)
on the `sister-internal` Docker network. The main app answers 404 for `/internal/*`, so the
tunnel and the LAN port can't reach it (UNIFIED_LOGIN_SPEC F1). No docs or OpenAPI are served
there. Callers authenticate with a service key (`scripts.create_service_key`, OPERATIONS
"Sister services (routers)"):

```http
Authorization: Bearer ocs_<id>.<secret>
```

| Method | Path | Scope | Purpose |
| --- | --- | --- | --- |
| POST | `/internal/auth/handoff/redeem` | `auth.handoff.redeem` | `{code}` → `{sub, sid, lang, routers_role: "admin"\|"view"}`. Takes the code once. Re-checks at redeem time that the code was made for this key's audience, that the session is live and that the user still has a routers permission; any failure is 400 `invalid_code`. 30 failures a minute per key → 429 |
| POST | `/internal/auth/introspect` | `auth.introspect` | `{sid, sub}` → `{active: true, routers_role}` while the session is live and unexpired and the user has a routers permission; `{active: false, routers_role: null}` for every other case (never 404 or 403). Read only: it doesn't update `last_seen_at`. Routers caches the answer for at most 60 s |
| GET | `/healthz` | none | `{status: "ok"}` (the container's healthcheck) |

Every service-key refusal is 401 `invalid_service_key`; ten in a minute from one address → 429
for five minutes; Redis down → 503 `service_auth_unavailable`. Reserved, not built:
`GET /internal/routes?date=` (scope `routes.read`, with the routes tab; UNIFIED_LOGIN_DELTA U7).

## Operator-client contract v2 (`/v2`)

The operator app's API (KNOWN_LIMITATIONS #8: it only grows). Some operations share their handler
with a root route the console uses (identical request, response and error behaviour):

| v2 path | Purpose |
|---|---|
| `POST /v2/auth/login` | Operator login (any account; same 429 throttle as `/auth/admin`) |
| `POST /v2/auth/refresh`, `/v2/auth/logout`, `/v2/auth/ws-token` | As `/auth/...` |
| `POST /v2/outbound` | Record an outbound scan (a duplicate open scan of the caller: 409); 403 for admins |
| `GET /v2/orders` | Synchronize active orders; returns all for admins, only the caller's claimed orders for operators. `refresh=true` also runs the TikTok Shop sync first when it is on (skipped within 30 s of a run; its failure never fails the request) |
| `POST /v2/orders/acquire` | Atomically claim an order. An order the database lacks is fetched from Shopee by its number first (T12.1). 404 if neither has it, or Shopee couldn't be asked; 409 if another operator owns it or it is already completed; 403 for admins |
| `GET /v2/items/find` | As `GET /items/find` |
| `POST /v2/stocks/update` | Set/add/transfer inventory |
| `GET /v2/meta` | As `GET /meta` |

v2 only (V2_PICKING_DELTA; admins get 403):

| Endpoint | Purpose |
|---|---|
| `POST /v2/orders/{order_sn}/picks` `{sku, qty}` | Pick into a claimed order → `{order_sn, sku, qty, item_name}` with the resolved SKU and the line's total. 404 unknown item or order; 409 completed, not active on Shopee, or not enough stock (`STOCK_STRICT`) |
| `POST /v2/orders/{order_sn}/picks/unassign` `{sku, qty}` | Take a quantity off the order and return it to stock. 404 not picked; 409 completed, or more than is picked |
| `POST /v2/orders/{order_sn}/takeover` | Take the order, and every pick already made for it, from whoever holds it (T12.4; the app confirms first) → `{order_sn, owner_user, previous_owner}`. Unclaimed: claimed; already yours: nothing changes. Stock unchanged; audit `order.take_over`; the previous holder, the caller and admins get `orders_update` and `pick_item_entries_update`. 403 admin; 404 `order_not_found`; 409 `order_completed` |

Items (v2 only; workers and admins, like `/v2/items/find`):

| Endpoint | Purpose |
|---|---|
| `GET /v2/items/{sku}/parts` | What the item is made of (T13.3): its standard BOM down to parts, as an order line by that SKU → `{sku, assembled, parts: [{sku, item_name, quantity}]}`, quantities per one item, a part reached twice summed. A plain item (no BOM, or a BOM without details) → `assembled: false, parts: []`. The SKU must match exactly (no barcode lookup). 404 `item_not_found` |

Warehouse map (T13.6; workers and admins):

| Endpoint | Purpose |
|---|---|
| `GET /v2/layout` | The warehouse layout, schema v2 (`backend/src/domain/layout_data.py`, `tools/warehouse-layout/README.md`): `{version: 2, locationRule, floors: [{index, name, grid: {colX, rowY}, outlines: {below, right}, regions: [{id, kind, name, labelAt, cells, locations?, label?}]}], connectors}`; `kind` is `cluster`, `stairs`, `lift`, `wc` or `floor`; clusters carry `locations` and `label` (empty and null for an unnamed one). **Not version-gated** (the console reads it). `ETag`; `If-None-Match` → 304. 404 `layout_missing`; 503 `layout_invalid` |
| `POST /v2/events` `{name, props?}` | One trial event of the map (S6), logged as a `client_event` line with the user and session; nothing stored → `{recorded: true}`. `name`: `finder_tray_opened`, `map_floor_switched`, `cluster_tapped`, `full_map_opened`, `record_location_tapped`, `bin_lookup`; `props`: at most 8, plain values, strings ≤ 100. 422 otherwise |

Tasks (T9.2; only the assigned worker, admins get 403; 404 when the task is not the caller's):

| Endpoint | Purpose |
|---|---|
| `GET /v2/tasks` | `{tasks, order_tasks}`: the caller's open and blocked tasks (oldest first) and claimed orders not yet *Picked* |
| `POST /v2/tasks/{id}/count` `{sku, qty, location?}` | Record a blind count: `set` the quantity, task done. 409 wrong item, wrong location (`multi`: the task's bin, required; `single`: where the item is; compared after trim and upper-case), or not open |
| `POST /v2/tasks/{id}/picks` `{sku, qty}` | Pick into the task → `{task_id, sku, qty, required, item_name, status}`; `status` is `done` once every line is exact. 404 unknown item; 409 not on the task, not open, or strict stock |
| `POST /v2/tasks/{id}/picks/unassign` `{sku, qty}` | Return a picked quantity to stock (same response). 409 more than is picked |
| `POST /v2/tasks/{id}/block` `{reason}` | Can't finish: open → blocked |

The worker's own settings (T10.7; any logged-in account):

| Endpoint | Purpose |
|---|---|
| `PUT /v2/me/language` `{language: "id" \| "en"}` | Set your own language (Device info) → `{username, scope, language}`. 422 for any other value. `GET /v2/meta` announces it with `features.worker_language: true` |

Not under `/v2`: registration, JWKS (the app does not verify tokens locally), and every
admin operation (the admin API stays at the root).

**Version gate.** Every `/v2` operation except `/v2/meta` (and the update and device-registration
endpoints) requires `X-Client-Version: <versionCode>`:

- missing or not a non-negative integer → **400** `{"detail": "X-Client-Version header required"}`
- below the published `min_supported_version_code` → **426**
  `{"detail": "Client update required", "min_supported_version_code": N}`; the app shows its
  update screen

The minimum comes from the published release metadata (OPERATIONS "Publishing a client
release"); with nothing published there is no minimum.

**Login requests (no token, gated, signed by the device key).**
`POST /v2/auth/login-requests` `{username, public_key, nonce, signature}` →
`{id, match_code, expires_in}`; 403 device not registered or revoked, 429 limits.
`POST …/{id}/poll` `{nonce, signature}` → `{status, tokens}` with `pending`, `approved` (tokens,
once), `denied` or `expired`. `POST …/{id}/cancel` is idempotent. 400 bad signature or reused
nonce, 503 Redis down. Signed string: SYSTEM_REFERENCE §5.

**Device registration (operator token, not gated).** `POST /v2/device/register`
`{public_key, model, android_version, app_version_code, signature, needs_token?}` → the device
`{id, status, label, model, android_version, app_version_code, current_username, enrolled_at,
last_seen_at, device_token, config_version}`. `public_key` is the base64 DER SubjectPublicKeyInfo of the app's Android
Keystore EC P-256 key; `signature` is the base64 DER ECDSA/SHA-256 signature over the UTF-8
`sid` claim of the access token used for the call. New devices are `pending`; calling it again
is idempotent (call it after every login). **400** bad key or signature, **403** device revoked
(the calling session is revoked too, T8.1: log out locally). `needs_token: true` (T8.2): the app
holds no update token; an `active` device then gets a new one in `device_token` (replacing any
earlier one; otherwise `null`). Keep it encrypted; the server keeps only its hash.
It binds the session to the device; from then on every gated `/v2` request updates the
device's `last_seen_at` and `app_version_code` (from `X-Client-Version`).

**Device state (no token, gated, signed by the device key; T8.4a).** `POST /v2/device/state`
`{device_id, nonce, signature, needs_token?}` → `{assignment, logout_reason, device_token,
config_version, commands}` (`needs_token` and `device_token` as on register, T8.2;
`config_version` as below; `commands` `[{id, kind}]` waiting for the device, T8.4b).

**Device enrollment (no user token, gated; T8.3).** `POST /v2/device/enroll` `{code, public_key,
model, android_version, app_version_code, signature}`; `code` from the console's QR (the part
after the last `:` of `oc-enroll:1:<address>:<code>`, sent to `<address>`) or typed (case, dashes
and I/L/O look-alikes don't matter); `signature` over `oc-device:enroll:<code>` (the code as
sent). Consumes the code and makes the device `active` (new, or `pending` before; `active` stays
and gets a new token) → `{device, device_token, config}`: keep the token as from register, apply
the config as from `GET /v2/device/config`. No session is bound: log in as usual afterwards.
**403** `device_revoked` (the code stays usable); **404** `enrollment_code_invalid`; **429**
`too_many_enrollments` (10 a minute per address); **503** Redis down.

**Device commands (no user token, gated, signed; T8.4b).** A command (`update_now`: check for an
update now and offer it; `refresh_config`: fetch `GET /v2/device/config` again) arrives as a
`device_command` frame on the device's own v2 sockets (logged in; also right after a socket
connects) and in `commands` of every state poll (login screen), **again until acknowledged**:
skip ids already handled. Report the end with `POST /v2/device/ack` `{device_id, command_id,
result: "done"|"failed", detail?, nonce, signature}`, signed over
`oc-device:ack:<device_id>:<command_id>:<nonce>` (nonce as for the state poll) →
`{acknowledged}` (false: it was gone already). `detail` is short and has no secrets
(`up_to_date`, `installing 9`, `profile_unreachable`). For `update_now`, ack **before** starting
the install (the install replaces the process). **400** bad signature, nonce reused or clock off;
**403** not registered or revoked; **503** Redis down. `nonce` is
`<unix seconds>-<8–48 of [A-Za-z0-9_]>`; `signature` is over
`oc-device:state:<device_id>:<nonce>`. Poll every 5 s on the login screen in the foreground.
`assignment` (once): `{username, mode: "direct", tokens}` (a session bound to this device: use
it like an approved login request) or `{username, mode: "preselect", tokens: null}` (select the
worker, ask for the password). `logout_reason` (once): `{kind: "logout"}` or
`{kind: "switch", username}`. **400** bad signature, reused nonce, or clock more than 5 min off;
**403** device not registered or revoked; **429** more than one poll per 2 s; **503** Redis
down (password login still works).

**Device config (no user token, gated; T8.5).** `GET /v2/device/config` with `X-Device-Token`
(always required, whatever the update setting) → `{version, label, server_profile, scan_input,
scan_suffix, warehouse_map}`. A null key is not pushed: keep the app's own value. `server_profile` is
`{primary, fallback, access_client_id, access_client_secret}`, the service token from the
server's settings (null when it has none: keep the typed one). Apply a profile only after one of
its addresses answers `GET /v2/meta`; never log out for it. `register` and `state` answers carry
`config_version`: fetch when it differs from the applied `version`. `scan_input` is `wedge` or
`camera` (step 23, app 3.2.0+); an app that doesn't know a value treats the key as not pushed.
A key added after T8.5
(`warehouse_map`) joins the version's hash only once set, so adding it moved no device's version. **401**
`device_token_required` (no valid token: ask for a new one with `needs_token`).

**Client updates (no login, not gated).** Send `X-Device-Token: <update token>` when the device
has one (T8.2). While the server's `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN` is off (the default)
both routes are public and a missing or wrong token is ignored; once it is on, a request without
the token of an `active` device gets **401** `device_token_required`. `GET /v2/client/latest` →
`{version_code, version_name, apk_url, sha256, size_bytes, min_supported_version_code, notes,
published_at}` (404 while nothing is published); `GET /v2/client/apk/{version_code}` → the APK
(`application/vnd.android.package-archive`, 404 if unknown). `apk_url` is a path; resolve it
against the server address in use. Verify `sha256` before installing.

## Datetimes

Every datetime in HTTP responses and WebSocket frames is a UTC instant with a `Z` suffix, for
example `2026-11-20T21:05:00.123456Z`. Dart's `DateTime.parse` reads it as UTC, and `.toLocal()`
then shows the device's local time. Before v0.5 the values were naive and implicitly UTC. Both
forms parse, so the change is client-safe. In practice, the operator's outbound scan times and
the admin's order times now show in local time instead of UTC.

## Order payload

`GET /orders`, `/admin/history/orders` and the `orders_update` frame
share one shape:

- `item_list` holds the order's sold items expanded through marketplace and standard BOMs into
  warehouse components, summed per component and location.
- `info` holds **one entry per package**, ordered by creation. A split order (`split_up: true`)
  has several. Before v0.5 only one arbitrary package was shown.
- `split_up`, `shipping_carrier` and `done_at` are filled from the stored order. Before v0.5
  they were always `null`. These are additive changes within contract v1.

## Request size limits

Request bodies are bounded to stop abusive input; anything larger returns `422`.

| Field | Limit |
|---|---|
| `content` (`POST /v2/outbound`), `sku` (pick, unassign, stock update) | 1024 characters |
| `order_sn` (pick, unassign) | 64 characters |
| `location`, `move_to` (stock update) | 128 characters |
| `tags` (`POST /v2/outbound`) | 16 items × 64 characters |
| `POST /outbound/close` body (admin) | 10,000 items × 1024 characters |

They date from contract v1 (T2.14) and sit far above real scanner payloads.

## Errors

Validation failures use FastAPI's `422` response. Authentication failures use
`401`; insufficient scope uses `403`; missing resources use `404`; ownership or
duplicate conflicts use `409`. Shopee synchronization (`GET /v2/orders`) uses
`502` when Shopee fails or returns an incomplete answer, and `503` while the Shopee
token circuit is open (re-authorization needed). Before v0.5 these were `400`/`500`. The
operator client only checks for `200`, so the change is client-safe. A failed sync is never
marked complete: the next request retries, and order details that did arrive are kept.
Domain errors have one stable envelope:

```json
{"detail": "Human-readable explanation"}
```

### Error codes

On `/v2/…`, `/admin/…`, the internal API `/internal/…` (step 24), the console login
`POST /auth/admin` and `/auth/handoff`, an error the operator or admin
can see also carries a stable `code`, and `params` for the values its message names
(T10.3, V2_LOCALIZATION_DELTA LQ4, P-38). The apps show their own text for a code they know
and fall back to `detail`, which stays English and unchanged. The console's other root routes
don't carry them. OpenAPI documents the body as `ErrorBody`.

```json
{"detail": "Only 1 of A01_001 picked, 3 requested", "code": "pick_quantity_exceeded",
 "params": {"sku": "A01_001", "picked": "1", "requested": "3"}}
```

Both fields are optional: an error without a code is still valid, and `params` is left out when
there is nothing to fill in. Param values are always strings, numbers included. Codes are snake_case and are never reused for another meaning; a
new user-facing error gets a new code here. `422` validation errors keep FastAPI's shape.

| Code | Status | Params | Meaning |
|------|--------|--------|---------|
| `client_version_required` | 400 | | `X-Client-Version` missing or malformed |
| `client_update_required` | 426 | | App too old (body also has `min_supported_version_code`) |
| `invalid_credentials` | 401 | | Wrong username or password |
| `too_many_attempts` | 429 | | Too many failed logins, or failed service-key attempts from one address (`Retry-After`) |
| `invalid_service_key` | 401 | | Internal API: the service key is missing, malformed, unknown, revoked or lacks the scope (one answer for all, T24.1) |
| `service_auth_unavailable` | 503 | | Internal API: Redis is down, so service keys are refused (fails closed, T24.1) |
| `routers_not_allowed` | 403 | | `POST /auth/handoff`: the account has no routers permission (T24.2) |
| `handoff_rate_limited` | 429 | | `POST /auth/handoff`: more than 5 codes a minute (`Retry-After`) |
| `handoff_unavailable` | 503 | | `POST /auth/handoff`: routers isn't configured, or Redis is down |
| `invalid_code` | 400 | | Internal API redeem: the code is unknown, used, expired, for another audience, or its session or permission has gone (one answer for all, T24.3) |
| `account_not_allowed` | 403 | | The account may not use this operation |
| `admin_cannot_work_orders` | 403 | | Admin accounts cannot claim, pick or ship orders |
| `ws_ticket_unavailable` | 503 | | Live-update ticket service down |
| `order_not_found` | 404 | | Order not in the database, and Shopee doesn't have it as an open order (or couldn't be asked) |
| `order_not_claimed` | 404 | | Order missing or claimed by someone else (picks) |
| `order_claimed_by_other` | 409 | `owner` | Order already assigned to another operator; `owner` is the holder's username (T12.3) |
| `order_completed` | 409 | | Order already completed |
| `order_picking_closed` | 409 | `status` | Order is no longer open on the marketplace |
| `item_not_found` | 404 | `sku` | No item with that SKU or barcode |
| `layout_missing` | 404 | | No warehouse layout installed on the server (T13.6) |
| `layout_invalid` | 503 | | The warehouse layout files break a rule; the server log says which (T13.6) |
| `nothing_picked` | 404 | `sku` | Nothing of the SKU picked here to unassign |
| `pick_quantity_exceeded` | 409 | `sku`, `picked`, `requested` | Unassign larger than what was picked |
| `pick_entry_not_found` | 404 | | Pick entry missing or not yours |
| `invalid_quantity` | 400 | | Quantity not allowed |
| `not_enough_stock` | 409 | `sku`, `available`, `requested` | Strict stock: pick larger than the stock |
| `duplicate_scan` | 409 | | Shipping label already scanned |
| `negative_stock` | 400 | | Stock quantity cannot be negative |
| `invalid_mode` | 400 | | Unknown stock update mode |
| `source_location_empty` | 400 | | Move: nothing at the source location |
| `insufficient_stock_at_source` | 400 | | Move: less at the source than requested |
| `task_not_found` | 404 | | Task missing or not assigned to you |
| `task_wrong_type` | 409 | `type` | Operation does not fit the task type |
| `task_not_open` | 409 | `status` | Task is no longer open |
| `task_close_pick_only` | 409 | | Only a pick task can be closed as picked |
| `task_close_blocked_only` | 409 | `status` | Only a blocked task can be closed |
| `task_wrong_item` | 409 | `sku` | Count: scanned another item than the task's |
| `task_wrong_location` | 409 | `sku`, `location` | Count: the item is at another location |
| `task_wrong_bin` | 409 | `location` | Count: scanned another bin than the task's |
| `sku_not_on_task` | 409 | `sku` | Pick: the item is not on this task |
| `reason_required` | 400 | | Blocking a task needs a reason |
| `worker_not_found` | 404 | `username` (tasks, order reassign) | No such worker account |
| `order_has_picks` | 409 | `count` | Release refused: the order has picks; reassign it instead (T12.4) |
| `count_location_not_allowed` | 400 | | Admin: single mode counts take no location |
| `count_location_required` | 400 | | Admin: multi mode counts need a location |
| `pick_task_empty` | 400 | | Admin: a pick task needs a line |
| `quantity_not_positive` | 400 | | Admin: quantities must be positive |
| `pick_task_expands_to_nothing` | 400 | | Admin: the lines expand to nothing to pick |
| `login_requests_unavailable` | 503 | | Login requests service down |
| `too_many_login_requests` | 429 | | Too many login requests from this device |
| `login_request_not_found` | 404 | | Login request missing or expired |
| `login_request_decided` | 409 | | Login request already approved or denied |
| `device_not_registered` | 403 | | Device unknown to the server |
| `device_revoked` | 403 | | Device revoked by the admin |
| `nonce_used` | 400 | | Signed request replayed |
| `clock_off` | 400 | | Device clock too far from the server's |
| `device_token_required` | 401 | | Update endpoints: no valid `X-Device-Token` while the server requires one (T8.2) |
| `enrollment_not_configured` | 409 | | Admin: `DEVICE_ENROLL_ADDRESS` is not set, so no enrollment codes (T8.3) |
| `enrollment_code_invalid` | 404 | | Enrollment code unknown, used or expired (T8.3) |
| `too_many_enrollments` | 429 | | More than 10 enrollment tries a minute from this address (T8.3) |
| `invalid_username` | 422 | | Dev: a console username may only use letters, digits and `_` (1–64) |
| `password_too_short` | 422 | `min` | Dev: console passwords need at least `min` (12) characters |
| `username_taken` | 409 | | Dev: the username already exists |
| `account_not_found` | 404 | | Dev: no admin account by that name (devs and workers are never targets) |
| `account_seeded` | 409 | | Dev: the seeded admin (`ADMIN_USERNAME`) can be reset, not removed |
| `account_is_you` | 409 | | Dev: you can't remove your own account |
| `shopee_code_rejected` | 400 | `error` | Dev: Shopee refused the authorization code (expired, used, or another shop) |
| `tiktok_not_configured` | 503 | | Dev: `TIKTOK_APP_KEY` or the app secret is not set |
| `tiktok_service_id_missing` | 409 | | Dev: `TIKTOK_SERVICE_ID` is empty, so there is no authorization link |
| `tiktok_code_missing` | 400 | | Dev: the pasted address has no `code` |
| `tiktok_state_mismatch` | 400 | | Dev: the address is not from this account's current link (used, older than 30 minutes, or someone else's) |
| `tiktok_connect_failed` | 400 | `reason` | Dev: TikTok refused the connect (code used or expired, several shops without a shop id, …) |
| `import_bad_file` | 400 | | Dev import: the upload isn't a readable `.xlsx` |
| `import_too_large` | 413 | | Dev import: the file is over 20 MB |
| `import_busy` | 409 | | Dev import: another import (console or CLI) is running |
| `import_not_found` | 404 | | Dev import: no such upload: already applied, older than an hour, or changed on disk |
| `import_confirm_required` | 400 | `target` | Dev import: a seed outside development needs the target's name typed |
| `item_field_not_editable` | 400 | `fields` | Item editing: not one of the eight label fields (T22.4) |
| `labels_bad_request` | 400 | `reason` | Labels: unknown layout, field or payload, a layout or stock edit that doesn't fit, nothing to draw, or more than 1000 labels |
| `labels_invalid` | 422 | `reason` | Labels: an entry has an error (unknown SKU, a value a code can't carry, a code that doesn't fit); render and print refuse |
| `map_missing` | 404 | | Labels: `denah-gudang-a4.pdf` is not in the server's warehouse volume |
| `printing_off` | 409 | | Labels: `LABEL_PRINT` is `off` |
| `print_failed` | 502 | `reason` | Labels: CUPS refused the job or couldn't be reached (the message says which) |
| `shopee_unreachable` | 502 | | Dev: Shopee could not be reached for the code exchange |
| `shopee_not_configured` | 503 | | Dev: `SHOPEE_URL`, `PARTNER_ID`, `PARTNER_KEY` or `SHOP_ID` missing on the server |
| `polling_too_fast` | 429 | | Device state polled too often |
| `device_not_found` | 404 | | Admin: device missing |
| `device_is_revoked` | 409 | | Admin: device is revoked |
| `device_not_approved` | 409 | | Admin: device not approved yet |
| `device_status_conflict` | 409 | `status` | Admin: device is in another state |
| `device_assignments_unavailable` | 503 | | Device assignments service down |
| `shopee_fetch_failed` | 502 | | Shopee did not answer an order list or detail request (sync not marked done) |
| `shopee_reauth_required` | 503 | | Shopee tokens are invalid: update them in Settings |

The statuses are the usual ones; a few codes appear under more than one (for example
`task_not_open` is `409` on the operator routes). Check the code, not the status.

Every HTTP response includes `X-Request-ID`. Send your own safe opaque value in
that header to correlate a client failure with server logs.

## WebSocket protocol

OpenAPI does not describe WebSockets. Request a ticket with `/auth/ws-token`, then
connect to `WS_URL/ws?token=<ticket>` (the console; console accounts only since 2.0.0) or
`/v2/ws` (the operator app, below) before its 30-second expiry. Tickets are deleted on first use.

Commands:

```json
{"command": "get_items"}
{"command": "get_orders"}
{"command": "get_stocks"}
{"command": "get_users"}
```

`get_users` requires admin scope. `get_orders` emits both order and pick
updates. Responses and server broadcasts have this envelope:

```json
{"type": "outbound_update", "data": []}
```

Valid types are `users_update`, `login_requests_update` (admins), `devices_update` (admins), `outbound_update`, `orders_update`,
`pick_item_entries_update`, `stocks_update`, `tasks_update` (admins and v2 sockets only), `shopee_ip_update` (admins, `[{ip, undeclared_since, last_seen_at}]` on a change only), `device_command` (v2 sockets of that device's sessions only, `[{id, kind}]`, T8.4b), and `error`. Clients should ignore
unknown future event types and reconnect with a newly issued ticket.

**Contract v2 socket (`/v2/ws`, since v0.6.0).** Ticket from `POST /v2/auth/ws-token`, then
`WS_URL/v2/ws?token=<ticket>` with the header `X-Client-Version: <versionCode>`. Same commands,
same events, same `data` payloads as v1 (built once per audience for both). Differences:

- Frames are `{"type": ..., "data": [...], "ts": "<UTC send time, ...Z>"}`; parse `type` first.
- Handshake failures are reported **after accept** with a close code: **4400** missing or
  malformed `X-Client-Version`, **4401** ticket missing/used/expired or its session revoked,
  **4426** client below `min_supported_version_code` (show the update screen). A revoked
  session's open socket is closed with **1008**, as for v1.
- `tasks_update` (T9.2) reaches only v2 sockets of the assigned worker (never a v1 socket) and
  admins. `data` is the recipient's task list, the same objects as `GET /v2/tasks` `tasks`
  (admins: as `GET /admin/tasks` without filters). Order-tasks follow the order and pick events.


**Frame rule (`/ws`, the console's socket):** `data` is always a JSON array of objects, for
every type (a rule from the v1 apps, kept). Only console accounts connect (P-299; an operator's
ticket gets HTTP 403 like a bad one). Error frames follow the rule too:

```json
{"type": "error", "data": [{"detail": "Unknown command: foo"}]}
```

`users_update` items contain only `username` and `scope`.
