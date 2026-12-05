# Dev account, permissions and maintenance tools: decisions

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Decision rounds on [DEV_SCOPE_SPEC.md](DEV_SCOPE_SPEC.md). Later rounds win; precedence:
**delta > plan > spec**.

## Round 1 (2026-12-04)

| Ref | Decision | Status |
|---|---|---|
| DQ1 | **Roles with fixed permissions** (spec §2, option B). `auth.users.scope` keeps the role (`client`, `admin`, `dev`); a constant maps roles to permissions; every guard asks for a permission. | ✅ |
| DQ2 | The dev account is created only by `scripts.create_account --role dev` on the server; never by the API or a seed. | ✅ |
| DQ3 | Admins don't see the dev account anywhere in the console, and every admin action on it is refused. | ✅ |
| DQ4 | A dev does everything an admin does (`console`); a dev can't work orders. | ✅ |
| DQ5 | Shopee **tokens** (view, save, code exchange) move to **dev** (`shopee.credentials`). The **server's IP as Shopee last saw it** stays visible to **admins and devs** (`shopee.ip`): Shopee Open API only accepts declared IPs and the server has no static IP. A **warning banner** appears in the console when Shopee answers `source_ip_undeclared`. | ✅ |
| DQ6 | Shopee code exchange: **paste the code**; the console builds the authorization link. No callback route. | ✅ |
| DQ7 | Import in the console: all targets, update and seed, dry run always first, no `--force`. | ✅ |
| DQ8 | `python-multipart` **and `pandas`** may be added as runtime dependencies (no need to port the `pd.` uses). | ✅ |
| DQ9 | Seed mode in production only after typing the target name; logged. | ✅ |
| DQ10 | Log viewer: read and filter `backend.log` and rotated files, newest first, masked, no raw download. | ✅ |
| DQ11 | No live tail in the first version: a refresh button and auto-refresh every 10 s. | ✅ |
| DQ12 | `docs/archive/legacy/` stays the reference copy; new CLIs in `backend/src/scripts/`, documented in `docs/OPERATIONS.md`. | ✅ |
| DQ13 | Audit log in a table `auth.audit_log` (who, action, inputs without secrets, result, time), shown in the dev console. | ✅ |
| DQ14 | Console layout of the Dev section: decided at UX acceptance, after building. | 📌 |

### Consequences

- **The IP in the code today** (`dev` @ `bf357d7`): `shopee_service` parses the IP out of a
  `source_ip_undeclared` message and stores it in Redis `shopee:current_ip`
  (`shopee_service.py:224-238`). Nothing records when that happened or whether it still
  happens, and it is only shown inside the password-unlocked Shopee config
  (`GET /admin/shopee/config`, `SettingsView.vue`).
- So DQ5 needs a small **IP status**, separate from the tokens:
  - On `source_ip_undeclared`: store the IP, `undeclared_since` (first time in a row) and
    `last_seen_at`; broadcast a console-only frame.
  - On the next successful Shopee call: clear `undeclared_since` (the IP stays as "last
    seen") and broadcast again.
  - `GET /admin/shopee/ip` (`shopee.ip`: admin and dev) returns
    `{ip, undeclared_since, last_seen_at}`, no password unlock (DQ15).
  - The console shows a **banner in the app shell** for admins and devs while
    `undeclared_since` is set: the IP, since when, a copy button, and "declare it in the
    Shopee Open Platform IP whitelist" (DQ16, DQ17).
  - `GET /admin/shopee/config` loses `current_ip` from its token payload or keeps it
    additively (console-only API, no contract freeze); the plan picks one.
- The existing Settings → Shopee screen becomes dev-only (tokens); admins keep a read-only
  IP line there (or on the banner only, DQ14 layout).
- The session's other open review, `docs/SHOPEE_SYNC_REFRESH_REVIEW.md` (not in git, other
  session), may touch `shopee_service` too; the plan checks for overlap before the IP task.
- Spec §8 order stands; the IP status fits into step 3 (Shopee) and can ship before it,
  since it doesn't need the permission refactor beyond `require_admin`.
