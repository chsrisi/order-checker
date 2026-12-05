# Dev account, permissions and maintenance tools: spec

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Status: **spec, decisions in [DEV_SCOPE_DELTA.md](DEV_SCOPE_DELTA.md)** (round 1, 2026-12-04). Checked against `dev` @ `bf357d7`, plus
`feat/worker-language` (T10.7–T10.9, not merged yet). No code changes in this document.

The maintainer wants:

1. A **dev** account above admin, in practice only the maintainer's.
2. Maintenance tasks as **buttons in the console** that call a shared backend function (the
   same function a command-line script calls): create an admin account, exchange a Shopee auth
   code for tokens (legacy `shopee_get_token.py`), and import warehouse data from Excel
   (legacy `db_helper.py`).
3. A **log viewer** tab in the console, for dev only.
4. Possibly **permissions** instead of a ranking of scopes.

## 1. Current state (verified in the code)

### 1.1 Scopes

- `auth.users.scope` is a plain `String` with no CHECK (`backend/src/models.py:117`, with a
  `TODO: refactor to use scope based permissions`). Values in use: `"client"`, `"admin"`.
- Accounts: the API creates only workers (`client`); admin accounts are refused. The one admin
  is seeded at startup from `ADMIN_USERNAME`/`ADMIN_PASSWORD` when missing
  (`backend/src/main.py:95-104`); `scripts.set_admin_password` resets that account only.
- Every check compares the scope's **name**:
  - `auth_service.require_admin` (`scope != "admin"` → 403 `account_not_allowed`) and
    `require_operator` (`scope == "admin"` → 403 `admin_cannot_work_orders`). Used about 60
    times across `routers/admin.py` (27), `admin_tasks.py` (9), `v2/tasks.py` (6),
    `admin_shopee.py` (5), `bom.py`, `outbound.py`, `shopee.py`, `v2/order_picks.py`,
    `v2/__init__.py`, `dependencies.py`.
  - Inline checks: `routers/outbound.py:78`, `routers/pick_items.py:64,139`,
    `queries/tasks.py:98`, `routers/websocket.py:95`, `login_user`'s `required_scope`
    equality (`auth_service.py:400`, the console login passes `"admin"`),
    `device_service`/`device_assignment_service`/`login_request_service` (`scope != "client"`
    = not a worker).
  - WebSocket: `ConnectionManager.broadcast(..., scope="admin")` sends only to connections
    whose scope **equals** `"admin"` (`connection_manager.py:251`); the first snapshot uses
    `is_admin = scope == "admin"` (`:129`).
  - Console: `stores/workers.ts:20,27` and `lib/devices.ts:114` hide `scope === 'admin'`
    from the worker lists.
- **Consequence:** a new `"dev"` value today would fail every admin check, receive no admin
  live updates, and show up in the console as a worker.

### 1.2 Where the scope reaches a client

- **Operator contract v1** (`backend/tests/contracts/client_v1.json`): `scope` does **not**
  appear. The Flutter app never reads it. The access token has no scope claim (`sub`, `sid`,
  `lang`, `exp`, `type`, `jti`, `iat`, `nbf`, `aud`, `iss`).
- **Contract v2:** only in the `UserResponse` that `PUT /v2/me/language` returns (T10.7), as a
  string. The Android app does not read it.
- **Console:** `UserResponse.scope` in `/admin/users` and the worker filters above.
- So **neither a permission model nor a new scope value changes the v1 contract**, as long as
  the stored values `"client"` and `"admin"` keep their names.

### 1.3 Logs

- `logging_config.py`: console handler plus a `RotatingFileHandler` at
  `$LOG_DIR/backend.log` (10 MB × 5 backups). Production (`compose.yaml`): `LOG_FORMAT=json`,
  file level `DEBUG`, `LOG_DIR=logs` on the `./logs` volume. One uvicorn process (Dockerfile
  `CMD`), so one writer.
- No endpoint reads logs today; diagnosing production means SSH + `tail`.

### 1.4 Shopee tokens

- Tokens live in Redis (`shopee:access_token`, `shopee:refresh_token`) through
  `ShopeeTokenManager`; when Redis has none it seeds from `SHOPEE_ACCESS_TOKEN`/`ACCESS_TOKEN`
  config. `shopee_service` refreshes them.