- All before-planning questions of the spec are answered; DQ15–DQ17 below are new and also
  before planning.

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| DQ14 | Dev section layout | Decide at UX acceptance | after building | 📌 |
| DQ15 | Is the IP visible without the password unlock? | Yes: read-only, it's not a credential; the tokens stay behind dev + unlock | before planning | ❓ |
| DQ16 | When does the banner go away? | On the next successful Shopee call (the sync runs every few minutes), plus a "dismiss for this browser session" button | before planning | ❓ |
| DQ17 | Should operators (Android) see anything? | No: the banner is console-only; operators already get the existing sync-error behaviour | before planning | ❓ |
| DQ18 | The IP status ships first, on its own (before the permission refactor)? | Yes: it's small, useful now, and only needs `require_admin` today | before planning | ❓ |

## Round 2 (2026-12-04, DQ15–DQ18 defaults accepted)

| Ref | Decision | Status |
|---|---|---|
| DQ15 | The Shopee IP is visible to admins and devs **without** the password unlock (read-only). The tokens stay behind dev + unlock. | ✅ |
| DQ16 | The banner goes away when Shopee next accepts the server's IP; a "dismiss" button hides it for the browser tab. | ✅ |
| DQ17 | Operators (Android) see nothing new; the banner is console-only. | ✅ |
| DQ18 | The IP status and banner ship **first**, on their own, before the permission refactor. | ✅ |

### Consequences

- Coordinated with the session that wrote `SHOPEE_SYNC_REFRESH_REVIEW.md` (2026-12-04): its
  sync work takes plan **step 12 / P-56+**; this work is **step 11 / P-44–P-55**. Its options
  only add calls through `shopee_request`, so the IP hook there doesn't conflict; if its
  refresh fix lands first, this branch rebases over it.
- From that exchange, two precisions for the IP hook (P-45):
  - "Shopee accepted the IP" = **any parsed response whose error is not
    `source_ip_undeclared`** (a rate-limit or token error also proves the IP passed). The
    gateway 429 path returns before parsing and says nothing either way.
  - `refresh_shopee_token` parses its own `ShopeeTokenResponse` outside `shopee_request`; it
    is a second place to hook.
- Every before-planning question is answered: plan step 11 can be written. DQ14 (layout) stays
  pinned for UX acceptance.

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| DQ14 | Dev section layout | Decide at UX acceptance | after building | 📌 |

## Round 3 (2026-12-04, after building step 11)

| Ref | Decision | Status |
|---|---|---|
| DQ19 | `warehouse.import` goes to **admins as well**, not only the dev account: admins upload, dry-run and apply Excel imports (seed included, with the same typed confirmation outside development). | ✅ |

### Consequences

- Revises DQ7's "dev console action" (DEV_SCOPE_SPEC §4 placed the import under Dev): the
  permission table now reads `admin` → `console`, `shopee.ip`, `warehouse.import`; `dev` keeps
  everything an admin has plus `shopee.credentials`, `admins.manage`, `audit.read`,
  `logs.read`.
- The console page moves from Dev → Import to **Warehouse → Import** (`/warehouse/import`), so
  an admin doesn't see a Dev group holding one page.
- The endpoints keep their paths `/admin/dev/imports…` (console-only, not the operator
  contract); only their guard's audience grows. The route snapshot records the two routes as
  admin-allowed.
- The audit log still records every import with the actor; reading it stays dev-only
  (`audit.read`).

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| DQ14 | Dev section layout | Decide at UX acceptance | after building | 📌 |
| DQ20 | Move the import endpoints out of `/admin/dev/` (e.g. `/admin/imports`) now that admins use them? | Keep the paths (console-only, rename costs a regenerated client and nothing else) | before the step 11 PR | ❓ |

## Round 4 (2026-12-04)

| Ref | Decision | Status |
|---|---|---|
| DQ20 | The import endpoints move out of `/admin/dev/` to **`/admin/imports`** and `/admin/imports/{import_id}/apply`. | ✅ |

### Consequences

- New router `routers/admin_imports.py` (tag `imports`); `admin_dev.py` keeps only dev-only
  routes again, so every `/admin/dev/*` route is dev-only (the route snapshot test checks
  that, and that `/admin/imports` is admin + dev).
- Console only: the regenerated API types and `stores/devImport.ts`. The operator contract is
  untouched.

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| DQ14 | Dev section layout | Decide at UX acceptance | after building | 📌 |