- The console already has a guarded Shopee config screen (`routers/admin_shopee.py`): unlock
  with the admin's password → a 120 s config token in a header → view or **save** tokens
  (which resets the sync circuit and cache). Admin scope today.
- The legacy `shopee_get_token.py` does the one missing step: sign
  `/api/v2/auth/token/get` with `PARTNER_ID`/`PARTNER_KEY`/`SHOP_ID` and exchange the auth
  code from Shopee's redirect for the first token pair, then **prints** them for pasting.

### 1.5 The legacy data helper

`docs/archive/legacy/db_helper.py` (1,164 lines, read for this spec; no secrets): Excel
(`openpyxl`, a little `pandas`) → `warehouse.items`, `stocks`, `bom_headers`/`bom_details`,
the marketplace BOM pair, `shopee_items`. Update mode (upsert) or seed mode (wipe and reseed);
dry run by default, `--apply` in one transaction; preflight foreign-key checks (`--force`
skips them); column synonyms and sheet auto-detection; the marketplace header's `shopee_id`
from `IDVarian`/`IDParent` depending on `Varian`. It imports the old code layout and won't run
as is. Backend dependencies today: `openpyxl` yes; `pandas` and `python-multipart` (needed for
file uploads in FastAPI) no.

## 2. Ranking or permissions

| | A. Ranking | **B. Roles with fixed permissions (recommended)** | C. Per-account permissions |
|---|---|---|---|
| Stored | `scope` | `scope` (= role), unchanged | role + a grants table |
| Check | `at_least(user, "admin")` | `require(Perm.USERS_MANAGE)` | same as B |
| "Admins can't work orders" | a special case beside the ranking | just a permission `orders.work` only `client` has | same |
| Migration | none | none (or a CHECK on the three values) | a new table |
| Effort | smallest | one helper, every call site renamed | B plus an editor UI |

**Recommendation: B.** The roles stay `client`, `admin`, `dev` in `auth.users.scope`; the
permissions are a constant in the backend, not in the database or the token:

| Permission | client | admin | dev |
|---|---|---|---|
| `orders.work` (picking, outbound, tasks as a worker) | ✓ | | |
| `console` (console login, admin live updates, everything an admin does today) | | ✓ | ✓ |
| `admins.manage` (create, reset, remove admin accounts) | | | ✓ |
| `shopee.credentials` (view/save tokens, exchange an auth code) | | ✓ today → ❓ DQ5 | ✓ |
| `data.import` (Excel import) | | | ✓ |
| `logs.read` | | | ✓ |

Why B over A: the code already has a rule a ranking can't express ("admins are above workers
but can't work orders"); with B every check says what it protects, and adding a dev-only
feature later is one row. Why not C: one dev and a handful of admins don't need per-account
grants; B can grow into C later without changing the call sites. Permissions are looked up
from the role on every request (the user row is already loaded), so changing the table never
needs a new token. **v1 contract: unchanged** (§1.2); the console starts reading a
`permissions` list from a new `GET /admin/me` (or the existing `/admin/users` row) instead of
comparing `scope` names.

## 3. The dev account

- Created **only** by a command-line script (`scripts.create_account --role dev`); no API or
  console path creates or promotes a dev (DQ2).
- Logs in to the console like an admin (`console` permission); `required_scope="admin"`
  becomes "has `console`".
- Admins can't see, reset, rename or remove a dev (DQ3). A dev can manage admins.
- The startup seed stays admin-only (`ADMIN_USERNAME`); no `DEV_USERNAME` seed, so a fresh
  install never has a dev with an env-file password.

## 4. Maintenance actions

One pattern for all three: a service function with typed inputs, called by a thin
`scripts.*` CLI and by a dev-only endpoint under `/admin/dev/...`; the console shows a form
per action. No shell, no arbitrary command. Every run is written to an audit log (who, what,
inputs without secrets, result).

| Action | Service | CLI | Console |
|---|---|---|---|
| Create admin | `account_service.create_admin(username, password)` | `scripts.create_account` | Dev → Accounts: list of admins, create, reset password, remove |
| Shopee first token | `shopee_service.exchange_auth_code(code)` → stores the pair in Redis like the existing save, resets circuit and cache; never returns the tokens | `scripts.shopee_get_token <code>` (stores; prints only "saved") | Dev → Shopee: "Open Shopee authorization" link (built from partner id + redirect URL) and a field for the code (DQ6) |
| Excel import | `import_service.run(file, target, mode, apply)` → a report (rows read, inserted, updated, deleted, errors per sheet) | `scripts.import_warehouse <file> <target> [--seed] [--apply]` | Dev → Import: upload, target, mode; **dry run first**, then "Apply" with the same file; seed mode needs typing the target name |

Rules for the import (DQ7–DQ9): `--force` is not offered in the console; seed mode is refused
when `APP_ENV=production` unless the request confirms; stock rules stay the backend's
(`STOCK_LOCATION_MODE`), so the importer writes through the same queries where they exist.

## 5. Log viewer

- `GET /admin/dev/logs?level=&q=&before=&limit=` reads `backend.log` (and rotated files on
  demand) from the end, parses the JSON lines, filters by level, logger, request id and text;
  newest first, paged. Read-only; no download of the raw file in the first version.
- Optional live tail over the existing WebSocket as a dev-only message type (DQ11).
- **Redaction:** the file is at `DEBUG`. Before the viewer ships, check that no handler logs
  passwords, tokens or Shopee keys; the endpoint also masks known patterns (JWTs, `shpk…`,
  `access_token=`). (DQ10)

## 6. Risks

- Renaming ~60 guard sites is mechanical but wide; the safety net is a test per permission
  per router (a table-driven test: every route × role → expected status), written first.
- The WebSocket broadcast filter moves from scope equality to "has `console`"; the snapshot's
  `is_admin` likewise. Covered by the WS contract tests.
- A dev-only endpoint that writes the warehouse tables is the most dangerous button in the
  system: dry run first, audit log, production confirmation.
- New runtime dependency: `python-multipart` for the upload (FastAPI's own optional
  dependency). `pandas` can be avoided by porting the three `pd.` uses.

## 7. Questions

| Ref | Question | Recommendation | When |
|---|---|---|---|
| DQ1 | Ranking (A), roles with fixed permissions (B) or per-account permissions (C)? | **B** (§2) | before planning |
| DQ2 | How is the dev account created? | Only by `scripts.create_account --role dev` on the server; never by the API or a seed | before planning |
| DQ3 | Can admins see the dev account in the console? | No: hidden from every list, and every admin action on it is refused | before planning |
| DQ4 | Can a dev also do everything an admin does? | Yes (`console`); a dev still can't work orders | before planning |
| DQ5 | Shopee credentials (view/save tokens): stay with admins or move to dev? | Move to dev: the tokens are maintainer work like device approval (LQ14's reasoning) | before planning |
| DQ6 | Shopee code exchange: paste the code, or a redirect URL that the backend catches? | Paste first (no public callback route needed); the console builds the authorization link | before planning |
| DQ7 | Import in the console: which targets and modes? | All targets; update and seed; dry run always first; no `--force` | before planning |
| DQ8 | May I add `python-multipart` (runtime) for the upload? | Yes; `pandas` not added (port the three uses) | before planning |
| DQ9 | Seed mode in production? | Allowed only after typing the target name; logged | before planning |
| DQ10 | Log viewer scope | Read and filter `backend.log` + rotated files, newest first, masked; no raw download | before planning |
| DQ11 | Live tail in the log viewer? | Not in the first version (refresh button + auto-refresh every 10 s) | can wait |
| DQ12 | Where do the legacy scripts go? | `docs/archive/legacy/` stays the reference copy (now in git); the new CLI lives in `backend/src/scripts/` and documents itself in `docs/OPERATIONS.md` | before planning |
| DQ13 | Audit log storage | A table `auth.audit_log` (who, action, inputs without secrets, result, time), shown in the dev console | before planning |
| DQ14 | Console layout | A "Dev" section in the navigation, shown only with the dev permissions: Accounts, Shopee, Import, Logs, Audit | UX acceptance |

## 8. Suggested order (for the plan, once answered)

1. Permissions refactor with no behaviour change (table-driven route × role test first).
2. `dev` role + `scripts.create_account` + Dev → Accounts (create admin) + audit log.
3. Shopee code exchange (service, CLI, console).
4. Log viewer.
5. Excel import (largest; needs DQ7–DQ9).
