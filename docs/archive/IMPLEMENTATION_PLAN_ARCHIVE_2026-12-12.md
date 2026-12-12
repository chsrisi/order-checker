# Implementation plan and task guideline

> **Archived 2026-12-12** (IMPLEMENTATION_PLAN archive 1 of the new scheme, at commit `d096381`
> on `feat/marketplace-tables`). This is the whole plan as it stood: steps 0–18, the planning
> decisions (P-1 to P-286), finding coverage and the tracker. A historical record, not
> maintained. The tasks still open that day (rows marked *continued*) are carried in
> [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md), which wins over this file; their text
> here is as it stood. Pending work outside the plan: [TODO.md](../../TODO.md).
> Appended the same day: step 19's finished tasks (T19.1, T19.2, T19.4), under their own heading and in the
> tracker, as plan §1.4 says.

Status (2026-12-05): **v2 is closed** ([V2_DELTA](V2_DELTA.md) Delta 18). Steps 0–13
are written below; the §7 tracker says which tasks are done. Every task that is not fully done,
and the backlog that was §5, is carried in [TODO.md](../../TODO.md) for the maintainer's review. New
work is planned as step 14 onwards, without a `V2_` prefix. Step 14: CI hardening. Step 15: console worker colours and order jump. Step 18: Tokopedia and TikTok Shop orders. Work begins only when the maintainer
says so, either one step at a time or one task at a time.

This plan turns the decisions in these files into tasks:

- [archive/BRANCH_SPLIT_REVIEW.md](BRANCH_SPLIT_REVIEW.md) (the "base review")
- [archive/BRANCH_SPLIT_DELTA.md](BRANCH_SPLIT_DELTA.md) (decision rounds D1–D5; the latest round wins)
- [archive/STOCK_MODEL_DISCUSSION.md](STOCK_MODEL_DISCUSSION.md)

Steps 6–8 come from [V2_SPEC.md](V2_SPEC.md), [V2_DELTA.md](V2_DELTA.md) (rounds D1–D4) and
[V2_SERVER_ADDRESS.md](V2_SERVER_ADDRESS.md). Precedence there: **V2_DELTA > this plan >
V2_SPEC**.

The branch-split files were archived on 2026-11-21 (see [archive/README.md](README.md)); current
behaviour is described in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md).

Precedence when they disagree: **delta > this plan > base review**. If this plan conflicts with
a delta decision, the delta is right and this plan must be fixed.

---

## 1. Working agreement (for the implementing agent)

### 1.1 Before any task

1. Confirm that the maintainer has started **this** step or task. Do not start the next task on
   your own.
2. Re-read the task here, the delta rounds it references, and `KNOWN_LIMITATIONS.md`, which is
   mandatory reading under its own rules.
3. Use the code-review-graph tools first (`CLAUDE.md`): callers, `tests_for`, impact radius.
   Then **read the actual source and its tests**. The graph may be stale, and the source wins.
4. Never read, grep, or print active `.env` files. Use `.env.example` only (Known Limitation #6).

### 1.2 Hard guardrails

| Rule | Why |
|---|---|
| **Contract v1 is frozen.** Any change to an operation or WS frame used by the operator client must keep base review §2 true. Run `tests/test_client_contract_v1.py` (T0.2) on every task. If it fails, stop and fix, or ask. Never update the snapshot to make it pass unless the change is purely additive. | The client is updated manually (Known Limitation #8). |
| **Every WS frame has `data` as a list of objects**, for both client and admin sockets. | Both apps parse `data` before checking `type`. |
| Success codes for client-used operations stay **200**. | The client checks `== 200`. |
| No new runtime dependency without asking. | It affects the prod image and its supply chain. |
| No commit, push, branch creation, tag, merge, or GitHub setting change without the maintainer's explicit go-ahead, every time. | Outward-facing actions. |
| Never touch production systems or data. Production steps are written as runbooks for the maintainer. | Uptime is not critical, but the data is. |
| Migrations are hand-reviewed, schema-qualified (`schema="warehouse"` etc.), and include a working `downgrade()`. Test them from an **empty** PostgreSQL database and from the previous release. | TESTING.md release gate; migration `d862d86e8707` shows why. |
| Bypass, mode, and hardening code follows the documented-block pattern: a comment block in the code plus an OPERATIONS section. Dormant hardening uses `HARDENING(<name>)` tags. | D4.2. |
| If behaviour is ambiguous and not settled by the delta, stop and ask. Do not pick silently. | |

### 1.3 Definition of done (per task)

- [ ] Code change is limited to the task's scope (no drive-by refactors; note them as follow-ups instead).
- [ ] A regression test is added for each bug fixed (TESTING.md). Tests are named after observable behaviour.
- [ ] Unit suite, Ruff (lint and format), `ty check`, contract test, and (where the task says so) the PostgreSQL integration suite all pass.
- [ ] Docs are updated where behaviour, configuration, or endpoints change: `docs/API.md`, `docs/OPERATIONS.md`, `KNOWN_LIMITATIONS.md` (mandatory rule #2), `docs/ARCHITECTURE.md`.
- [ ] The task's row in §7 (progress tracker) is updated with its status and any follow-ups.
- [ ] A short report to the maintainer: what changed, test output, anything skipped and why.

### 1.4 Verification commands

```bash
# backend — fast loop (host)
cd backend && uv run ruff check src tests && uv run ruff format --check src tests
cd backend && uv run ty check                          # type check of src/ (T14.3)
cd backend && uv run python -m pytest                     # unit + contract (SQLite/fakes)
cd backend && uv run python -m pytest -m integration      # PostgreSQL layer (after T0.3)

# backend — canonical (Docker)
cd backend && docker compose -f compose.yaml -f compose.test.yaml run --build --rm tests
docker compose -f backend/compose.yaml config --quiet
docker compose -f backend/compose.yaml -f backend/compose.prod.yaml config --quiet   # after T2.2

# frontends (only for tasks touching them)
cd frontend/client && flutter analyze && flutter test
cd frontend/admin  && flutter analyze && flutter test
```

### 1.5 Branching and commits (once the maintainer approves each one)

- Steps 0–2 happen before `dev` exists. Use short-lived branches off `master`, named
  `<type>/<task-id>-<slug>`, for example `fix/T1.1-active-orders-now`, and merge them into
  `master` as the maintainer directs.
- After step 3, feature branches come off `dev`, and releases go `dev → master` through a
  release PR plus a tag (base review §4.1; `client/vN` is kept for reference only).
- Use **one task per commit** (or a few commits), with messages that reference the task ID
  and finding IDs (`T1.4 / F-H4`).
- The maintainer's own uncommitted tooling changes (`.gitignore`, client
  `analysis_options.yaml`, Gradle files, `pubspec.lock`) are **not** bundled into task commits
  unless they ask.

---

## 2. Decisions made while planning (veto before the step starts)

These came up while writing the plan. None is settled by the delta. Each one has a default
that applies unless you say otherwise.

| # | Topic | Default in this plan | Alternative |
|---|---|---|---|
| P-1 | Behaviour when `APP_ENV` is unset | **Fail closed**: unset means production rules. `compose.yaml`, tests, and `.env.example` set `APP_ENV=development` explicitly. | Unset means development (convenient, but a forgotten variable in prod is unsafe). |
| P-2 | Can a `done` order be claimed? | **No**: 409 "Order already completed". The client shows its existing 409 alert. | Keep allowing it (today's behaviour). |
| P-3 | WS error frame shape | `{"type": "error", "data": [{"detail": "…"}]}`, a list as the frame rule requires. Both apps ignore `error`. | Keep string data (breaks the frame rule; today it is reachable only through admin `get_users` misuse and unknown commands). |
| P-4 | Login throttling | Redis counter per username: 10 failures in 15 min → **429** for 15 min. The client shows "Login failed (Status 429)". A dummy Argon2 verify runs when the user is missing. | Per IP as well. The client connects directly, so IPs are real, but shared NAT on the warehouse network could lock everyone out. |
| P-5 | Request length limits (client-used fields) | `content` ≤ 512, `tags` ≤ 16 items × 64, `sku` ≤ 200, `location`/`move_to` ≤ 64, close list ≤ 5,000. Anything over → 422, which the client shows as "Failed". | Different numbers. Check real label and barcode lengths first. |
| P-6 | CI | GitHub Actions workflow in the repo (`.github/workflows/`), run on PRs to `dev` and `master`. | Local release-gate script only (no Actions minutes). |
| P-7 | Placement of findings the approved sequencing didn't list | See §6, rows marked "placed in planning". | Move or drop any row. |
| P-8 | `alembic` dependency group | Move `alembic` from the dev group to main dependencies (the prod image runs it), drop `fastapi[standard]` in favour of `fastapi` + `uvicorn[standard]`, and export with `--no-dev`. | Leave packaging as is. |
| P-9 | v2 WS frame and handshake errors (T6.4) | `{type, data, ts}` with `data` the same list of objects as v1. Handshake errors: accept, then close **4401** (ticket or session) / **4426** (client too old). | Other envelope or codes; delta events instead of snapshots (later). |
| P-10 | `/v2` version gate (T6.3) | `X-Client-Version` required (missing → 400); below `min_supported_version_code` → 426. `/v2/meta`, `/v2/client/*` and `/v2/device/register` are exempt, so an old client can always find its update. | A missing header treated as version 0. |
| P-11 | `/v2` surface (T6.3) | Exactly v1's client operations, **minus** register and JWKS, plus `/v2/meta`, OTA and device endpoints. New v2 operations are added deliberately, with the snapshot. | Also mirror `GET /pick-items` or list endpoints now. |
| P-12 | Device registration proof (T6.6) | ECDSA P-256 signature over the caller's `sid`, made with the Keystore key, verified with `cryptography`. `cryptography` is already installed (via `pyjwt[crypto]`); it becomes a **declared** dependency, with no new package. | No proof at the `pending` stage. |
| P-13 | Hidden settings unlock (T6.11) | 5 s long-press on the version label, then a PIN from local build config (not committed). | The enrollment QR only (step 8); an admin-password check online. |
| P-14 | Kotlin API models (T6.10) | `openapi-generator` Gradle plugin, **build-time only**, models only (kotlinx.serialization), from `backend/openapi/v2.json`. | Hand-written models plus a test against the JSON file. |
| P-15 | APK storage and rollback (T6.5) | `data/releases/client/` mounted like `data/keys`; old APKs kept; a rollback is a new, higher `versionCode` built from old code. | Delete old APKs on publish. |
| P-16 | `last_seen_at` writes (T6.2, T6.6) | At most once per 60 s per session/device. | Every request. |
| P-17 | Vue admin timing | ~~Step 7, after the device day; not a v0.6.0 gate.~~ **Superseded (V2_DELTA Delta 5, Q27):** step 7 starts now, alongside T6.15. | Start T7.1 in parallel with T6.10. |
| P-18 | Expired sessions | Removed by the existing refresh-cleanup task. | A separate task. |
| P-19 | Admin "log out everywhere" (T6.2) | `POST /admin/users/{username}/logout`, client accounts only (like reset and delete). | Also for the admin account itself. |
| P-20 | Vue admin token storage (T7.2) | Access token in memory, refresh token in `sessionStorage`: closing the tab logs out, with less XSS exposure. | `localStorage` (survives browser restarts). |
| P-21 | Existing refresh tokens at T6.2 | Deleted by the migration, so everyone logs in once (Q24). | Backfill a session per refresh row (no relogin, more code). |
| P-22 | Login request limits (T6.21) | One pending per device, 5 per device in 10 min, 20 pending overall; env-configurable. | Per IP (the warehouse shares one network). |
| P-23 | Device assignments (T8.4a) | Redis, one per device (a new one replaces it), TTL `DEVICE_ASSIGNMENT_TTL_SECONDS=600` (W4). No migration. | A table with assignment history. |
| P-24 | Device status transitions (T8.1) | Approve: `pending` → `active` only. Revoke: `pending` or `active` → `revoked`, final (W7). Both idempotent: repeating one answers 200 with the current device. Other transitions → 409. | Allow `active` → `pending` ("unapprove"). |
| P-25 | Device state proof (T8.4a) | ECDSA over `oc-device:state:<device_id>:<nonce>`, nonce claimed once in Redis (like login requests). Max 1 poll per 2 s per device; faster → 429. | A device token (Q9; deferred by W3). |
| P-26 | Device actions in the console (T8.6) | Revoke and Switch confirm in a dialog that says what happens; Approve and Log out this device act at once. | Confirm every action. |
| P-28 | Task lines (T9.1) | Store the BOM **leaves** at creation (component SKU, quantity) plus the line as entered; one shared expansion function for orders and tasks (V2_TASKS_DELTA R1.4). | Expand at read time, like orders. |
| P-29 | Count in `single` mode (T9.1) | The admin picks the item only; the count runs `set` without a location, so it never merges stock elsewhere (R1.5). In `multi` mode, item and bin. | Let the admin pick a location in `single` mode too. |
| P-30 | Order-tasks (T9.1–T9.4) | Derived from claims and picks, never stored (R1.3). | A task row per claimed order. |
| P-31 | Task statuses (T9.1) | `open`, `blocked`, `done`, `cancelled`. The worker: pick, count, can't finish. The admin: create, cancel, reassign, close as picked (T8 default). | Add a stored `in_progress`. |
| P-32 | Deleted worker (T9.1) | `assigned_to` is set to NULL (open tasks show as unassigned for reassignment); `assigned_name` keeps the name as text, so done tasks keep their history. | Block deleting a worker with open tasks. |
| P-27 | `last_seen_at` from the state poll (T8.4a) | Written at most once per 60 s (as P-16); the console shows "logged out, reachable" when the device polled within 30 s without a live socket. | Leave the console's status as it is. |
| P-33 | Outbound in Indonesian (T10.2) | ~~*Pengiriman*~~ **decided: "Pengiriman keluar"** (LOC DELTA R2, LQ11); fit checked at acceptance (LQ13) | – |
| P-34 | Location vs bin (T10.2) | **Decided (LQ11):** *Lokasi* for where something is, *Rak* for the shelf scanned or walked to, by context | – |
| P-35 | Worker (T10.2) | **Decided (LQ11):** *Pekerja* | – |
| P-36 | Statuses without a maintainer label (T10.2, LQ10, **accepted**) | UNPAID *Belum bayar*, RETRY_SHIP *Kirim ulang*, TO_CONFIRM_RECEIVE *Menunggu diterima*, IN_CANCEL *Dalam pembatalan*, TO_RETURN *Pengembalian* | Shopee Seller Centre's own wording |
| P-37 | Where the language is stored (T10.1, T10.5) | Android: plain `SharedPreferences` (read synchronously in `attachBaseContext`; DataStore is async), not a secret; console: `localStorage`, like the theme | DataStore read with `runBlocking` at start |
| P-38 | Error code form (T10.3) | `code` is snake_case, stable, documented in API.md; optional, so an error without one is still valid; codes never reused for another meaning | Numeric codes |
| P-39 | Endpoints for the worker's language (T10.7, LOC DELTA R4/R5) | Own choice: `PUT /v2/me/language` (operators, v2 only, version-gated; not mirrored, so `client_v1.json` stays byte-identical) and `PUT /admin/me/language` (console). An admin setting a worker's: `PUT /admin/users/{username}/language`. Body `{"language": "id" \| "en"}`; `GET /admin/users` gains `language` | One shared `/auth/me/language` mirrored at `/v2` (would add a path next to the frozen v1 auth routes) |
| P-40 | The `lang` claim (T10.7, LQ15) | Always present on access tokens, the resolved value (`"id"` when the column is NULL). A token without it (an older server, a token minted before the deploy) means Indonesian | Only when set |
| P-41 | Android: when the language is applied (T10.8, LQ16, LQ19) | `LanguageStore` keeps **the language on screen**, still read synchronously in `attachBaseContext` (P-37). Session start (login, approved request, direct switch) sets it from the new token's claim and recreates **before Home shows** if it changed; logout and "no session" set Indonesian. ~~`restore()` keeps it (same worker).~~ **Revised 2026-12-03 to match LQ19 (delta wins):** an app restart is a session start, so `restore()` applies the stored token's claim (no network); after a successful save the app refreshes once so the stored token carries the new claim. Refresh never changes it | Read the claim on every refresh |
| P-42 | A save that fails (T10.8, T10.9) | Shows the error and keeps the old language. No local-only change, so the account and the screen never disagree | Apply locally and retry later |
| P-43 | Android against an older server (T10.8) | `/v2/meta` `features.worker_language: true` (additive); without it the Device info switch is hidden and the app stays Indonesian | Show the switch and fail with the server's 404 |
| P-44 | Shopee IP status storage (T11.1) | Redis hash `shopee:ip_status` `{ip, undeclared_since, last_seen_at}` (ISO UTC); `shopee:current_ip` is still written, so `GET /admin/shopee/config` keeps working until T11.4 | A database table |
| P-45 | When the IP counts as declared again (T11.1, DEV DELTA R2) | Any parsed Shopee response (in `shopee_request` **and** `refresh_shopee_token`) whose `error` is not `source_ip_undeclared` clears `undeclared_since`; the IP stays as "last seen". `undeclared_since` keeps the first time of an unbroken run. Redis failures are logged, never break the call | Only a fully successful response clears it |
| P-46 | How the console learns about it (T11.1) | New admin-only WS type `shopee_ip_update` (sent only on a change: set or cleared, never per call), plus `GET /admin/shopee/ip` at login and on reconnect. Operator sockets (v1 and v2) never get it; `client_v1.json` byte-identical. Dismiss = `sessionStorage` keyed by `undeclared_since`, so a new run shows again | Poll every minute |
| P-47 | Permission model (T11.2, DQ1) | `src/permissions.py`: `Perm` (StrEnum) and `ROLE_PERMISSIONS` per spec §2 plus `shopee.ip` (admin, dev); `require(perm)` dependency; `require_admin`/`require_operator` stay as thin aliases (`require(CONSOLE)`/`require(ORDERS_WORK)`) so call sites change only where the meaning differs. An unknown scope has no permissions. WS broadcast `scope="admin"` becomes "has `console`" | Rename every call site |
| P-48 | Valid roles in the database (T11.3) | Migration adds CHECK `ck_users_scope` (`client`, `admin`, `dev`); the maintainer runs `SELECT scope, count(*) FROM auth.users GROUP BY 1` on production first (in the task's Accept) | No CHECK |
| P-49 | How the console knows what to show (T11.2) | `GET /admin/me` → `{username, scope, language, permissions[]}`; nav and routes check permissions, never `scope` names; the worker filters in `stores/workers.ts`/`lib/devices.ts` use "has no `orders.work`" → hidden | Hard-code by scope in the console |
| P-50 | An admin touching a dev account (T11.3, DQ3) | Dev rows are left out of every list an admin gets (`/admin/users`, devices, sessions, login requests, USERS frames); any admin action naming a dev answers **404** `worker_not_found` (doesn't reveal it exists). A dev sees and manages admins | 403 |
| P-51 | Audit log (T11.3, DQ13) | Table `auth.audit_log` (`id`, `at`, `actor`, `action`, `target`, `inputs` JSONB without secrets, `ok`, `result`), written by the service functions; actor `cli` for scripts; kept indefinitely; dev-only `GET /admin/dev/audit` (newest first, paged) | Log file only |
| P-52 | Dev endpoints (T11.3–T11.6) | Under `/admin/dev/*`, each guarded by its own permission; the Shopee token endpoints keep the existing password unlock (config token) on top of `shopee.credentials` | No unlock for dev |
| P-53 | Excel import flow (T11.6, DQ7, DQ9) | Upload (`.xlsx`, ≤ 20 MB) → stored under `data/imports/<id>.xlsx` → dry-run report with `import_id` → apply names that `import_id` (the same file, checked by hash), deleted after apply or 1 h. Seed mode in production needs `confirm=<target>`. One import at a time (Redis lock) | Upload again to apply |
| P-54 | Log viewer reading (T11.5, DQ10) | Only `$LOG_DIR/backend.log` and `backend.log.1…N`, read from the end; ≤ 500 lines per page; filters: level (minimum), logger prefix, text, request id; non-JSON lines shown raw; masks JWTs (`eyJ…`), `shpk…`, and values of keys containing `token`, `password`, `secret`, `key` | Download the raw file |
| P-55 | `scripts.create_account` (T11.3, DQ2) | `python -m scripts.create_account <username> --role admin\|dev [--reset]`; password from a prompt (`getpass`, twice), never argv; refuses an existing account unless `--reset`; writes the audit log | Password in an env var |
| P-56 | Refresh that waits on a running sync (T12.1, review R1) | `cache_mgr` keeps the start time (`time.monotonic()`) of the last **successful** sync; `refresh=true` notes its request time before taking the lock and, inside it, returns early only if that sync started at or after the request. Otherwise it runs its own. In memory, like `_last_sync` (one process) | Always sync again after waiting (doubles Shopee calls when two refreshes meet) |
| P-57 | One-order lookup on a missed claim (T12.1, S5, RR2, RR3) | In `shopee_service.acquire_order`, when the claim finds no row, the SN matches `^\d{6}` and the token circuit is closed: take `cache_mgr.lock`, re-check the row (a sync may have stored it meanwhile), `fetch_chunk_details([sn])`, store it with `sync_shopee_orders_to_db` (stale owners notified as after a sync), then claim again. An empty `order_list` → 404 as today; any Shopee failure → 404 + log `shopee.claim_lookup.failed` (never a new status on `acquire`). Log `shopee.claim_lookup` with `found` | `ON CONFLICT` upsert without the lock |
| P-58 | Clients after T12.1 | No client change: both still refresh once on a 404, which now rarely happens | Remove the fallback in v2 |
| P-59 | Scan queue scope (T12.2, CQ2) | Android, `OpsController`: the Picking **order** scan and **Outbound**. Not item mode (a SKU → quantity → confirm form), Stock, Tasks or Finder (a search: the latest wins). FIFO, one request at a time, so the server sees the scan order. A value already waiting is not queued again. In memory only | Queue every scanning screen |
| P-60 | Queue lines (T12.2, CQ2) | Under the scan field, newest first, up to 5 with "+n more": orange "… queued" (also while sending), removed on success; red "… failed, please rescan" with the reason, kept until the same value succeeds or the worker taps ×. A timeout (the 20 s read timeout) or offline = failed. The order scan's 404 refresh runs inside the queue as an orange "… not found, refreshing" line; the blocking dialog goes. `saving` stays for the other screens | Red lines expire after a time |
| P-61 | Expected 409s in the queue (T12.2) | Outbound `duplicate_scan`: a neutral grey "… already scanned" line that clears after 5 s (the label is recorded). A claim of an order you hold: success. `order_claimed_by_other`: red with the holder (T12.3) and, after T12.4, a Take over action | Every 409 red |
| P-62 | Leaving with lines waiting (T12.2) | Logout, worker switch or leaving the screen with orange lines asks first ("n scans still sending"); a killed app loses them (documented in V2_UX) | Persist the queue |
| P-63 | Holder name on a claim conflict (T12.3, CQ3) | `order_claimed_by_other` gains `params.owner` (the username) on v2 and `/admin`; v1's body stays byte-identical. Android and console strings: "Pesanan sedang dikerjakan {owner}." / "{owner} is working on this order." | A new code |
| P-64 | Takeover route (T12.4, CQ3) | `POST /v2/shopee/orders/{order_sn}/takeover` (gated, operator only, v2 only): 200 with the new holder; 404 `order_not_found`; 409 `order_completed`; already yours → 200, nothing changes. An unclaimed order is claimed like `acquire` | `acquire?force=true` |
| P-65 | Who may take over (T12.4, CQ3) | Any worker, after a confirm dialog naming the holder; no idle time | Only after N idle minutes |
| P-66 | What a takeover moves (T12.4) | One transaction: the order's `owner_user` and its **order** pick entries' `owner_user` (task picks untouched) move to the new holder. Stock is unchanged. Merges by (order, SKU) are not needed because all entries move together | Leave the picks with the old holder |
| P-67 | Who hears about it (T12.4) | `shopee_orders_update` to the old holder, the new holder and admins; the old holder's app already says the order left the list: `msg_order_gone` gains "or taken over" in both languages (the frame doesn't carry a reason). Logged to `auth.audit_log` (T11.3) as `order.take_over` with `{order_sn, from}` | A new WS frame with the reason |
| P-68 | Console release and reassign (T12.4, CQ3) | `POST /admin/shopee/orders/{order_sn}/release` and `/reassign {username}` (gated with `require(Perm.…)` from `src/permissions.py` (T11.x), never a scope-string check; worker accounts only), same move as P-66 (release: owner and order picks to NULL is not allowed by `ck_pick_item_entries_owner`, so **release is refused while the order has picks**: 409 `order_has_picks`, reassign instead); audit log; frames as P-67. Orders page: Release / Reassign in the claimed order's menu | Release returns the picks to stock |
| P-69 | Token delivery (T8.2, DC1) | An `active` device collects a token in the `register` answer (`device_token`) or the state-poll answer when its request says `needs_token: true`. Issuing replaces the old hash (a lost token heals at the next login or poll). 32 random bytes, base64url; the server keeps its SHA-256 only; never logged | Issue only on approve, re-issue from the console |
| P-70 | Closing public access (T8.2, DC2) | `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN=false`. Off: a missing or wrong token is ignored (logged once per device per hour). On: no or unknown token → 401 `device_token_required`; a revoked device's token is cleared, so it is unknown too | Reject a wrong token even when off |
| P-71 | Token on the device (T8.2) | AES-256-GCM key in the Android Keystore (its own alias), ciphertext in DataStore. Decrypt failure = no token (`needs_token: true`) | EncryptedSharedPreferences (deprecated) |
| P-72 | Token in the console (T8.2) | `has_update_token` (additive) on `GET /admin/devices`; the Devices page shows "Update token: yes / no" | Not shown |
| P-73 | Config storage (T8.5) | `auth.devices.config` JSONB, nullable: only the keys set for this device. Unset keys: the app keeps its own value. Keys: `server_profile` (`primary`, `fallback`), `scan_input` (`wedge`; `camera` refused until the camera reader exists), `scan_suffix`, `scan_accept_any`; `label` comes from the existing column | Global defaults table |
| P-74 | Service token (T8.5) | The Cloudflare service token is **not** stored per device: `DEVICE_ACCESS_CLIENT_ID` / `DEVICE_ACCESS_CLIENT_SECRET` from the server's settings are added to the profile at answer time, when the device's config has a `server_profile` | Per-device service tokens |
| P-75 | Config version (T8.5) | First 12 hex of SHA-256 over the canonical JSON of the answer; `config_version` in the `register` and state answers; the app fetches when it differs | Push on every change |
| P-76 | Applying a pushed profile (T8.5) | The app calls `GET /meta` on the new primary (or fallback) first; if neither answers it keeps the old profile and reports `profile_unreachable` (ack of T8.4b, the log before that). Never logs the worker out | Apply blindly |
| P-77 | Commands (T8.4b, DC6) | Redis, one per device and kind (a new one replaces), `DEVICE_COMMAND_TTL_SECONDS=86400`, id = UUID. Delivered as WS `device_command` to the device's live sessions and in the state answer (`commands`). Ack: signed `POST /v2/device/ack` (`oc-device:ack:<device_id>:<command_id>:<nonce>`, `result` done / failed, `detail`); ack deletes it, audits it, sends `devices_update` | A device socket; persistent command table |
| P-78 | Enrollment code (T8.3, DC3–DC5) | 8 characters of Crockford base32, Redis `device:enroll:<code>` TTL 600 s, one live per admin (a new one replaces). QR text `oc-enroll:1:<address>:<code>`, `<address>` from `DEVICE_ENROLL_ADDRESS` (the console says so when unset); drawn with `bwip-js` (DC13). `POST /v2/device/enroll`: gated by `X-Client-Version`, signed over `oc-device:enroll:<code>`, 10 tries per minute per IP (429). New or `pending` key → `active`; `active` → stays, new token; `revoked` → 403 and the code stays usable | Code in the URL; profile in the QR |
| P-79 | What the empty-row script removes (T13.1, MQ17) | Only rows with `stock = 0` **and** no location (NULL or blank). A negative row, or a row with a location, is never touched and is reported. Each removed row writes a `stocks_log` row (reason `drop_empty`, before = after = 0, actor `script:stock_drop_empty`), so the stock history still shows it. Without `--confirm` it only counts | Also remove 0 rows with a location (`multi` leftovers) |
| P-80 | The to-record list (T13.2, MQ14) | The round 7 query (V2_STOCK_DELTA, FINDER_MAP_SPEC §7) as one SQL function in `queries/stocks.py`: parts of the order lines with `ship_by` in the last 90 days, resolved like `order_payload._components`, expanded through the standard BOM, without located stock (`stock > 0` with a location). Each row: SKU, name, order lines in 90 days, current quantity without a location (normally none). Sorted by lines, most first. The header shows the coverage (30 / 355). `GET /admin/stock/unrecorded`, `require(Perm.CONSOLE)` | Reuse `order_payload._Catalog` in Python |
| P-81 | An item's parts (T13.3, MQ15) | `GET /v2/items/{sku}/parts` (v2 only: `/v2/items/find` shares the v1 handler, so a new field there would change v1). Answer: `{sku, assembled, parts: [{sku, item_name, quantity}]}`, the standard BOM expanded to parts for **one** item (`expand_lines`); a plain item → `assembled: false, parts: []`; unknown SKU → 404 `item_not_found` | `components` on `/v2/items/find` results |
| P-82 | The tray (T13.4, MQ1, MQ2) | A modal bottom sheet, half height, draggable to full. Opens on a result tap, and directly when the search resolved one item exactly (barcode or SKU). Shows the name, the SKU and each location with its quantity from the stock snapshot (`repo.stocks`; rows at 0 hidden), live. With no stock: *Stok belum dicatat* and *Catat lokasi*. An assembled item: its parts, each with its locations and quantity, and *Catat lokasi* on a part with no stock. A new scan replaces the tray's item | A full screen per item |
| P-83 | Bin lookup without the map (T13.4, MQ13 F2) | When the search text equals a location in the snapshot (trimmed, ignoring case), the results start with a row *📍 203 · n barang*. It opens a location sheet: the items stored there with quantities, each opening its tray. The item results stay below (`203` may also match item names) | The location sheet replaces the search |
| P-84 | *Catat lokasi* (T13.4) | Opens Stockkeeping's **Count** for that item: `StockLock(sku, location = null, blind = false)`, so the worker scans the location, then the item is checked against the one chosen, and the recorded quantity shows. Leaving the flow returns to the Finder with the tray open | Receive instead of Count |
| P-85 | Labels in the data (T13.5, MQ4, MQ11a, MQ12) | `data/warehouse/cluster-locations.json` (was `room-bins.json`): per cluster id `{locations: [...], label}`. The converter adds an entry for each newly named cluster with the default label `L{floor} Cluster {n}`, `n` in reading order (top row first, left to right) after the floor's existing labels; **it never rewrites a written label**. `Rak` (Lantai 1) gets location `101`. Unnamed clusters get no entry and hold no stock | Labels generated from the id at run time |
| P-86 | Layout validation (T13.5, MQ3, MQ11c) | The converter and the server refuse: a cell outside the grid; the same location in two clusters; a label equal to another cluster's location or id; two clusters with the same label; an entry for a cluster that isn't drawn. The largest inside region with no name on each floor becomes `kind: "floor"` | A marker in `Layout.xlsx` |
| P-87 | The layout endpoint (T13.6, MQ11d) | `GET /v2/layout`: any logged-in worker or admin (`Perm.ORDERS_WORK` or `Perm.CONSOLE`), **not version-gated** (like `/v2/meta`: the console has no `versionCode`). ETag from the content hash, `If-None-Match` → 304. No file → 404 `layout_missing`. `WAREHOUSE_MAP` (env, default off) as `features.warehouse_map` in `/meta` | Gated, plus an `/admin/layout` copy |
| P-88 | Trial events (T13.6, S6) | `POST /v2/events {name, props}`: `name` from a fixed list (FINDER_MAP_SPEC §5), `props` at most 8 scalar values; one `client_event` log line with the user and device; 204. Unknown name → 422. No table | A table for events |
| P-89 | How labels show (T13.7, T13.8, MQ11b) | **`L2 Cluster 3 · 203`** wherever a location is shown, on Android and in the console, through one `displayLocation(id)` per client; no layout or an unknown id → the id alone. CSV exports keep the id column and add `location_label`. v1 apps keep showing the id | The label alone |
| P-90 | Typed labels (T13.8, T13.7, MQ11c) | `locationFromInput(text)` per V2_STOCK_DELTA round 9: trim, ignore case, collapse spaces; an id wins, then a label, else the text as typed. Used by Stockkeeping's location step, count tasks and the console's stock search | Ids only |
| P-91 | The map's switch (T13.8, S5) | Shown when `features.warehouse_map` is on and the device's switch is on. The switch is a per-device setting from step 8's T8.5 if it has landed by then, otherwise the hidden-settings toggle of S5. Off → the tray shows text only. **Built (after merging step 8):** both: the hidden-settings switch, and `warehouse_map` in the device config pushed from the console, which sets that switch | Flag only |
| P-92 | Worker colour palette (T15.1, WC1, WC2) | `lib/workerColor.ts`: 12 entries `{light, dark}`; FNV-1a of the username picks the start; `workerColors(usernames)` walks the sorted list and moves a clash to the next free entry; unknown names use the plain hash | A stored column per worker |
| P-93 | Order jump target (T15.2) | Cards and paired rows carry `data-sn`; `OrdersView` handles `?sn=` once the orders store has loaded, then `router.replace` drops it | Reuse `?find=` with a mode flag |

---

## 3. Dependency overview

```mermaid
flowchart TD
  T0["Step 0: safety net<br/>contract tests, PG test layer"] --> T1["Step 1: client-safe fixes"]
  T0 --> T2["Step 2: prod hardening"]
  T1 --> T3["Step 3: split + v0.4.0<br/>maintenance window (relogin)"]
  T2 --> T3
  T3 --> T4["Step 4 (dev): perf + inventory integrity"]
  T4 --> R4["Release: dev → master<br/>maintenance window (Q4 clear)"]
  T3 --> T5["Step 5 (dev): admin API cleanup"]
  TH["Housekeeping (any time)"]
```

Hard ordering constraints:

- T0.2 and T0.3 come before anything else, because every later task runs them.
- T2.5 (registration flag) ships **together with** T2.6 (admin user creation and reset). This is
  required by D2.2.
- T1.2 (key retention) is deployed **before** or **in** the step 3 window, where the A-7 relogin
  happens.
- T4.3 (stock engine) depends on T0.3 (row locks need PostgreSQL) and on T4.2 (unit of work).
- T4.4 (Q4 clear) runs **only** in the production window that ships T4.3.

---

## 4. Tasks

Each task lists: **Goal** · **Refs** · **Change** · **Tests** · **Docs** · **Accept**.
"Client-safe ✔" means no contract v1 change; this is verified by the contract test.

### Step 0: safety net (`master`)

**T0.1 Commit planning docs** *(needs go-ahead)*
- Goal: get the review, delta, stock discussion, this plan, Known Limitation #8, and the
  PROJECT index into version control.
- Change: commit only those docs files. Add `backend/.coverage` to `.gitignore` (the file is
  untracked and generated).
- Accept: `git status` shows only the maintainer's own pending tooling changes.

**T0.2 Client contract v1 tests**
- Goal: make §2 of the base review executable.
- Refs: base review §2; delta D1.3 (scope is the operator client only).
- Change: add `tests/contracts/client_v1.json`, a snapshot of the OpenAPI fragments for every
  client-used operation (path, method, request schema, 200 response schema).
- Tests: `tests/test_client_contract_v1.py`, which checks:
  - every client operation exists, with the method and `200` success code declared
  - request required fields and types are unchanged
  - response fields the client parses as required exist, are non-nullable, and keep their
    types (`id: int`, datetimes as strings, `quantity: int`, lists stay lists)
  - an **additive-only diff** against the snapshot: new optional fields pass; removed fields,
    renames, or changes to required-ness or type fail
  - WS frame-shape test: for each `WSMessageType`, `ConnectionManager._get_data` for a
    client-scope user returns `list[dict]`, and the WS router sends only list-shaped `data`
    (this fails until T1.9 lands, so mark it `xfail(strict=True)` and point at T1.9)
  - WS handshake: a missing or invalid ticket is rejected with HTTP 403 (verifies F-M4's
    constraint)
- Accept: the suite passes on current `master` (apart from the documented `xfail`).

**T0.3 PostgreSQL integration test layer**
- Goal: real-database tests for migrations, row locks, `RETURNING`, and `coalesce` indexes.
- Change:
  - Add a `postgres` service to `compose.test.yaml` (tmpfs volume, test credentials, not
    secrets).
  - Add a `tests/integration/` package marked `integration`.
  - Add a fixture that runs `alembic upgrade head` on an empty database and yields sessions;
    each test gets its own transaction or truncation.
- Tests: migration smoke (empty → head → base → head), and that schemas and tables exist.
- Docs: TESTING.md, covering the integration layer and how to run it.
- Accept: `pytest -m integration` passes in Docker. The unit suite does not need PostgreSQL.

**T0.4 Baseline record**
- Goal: know the starting state.
- Change: none. Run §1.4, then record pass/fail counts, coverage, and Flutter analyzer output
  in §7.
- Accept: the baseline row is filled in.

### Step 1: client-safe correctness (`master`)

All Step 1 tasks are client-safe.

**T1.1 Active-order filter uses the current time (F-C1)**
- Change: replace the module-level `lection_query` (`queries/orders.py:19-28`) with a function
  that builds the query per call (with `func.now()` or a `datetime.now(UTC)` parameter). Update
  its 3 users and `__init__` exports. Rename it to `active_orders_query()`.
- Tests: an order whose `ship_by` passes after import is excluded. The unit test uses a fixed
  clock; the integration test uses a real `now()`.

**T1.2 Key retention covers refresh tokens (F-C2)**
- Change (`managers/key_manager.py`):
  - Add `KEY_RETENTION_SECONDS`, defaulting to `REFRESH_TTL + ACCESS_TTL + JWT_LEEWAY`.
  - Prune only keys whose **successor** became the signer more than the retention period ago,
    using kid timestamps.
  - The cancel path must **never** prune. It completes a half-written signer pair or leaves
    files as they are.
  - JWKS will now hold 2–3 keys; the clients' JWKS caching handles that.
- Tests (fake clock and temporary key directory):
  - a refresh token signed by the previous key still verifies after rotation completes
  - keys are pruned once the retention period passes
  - cancelling mid-rotation keeps old keys
- Docs: OPERATIONS key section and the base review §4.5 note. The "don't deploy during
  rotation" rule is lifted once this lands.

**T1.3 Escape LIKE in barcode/SKU resolution (F-H3)**
- Change (`queries/warehouse.py`):
  - Exact matches (SKU candidate, supplier barcode, SKU fallback) become
    `func.lower(col) == value.lower()`.
  - `find_warehouse_items` substring search escapes `\ % _` with `escape="\\"`.
- Tests: scanning `%` or `_` resolves to nothing; `A01_001` does not match `A01X001`;
  case-insensitivity is preserved; the existing barcode pipeline tests still pass.

**T1.4 Atomic order claim (F-H4, P-2)**
- Change (`queries/orders.py::acquire_order`): one
  `UPDATE … SET owner_user=:u WHERE order_sn=:sn AND (owner_user IS NULL OR owner_user=:u) AND done=false RETURNING order_sn`.
  When 0 rows come back, a follow-up `SELECT` separates the cases:
  - not found → `False`, which the service maps to 404 (unchanged)
  - owned by another operator → `ValueError`, mapped to 409 (unchanged message)
  - done → `ValueError("Order already completed")`, mapped to 409
- Tests: a concurrent claim on PostgreSQL (two sessions) produces exactly one winner; plus 404
  and 409 cases.

**T1.5 Single-gate refresh rotation (F-H5)**
- Change: add `queries.consume_refresh_token(jti)`, which runs
  `DELETE … WHERE jti=:j RETURNING username, expires_at, revoked_at`. `refresh_tokens` uses it
  as the only gate. Expired or revoked tokens are deleted, and the call returns 401.
- Tests: a second refresh with the same token returns 401; the expired and revoked paths still
  return 401.

**T1.6 Period-close counts (F-M1)**
- Change (`queries/outbound.py:114`): `unknown = |inputs − distinct matched content|`,
  computed from `RETURNING OutboundItem.content`.
- Tests: two operators scanning the same label → `outbound = 2`, `unknown = 0`; the duplicate
  input case still works.

**T1.7 Idempotent WS disconnect (F-M10)**
- Change: `ConnectionManager.disconnect` tolerates sockets that are already removed.
- Tests: a send failure followed by a `WebSocketDisconnect`, for a user with 2 sessions, does
  not raise.

**T1.8 One-use tickets via GETDEL (F-M11)**
- Change: add `RedisManager.getdel`; `consume_ticket` uses it. Update `FakeRedisClient` in
  tests.
- Tests: two consumers racing on one ticket → only one succeeds.

**T1.9 List-shaped WS error frames (P-3)**
- Change (`routers/websocket.py`): send `[{"detail": …}]` for the forbidden and
  unknown-command errors. Remove the T0.2 `xfail`.
- Docs: the API.md WS section.

### Step 2: production hardening (`master`)

**T2.1 `APP_ENV` profile and fail-fast checks (A-2, P-1, F-M15)**
- Change: add a `src/settings_guard.py`, or extend `config.py`, run from `lifespan` before
  seeding. Values are `APP_ENV ∈ {development, staging, production}`. With production rules,
  startup refuses if any of these hold:
  - the default or empty admin password
  - CORS `*` or any regex/origins, unless explicitly allowed
  - `MOCK_ORDER_BYPASS` on
  - `DATABASE_URL` missing (no SQLite fallback)
  - `REDIS_URL` without credentials
  - API docs enabled without `EXPOSE_API_DOCS=1`
  - `ALLOW_REGISTRATION` on
  - `RECIPIENT_RETENTION_DAYS > 90`

  `STOCK_LOCATION_MODE` is **not** on this list (A-8).
- Tests: each rule refuses startup with a clear error; development passes.
- Docs: OPERATIONS "Environment profiles"; `.env.example` sets `APP_ENV=development`.

**T2.2 Production compose and packaging (F-C4, F-M16, P-8)**
- Change: add `backend/compose.prod.yaml` with:
  - no published ports for `db` and `redis`, on an internal network
  - Redis `requirepass` from a file secret, and `REDIS_URL` carrying it
  - `file:` secrets for `database_url`, `partner_key`, `admin_password`, `redis_password`
  - a Redis healthcheck and `restart: unless-stopped`
  - `APP_ENV=production`

  Also add `.env.production.example`, and apply P-8 to `pyproject.toml` and the
  requirements export.
- Tests: `docker compose … config --quiet` for both files; the image builds; the container
  starts with a production example config against the test stack.
- Docs: OPERATIONS deployment section, and the secrets table "current setup" column.

**T2.3 Production CORS = none (F-M14, D1.2)**
- Change: with production rules, add no CORS middleware unless origins are explicitly
  configured; never add the implicit localhost regex outside development.
- Tests: no `Access-Control-Allow-Origin` header in production; development is unchanged.

**T2.4 API docs switch**
- Change: `docs_url`, `redoc_url`, and `openapi_url` are `None` unless development or
  `EXPOSE_API_DOCS=1`. Contract tests call `app.openapi()` directly, so they are unaffected.

**T2.5 Registration flag (F-C3, A-3)**
- Change: `ALLOW_REGISTRATION` (default on in development, off in production).
  `/auth/register` returns **403** `{"detail": "Registration is disabled"}` when it is off. The
  path and schema are unchanged. Client-safe ✔.
- Ships with T2.6.

**T2.6 Admin user creation and password reset (A-3, A-3a, A-3b, D4.2)**
- Change:
  - `POST /admin/users {username, password}` creates a **client-scope** user and returns 409
    for duplicates.
  - `POST /admin/users/{username}/password {password}` resets the password, deletes all the
    user's refresh tokens, and closes their WS sessions (T2.7).
  - Both broadcast `users_update` to admins.
  - New models `AdminUserCreate` and `AdminPasswordReset` carry the **dormant**
    `HARDENING(password-min-length)` block, exactly as in D4.2, plus a commented-out test.
  - Admin web: a create-user form and a reset-password action in `users_view.dart`, with new
    `AppState` calls.
- Tests: create, duplicate (409), reset revokes refresh tokens, a non-admin gets 403, and the
  username validator is reused.
- Docs: API.md; OPERATIONS "Dormant hardening switches" (lists tags and
  `grep -rn "HARDENING(" backend/`); a KNOWN_LIMITATIONS entry for the dormant rule.

**T2.7 Close sockets on user delete/reset (F-M9)**
- Change: `ConnectionManager.disconnect_user(username, code=1008)` closes and forgets all of a
  user's sockets. It is called from delete and reset. The v1 client sees `onDone`, reconnects,
  fails to get a ticket (401), fails to refresh, and logs out. That is the intended outcome.
- Tests: the sockets are closed and the registry is cleaned up.

**T2.8 Operator order scope on HTTP (A-9, F-M7)**
- Change: `sync_shopee_orders` returns the caller's own orders for client scope and all orders
  for admin scope. Client-safe ✔, because the body is ignored.
- Tests: an operator never receives another operator's or an unclaimed order in the HTTP body.

**T2.9 `STOCK_LOCATION_MODE` (A-8, A-8a)**
- Change: `STOCK_LOCATION_MODE=single|multi`, default `multi`. Accept both legacy flags as
  deprecated aliases with a warning. Logic is unchanged here; the engine refactor is T4.3.
- Docs: OPERATIONS section renamed "Stock location mode"; `.env.example`.

**T2.10 Live-Shopee guard outside production (A-10)**
- Change: when not in production, refuse startup if `SHOPEE_URL` is the live host, unless
  `ALLOW_LIVE_SHOPEE_IN_NONPROD=1` is set.
- Tests: the guard trips, and the override works.

**T2.11 Recipient retention task (A-10b, D4.1)**
- Change: a background task modelled on `remove_outdated_refresh_task`, controlled by
  `RECIPIENT_RETENTION_DAYS=30` with a daily interval. It deletes
  `shopee.order_recipient_address` rows and nulls `shopee.order_info.note` where:
  - `done_at < now − N`, **or**
  - `done = false AND ship_by < now − N`

  Order SNs and tracking numbers are kept. Each run logs counts only, never values.
- Tests: rows past the boundary are purged, rows within it are kept; both clocks are covered;
  the client and admin parsers tolerate a null `recipient_address`.
- Docs: OPERATIONS "Data retention", covering 30 days (DPP maximum 90), backup retention ≤ 90
  (ideally 30), and the rule that recipient data never goes in logs.

**T2.12 Redact Shopee URLs in logs (F-H9)** *(placed in planning)*
- Change: one helper strips the query string from any URL or exception text before logging in
  `shopee_service.py`. Log the path, status, and Shopee `request_id` only.
- Tests: a simulated `ContentTypeError` with a token in the URL produces log output without
  `access_token` or `sign`.

**T2.13 Login throttling (F-M17, P-4)** *(placed in planning)*
- Change: a Redis failure counter and 429 response for `/auth/login` and `/auth/admin`, plus a
  dummy hash verification when the user is missing. If Redis is down, login is allowed and a
  warning is logged (fail open; don't lock everyone out).
- Tests: the threshold, the reset on success, and the Redis-down behaviour.

**T2.14 Request size limits (P-5)** *(placed in planning)*
- Change: `max_length` / `max_items` on `OutboundCreate`, `PickItemEntry*`, `StockCreate`, and
  the `/outbound/close` body.
- Tests: values over the limit → 422; values at the limit pass.
- Contract: adding `maxLength`/`maxItems` to a request schema narrows the contract, so the
  T0.2 diff check flags it. Update the snapshot **deliberately in this task only**, limited to
  the P-5 limits, and note it in the commit. Real client payloads stay well under the limits.

**T2.15 Step 2 docs sweep**
- Update `docs/API.md` (new admin endpoints, the register flag, the WS error shape), OPERATIONS
  (all of the above), KNOWN_LIMITATIONS #3 (the mode name), and the README quick start
  (`APP_ENV`).

### Step 3: the split (`master` → `dev`; maintenance window)

**T3.1 Version unification (A-7)**
- Change:
  - The version lives in `pyproject.toml` only. `API_VERSION` is read from it at startup (with
    `tomllib`), with an environment override allowed only in development.
  - Add `CLIENT_CONTRACT = 1`, a constant that `/meta` (T4.7) will expose.
  - Decouple `JWT_VERSION` from releases: iss/aud default to `api.bakingholic:<APP_ENV>` and
    `auth.bakingholic:<APP_ENV>`.
  - Bump to `0.4.0`.
- Tests: the version comes from one source; iss/aud differ per environment.
- Note: deploying this is a **forced relogin** (planned in T3.6).

**T3.2 Tracked synthetic seed tooling (A-10)**
- Change: add `backend/scripts/seed_dev/`, covering items, BOMs (standard and marketplace),
  stock in both modes, orders in several statuses, split packages, and tracking. It refuses to
  run under production rules. It uses no real data and is shaped from sandbox structure only.
- Docs: TESTING and OPERATIONS. This replaces the git-ignored `temp/seed_mock_order.py` path in
  the docs.
- Note: whether the data is reliable enough is **your assessment** (A-10a).

**T3.3 CI (P-6)**
- Change: `.github/workflows/ci.yml` runs on PRs to `dev` and `master`. Jobs:
  - lint and unit (with contract tests)
  - integration (PostgreSQL and Redis services)
  - migration gate: empty → head, and last `v*` tag → head
  - `flutter analyze` and `flutter test` for both apps
- Note: enabling required checks and branch protection is a GitHub setting, and therefore
  **your task**.

**T3.4 Release runbook (`docs/RELEASE.md`)**
- Content:
  - release PR checklist and tagging
  - the maintenance window procedure: announce; operators finish work; back up the database,
    Redis, and `data/keys`; deploy; migrate; smoke test (login, sync, claim, pick, scan,
    close); tell operators to tap *retry* or log in again
  - rollback by redeploying the previous tag and running `alembic downgrade` to its revision
  - a per-release "contract v1 untouched" sign-off

**T3.5 Create `dev` and tag** *(needs go-ahead; your repository settings)*
- I prepare the commands; you run or approve them. Tag `v0.4.0` on `master`, create `dev` from
  it, and push both.
- You then switch the remote default branch to `dev` and set branch protection.

**T3.6 Production window #1** *(you run it; runbook from T3.4)*
- Deploy `v0.4.0` (T1.x, T2.x, T3.1). Every device logs in again (A-7). Rotate the admin
  password to a file secret.

### Step 4: performance and inventory integrity (`dev`)

**T4.1 Stop blocking the event loop (F-H1)**
- Change:
  - `get_current_user` and `require_admin` become plain `def`, so FastAPI runs them in its
    threadpool.
  - Async routes and services call sync queries via `run_in_threadpool` / `asyncio.to_thread`.
  - Argon2 work (`register`, `unlock`, admin create/reset) moves to a thread.
  - The WS router's user lookup and `ConnectionManager._get_data` run in a thread.
- Tests: an async test asserts that the event loop stays responsive while a slow fake query
  runs.

**T4.2 Unit of work (F-M12)**
- Change: one session per service operation (a context manager passed down, or a
  `UnitOfWork`). Query functions accept a session. WS events are published **after commit**.
  Do this incrementally: picks and stock first, then the rest.
- Tests: on failure, nothing is half-applied (pick plus stock).

**T4.3 Inventory transaction integrity (F-H6, A-4, D1.4.2, D4.3 rules 1–8, F-M8)**
- Migration (expand):
  - `orders.pick_stock_allocations (id, pick_entry_id FK, sku, location, qty, created_at)`
  - nullable structured columns on `warehouse.stocks_log`: `sku, location, delta, before,
    after, reason, actor, ref_type, ref_id`
  - merge duplicate `(sku, location)` rows, then add a unique index on
    `(sku, coalesce(location, ''))`
- Engine:
  - Add a `LocationPolicy` with `MultiLocationPolicy` and `SingleLocationPolicy` (§8 of the
    stock discussion).
  - `update_or_move_stock` and pick deduction are rewritten on top of it.
  - Remove `get_or_merge_stock` and the duplicated mode branches.
- Behaviour:
  - Deduction order: the item's default location first, then other bins by `location`
    ascending.
  - Allocations are written per bin. A `pick_shortfall` log row records any unmet quantity.
  - Split on assign uses FIFO of deducted quantity.
  - Delete restores from allocations, for both unassigned and assigned entries. In `multi`
    mode stock goes back to the original bin (recreated if needed); in `single` mode to the
    current sole location. The actor is the deleting user, including an admin.
  - Unassign leaves stock unchanged.
  - Log reasons: `adjust_set`, `adjust_add`, `transfer_out`, `transfer_in`, `pick`,
    `pick_shortfall`, `pick_restore`, `mode_merge`.
  - Lock order: the entry, then its allocations, then stock rows `ORDER BY sku, location FOR
    UPDATE`.
- F-M8: `POST /pick-items` with an `order_sn` requires an existing order owned by the caller
  that is not done; otherwise 404/409 (the client treats non-200 as failure). Assign requires
  an active order.
- Maintenance command: `scripts/stock_merge_single.py` (A-8b) merges all multi-row SKUs when
  switching to `single`.
- Tests: parametrized **per mode**. On PostgreSQL: concurrent picks on one SKU (no lost
  update), restore after shortfall (no phantom stock), split then delete restores the right
  amounts, restore to a recreated bin, and the merge command.
- Docs:
  - OPERATIONS "Inventory": the D1.4.2 note text from the stock discussion §7, mode switching,
    and the merge command
  - KNOWN_LIMITATIONS #5 updated
  - ARCHITECTURE "Inventory"

**T4.4 Q4 cutover command (D5)**
- Change: `scripts/clear_open_pick_entries.py`. It deletes all pick entries **without
  restoring** stock, prints a count, and logs one `StocksLog` row with reason
  `cutover_clear`. It requires a `--confirm` flag.
- Runbook: run it in the production window that ships T4.3, after operators have finished
  their open picks.

**T4.5 Order response and fan-out efficiency (F-H2, F-M13, F-M5)**
- Change:
  - Batch-load items and BOMs for all orders in one pass, with a per-request BOM expansion
    cache.
  - Build each audience payload once.
  - Compute scope-independent payloads (`stocks_update`) once per broadcast.
  - Pass the scope in, so there is no per-recipient user lookup.
  - Fill `split_up`, `shipping_carrier`, and `done_at`.
- Tests: the query count for N orders is bounded (SQLAlchemy event counter); the payload is
  unchanged apart from the newly filled fields.

**T4.6 Datetime offsets (F-M6)**
- Change: serialize all API and WS datetimes as UTC with a `Z`. Use a shared Pydantic type, or
  treat naive values as UTC. A `timestamptz` migration is optional and goes in the backlog.
- Tests: the contract test checks that the format parses with Dart-compatible ISO-8601 (`Z`
  suffix), and the admin app displays local time.

**T4.7 `GET /meta` (A-5, A-5a)**
- Change: public, returning only non-sensitive fields: `{api_version, client_contract: {min:1,
  max:1}, app_env, stock_location_mode, features}`. No secrets, no hostnames.
- Docs: API.md.

**T4.8 Sync completeness and status codes (F-M2, F-M3, F-M4)**
- Change:
  - Also refresh details for locally active orders outside the window.
  - Update `ship_by`, items, and recipient for existing orders. Do not recreate recipient rows
    that retention has purged (A-10b).
  - Failed chunks prevent `mark_synced`.
  - Upstream failure → 502; circuit open → 503. Client-safe: the client only checks for 200.
- Tests: a cancelled old order leaves the active list; a partial failure doesn't mark the sync
  done.

### Step 5: admin API cleanup (`dev`)

- **T5.1** `cfg_token` moves from the query string to an `X-Config-Token` header (F-M18). Admin
  web is updated.
- **T5.2** Pagination for `/admin/history/*` (limit/offset or cursor), with admin web updates.
- **T5.3** Dead code removal: `barcode_service`, the `resolve_standard_bom(_internal)` chain,
  `pick_item_service.merge_or_create_pie`, `get_all_warehouse_items`, `get_all_stocks_data`,
  `ShopeeOrderCreate`, and `PickItemEntryLog`. Dropping that table needs a migration; ask
  first.
- **T5.4** Small fixes:
  - nginx `pick_items` → `pick-items`
  - `/admin/export/scans` summary text
  - `/admin/bom/tree` `qty ≥ 1` validation
  - BOM headers N+1
  - response models for the BOM routes

### Steps 6–8: v2 (V2_SPEC, V2_DELTA D1–D4, V2_SERVER_ADDRESS)

Precedence for these steps: **V2_DELTA > this plan > V2_SPEC**. Step 6 is the device-day
critical path and ships as backend **v0.6.0** plus client app **2.0.0**. Step 7 (Vue admin) and
step 8 (device control) follow over normal releases and OTA. Branches: one feature branch per
task (or a small group) off `dev`, for example `feat/T6.2-sessions`.

```mermaid
flowchart TD
  T60["T6.0 docs + A-5 correction"] --> T61["T6.1 contract + OpenAPI harness"]
  T61 --> T62["T6.2 sessions (sid, PG)"]
  T61 --> T63["T6.3 /v2 client surface + version gate"]
  T62 --> T64["T6.4 /v2 WebSocket"]
  T63 --> T64
  T63 --> T65["T6.5 OTA endpoints + publish script"]
  T62 --> T66["T6.6 device registration (pending)"]
  T63 --> T66
  T64 --> T67["T6.7 v0.6.0 release prep"]
  T65 --> T67
  T66 --> T67
  T63 --> T610["T6.10 Android skeleton + CI"]
  T610 --> T611["T6.11 network, auth, profile"]
  T611 --> T612["T6.12 updater"]
  T611 --> T613["T6.13 device identity"]
  T612 --> T614["T6.14 OTA rehearsal"]
  T613 --> T614
  T65 --> T614
  T66 --> T614
  T614 --> DD["T6.16 device day (maintainer)"]
  T67 --> DD
  T611 --> T615["T6.15 client parity, rebuilt (Delta 5)"]
  T67 --> S7["Step 7: Vue admin, rebuilt (Delta 5)"]
  T623["T6.21–T6.23 login requests"] --> T81["T8.1 approve, revoke"]
  T81 --> T84a["T8.4a device logout, assignment"]
  T84a --> T86["T8.6 console device actions"]
  T84a --> T87["T8.7 Android switch"]
  DD --> T82["T8.2 device token, update endpoints"]
  T82 --> T85["T8.5 device config"]
  T85 --> T84b["T8.4b update_now, refresh_config, audit"]
  T85 --> T83["T8.3 QR enrollment"]
  T84b -.-> T83
  T620["T6.17–T6.20 picking"] --> T91["T9.1 task model, stock paths"]
  T91 --> T92["T9.2 task routes, tasks_update"]
  T92 --> T93["T9.3 console Tasks"]
  T92 --> T94["T9.4 Android Tasks"]
```

Hard ordering constraints:

- T6.1 comes first: every later backend task runs the v1 **and** v2 contract checks.
- T6.2 makes `sid` required. It forces **one operator relogin**, in the v0.6.0 window (D4 Q24).
- The device day (T6.16) needs: v0.6.0 deployed (T6.7), a published first APK (T6.5), and a
  rehearsal passed on the emulator **and** the spare MT67 with the **signed release** APK
  (T6.14).
- Feature parity (T6.15) is not a device-day gate (V2-7). Whatever is missing on the day ships
  later over OTA, and operators use v1 for it meanwhile.
- **Delta 5 (2026-11-23):** the device day is postponed. Client parity (T6.15) and the Vue
  admin (step 7) come first, and both are **rebuilt for better UX, not ported** from Flutter
  (Q26, Q27). The per-screen loop and the order between them are Q28/Q29.

### Step 6: dual-contract backend v0.6.0 and the first v2 client (`dev`)

**T6.0 Commit the v2 planning docs and correct A-5** *(needs go-ahead)*
- Goal: get V2_SPEC, V2_DELTA, V2_SERVER_ADDRESS, this step, the CLAUDE.md planning flow and
  KNOWN_LIMITATIONS #10 into version control.
- Change: docs only.
  - KNOWN_LIMITATIONS #8: the `/v2` rule changes from "for the changed operations only" (A-5)
    to "mirror the operator-client surface" (V2-5 + D1).
  - §5 backlog: the "Client v2" bullet points at Step 6 instead.
- Accept: `git status` clean apart from the maintainer's own files.

**T6.1 Contract and OpenAPI harness for two surfaces (Q14, spec §10.2)**
- Change:
  - `build_contract(app, operations)` takes the operation list (and the WS model map), so v1
    and v2 share one implementation.
  - The `CLIENT_OPERATIONS` constant stays the v1 list; `CLIENT_V2_OPERATIONS` is added
    (initially empty).
  - New `tests/test_client_contract_v2.py` + `tests/contracts/client_v2.json`. Additive-only,
    like v1. Regenerating is allowed but must be deliberate: the test prints the diff.
  - Committed OpenAPI exports `backend/openapi/v2.json` (paths under `/v2`) and
    `backend/openapi/admin.json` (`/admin/*`, `/auth/admin`, and the root paths the admin app
    uses). `tests/test_openapi_exports.py` fails when `app.openapi()` and the files differ;
    `--write` regenerates them.
- Tests: the harness itself. The v1 snapshot is unchanged byte for byte.
- Docs: TESTING.md (two contracts, the export files, how to regenerate).
- Accept: the v1 suite and `client_v1.json` are untouched.

**T6.2 Sessions in PostgreSQL, `sid` required, instant revocation (Q19, Q24, Q10, D3.2, D4.2)**
- Migration (additive):
  - `auth.sessions (id PK = sid, username FK, device_id NULL, created_at, last_seen_at,
    revoked_at NULL, ip_address, agent)`. `device_id` gets its FK in T6.6.
  - `auth.refresh_tokens.session_id` FK → sessions `ON DELETE CASCADE`.
  - Existing refresh rows are deleted in the migration. Everyone logs in once (Q24); the
    downgrade removes the column and the table.
- Tokens:
  - Login creates a session. Access and refresh tokens carry `sid`, added to the `require` list
    in both `jwt.decode` calls.
  - Refresh rotation keeps the `sid`. Logout deletes the session (and its refresh rows by
    cascade).
- `get_current_user`: one query loads the user **and** a live session (`revoked_at IS NULL`).
  Missing → 401, as for a deleted user today. `last_seen_at` is written at most once per 60 s
  per session (P-16). `ip_address`/`agent` are written at login (SYSTEM_REFERENCE §14.3).
- WS:
  - The ticket value becomes `{username, sid}` (JSON in the same Redis key).
  - The handshake checks the session.
  - `ConnectionManager` stores `sid` per socket and gains `disconnect_session(sid, code=1008)`.
- Revocation entry points, each in **one transaction**, then sockets closed:
  - logout;
  - password reset (all of the user's sessions);
  - user delete;
  - new admin endpoint `POST /admin/users/{username}/logout` ("log out everywhere", P-19).
- Expired sessions are removed by the existing refresh-cleanup task (P-18).
- Tests (unit + PostgreSQL):
  - a revoked session gets 401 on the next request, and its refresh token fails too;
  - a token without `sid` → 401;
  - a session's sockets close with 1008, while the same user's other sessions stay;
  - `last_seen_at` throttling;
  - migration round trip.
  - The v1 contract and WS contract suites pass unchanged (the login response shape does not
    change).
- Docs:
  - SYSTEM_REFERENCE §4.1, §5, §14.2, §14.3;
  - API.md (new admin endpoint);
  - RELEASE.md (v0.6.0 window: one relogin);
  - KNOWN_LIMITATIONS #8 deploy note.
- Accept: an admin "log out everywhere" puts a v1 device on its login screen within one
  request, verified with the v1 client on the emulator.

**T6.3 `/v2` operator-client surface and version gate (V2-5, D1, P-10, P-11)**
- Change:
  - `src/routers/v2/` registers the client operations one by one with `add_api_route`, reusing
    the existing endpoint functions. Operations:
    - `POST /v2/auth/login`, `/refresh`, `/logout`, `/ws-token`;
    - `POST /v2/outbound`;
    - `POST /v2/pick-items`, `/{id}/assign`, `/unassign`, `DELETE /v2/pick-items/{id}`;
    - `GET /v2/shopee/orders`, `POST /v2/shopee/orders/acquire`;
    - `GET /v2/items/find`;
    - `POST /v2/stocks/update`;
    - `GET /v2/meta`.
  - Not mirrored: register, JWKS (Q11), and every admin operation.
  - Tags are prefixed `v2 · `.
  - **Version gate** dependency on the `/v2` router:
    - `X-Client-Version` (integer) is required; missing or malformed → 400.
    - Below `min_supported_version_code` from the published `latest.json` (T6.5; no file → no
      minimum) → **426** `{detail, min_supported_version_code}`.
    - `/v2/meta`, `/v2/client/*` and `/v2/device/register` are exempt, because a client that
      is too old must still find its update.
  - `config.CLIENT_CONTRACT_MAX = 2`; `/meta` reports `{min: 1, max: 2}`.
  - Fill `CLIENT_V2_OPERATIONS` and write `client_v2.json`.
- Tests:
  - each v2 operation answers the same as its v1 twin;
  - gate: 400, 426 and pass, with the exempt paths staying open;
  - `/meta` max = 2;
  - the v1 snapshot is unchanged.
- Docs: API.md "v2" section; SYSTEM_REFERENCE new §10A "Client contract v2"; ARCHITECTURE
  "Backend layers" (the v2 router reuses handlers and services).
- Accept: both contract suites pass; `openapi/v2.json` is committed.

**T6.4 `/v2` WebSocket (spec §3.2, P-9)**
- Change:
  - `WS /v2/ws?token=<ticket from /v2/auth/ws-token>` plus the `X-Client-Version` handshake
    header.
  - Sockets are tagged `contract = 2` in `ConnectionManager`.
  - v2 frame: `{"type", "data", "ts"}`, where `data` is the same list of objects and `ts` is
    the UTC send time.
  - Payloads are still built once per audience; only the envelope differs per contract.
  - v2 handshake errors: accept, then close with **4401** (bad, used or expired ticket, or
    revoked session) or **4426** (client too old).
  - The v1 `/ws` is unchanged (HTTP 403 before accept).
  - Commands as in v1 (`get_items`, `get_shopee_orders`, `get_stocks`).
- Tests:
  - a v1 event reaches v2 sockets and the reverse;
  - one payload build per audience per broadcast (call counter);
  - close codes;
  - `test_ws_contract_v1.py` unchanged and green.
- Docs: API.md WS section, SYSTEM_REFERENCE §8 (contract column).

**T6.5 OTA endpoints and the release publishing script (Q5, D1, P-15)**
- Change:
  - New config key `CLIENT_RELEASES_DIR`, default `data/releases/client`, mounted in
    `compose.yaml` like `data/keys` (`${RELEASES_VOLUME:-./data/releases}:/app/data/releases`).
  - `GET /v2/client/latest`: public; `latest.json` →
    `{version_code, version_name, apk_url, sha256, min_supported_version_code, notes}`, or
    404 if nothing is published yet.
  - `GET /v2/client/apk/{version_code}` (int path parameter, so no traversal): `FileResponse`
    of `orderchecker-<version_code>.apk`, `application/vnd.android.package-archive`.
  - `scripts/publish_client_release.py <apk> --version-code N --version-name X
    [--min-supported M] [--notes ...] [--confirm]`:
    - copies the APK in and computes the SHA-256;
    - writes `latest.json` atomically (temp file + rename);
    - refuses a `version_code` that is not higher than the current one;
    - dry run without `--confirm`.
  - Older APKs stay on disk. A rollback is a **new** higher `version_code` built from older
    code, because Android refuses downgrades.
- Tests:
  - latest with and without a file;
  - APK download headers and an unknown version → 404;
  - script: hash, atomic write, refusal of a lower version, dry run;
  - the version gate reads the minimum from `latest.json`.
- Docs: OPERATIONS "Publishing a client release"; RELEASE.md (APK steps, with
  `apksigner verify` against the recorded fingerprint, spec §12.4); `.env.example` (new key).

**T6.6 Device registration, minimal (W5(a), spec §4A.2 device-day requirement, P-12)**
- Migration (additive): `auth.devices (id, label NULL, model, android_version,
  app_version_code, public_key UNIQUE, status 'pending'|'active'|'revoked', token_hash NULL,
  current_user NULL, enrolled_at, last_seen_at)`; FK `sessions.device_id → devices.id`.
- `POST /v2/device/register` (user access token required):
  - body: `{public_key (SPKI, base64), model, android_version, app_version_code, signature}`;
  - `signature` = ECDSA P-256 over the caller's `sid`, made with the Keystore key; verified
    with `cryptography`;
  - upserts by `public_key`: a new device is `pending`; `revoked` stays revoked (403);
  - binds the caller's session to the device.
- Every gated `/v2` request from a session with a device updates `last_seen_at` and
  `app_version_code` (from `X-Client-Version`), throttled like T6.2. This is the proof that OTA
  reached each device.
- `GET /admin/devices` (read-only list: status, current user, model, Android version, app
  version, last seen). Approve, revoke and enrollment come in step 8.
- Tests:
  - bad signature → 400;
  - re-registration is idempotent;
  - a revoked device stays revoked;
  - a session is bound;
  - app version updates.
- Docs: API.md, SYSTEM_REFERENCE §4.1 / §10A.

**T6.7 v0.6.0 release prep**
- Change:
  - backend version `0.6.0`;
  - RELEASE.md "v0.6.0" window:
    1. back up;
    2. deploy;
    3. migrations;
    4. create `data/releases/client`;
    5. publish APK 2.0.0 (T6.5 script);
    6. expect one relogin on the v1 devices;
    7. smoke test v1 (log in, claim, pick, delete);
    8. smoke test `/v2/meta` and `/v2/client/latest` from a laptop.
  - Bring SYSTEM_REFERENCE, ARCHITECTURE, API, OPERATIONS and KNOWN_LIMITATIONS #3 (OTA now
    exists) and #8 up to date.
- Accept: §1.3 definition of done; migration gate `v0.5.0 → head`; both contract suites; full
  integration suite.

**T6.10 Android project skeleton and CI (V2-1, Q7, Q12, Q18, spec §12.4, P-13, P-14)**
- Change:
  - Create `frontend/client-android/` with the Gradle wrapper, Kotlin + Compose (BOM) and a
    single `app` module (packages per feature, not one global state).
  - `applicationId`/`namespace` `com.bakingholic.orderchecker`; `minSdk 30`, `targetSdk 37`;
    versions in `gradle.properties` (`oc.versionCode=1`, `oc.versionName=2.0.0`).
  - Release signing from `keystore.properties` or the `OC_*` environment (spec §12.4). Debug
    uses `.debug` and `-debug` suffixes.
  - **`INTERNET` in the main manifest** (KNOWN_LIMITATIONS #10).
  - `network_security_config.xml`: cleartext only for `192.168.1.50`.
  - `.gitignore`: `*.p12`, `*.jks`, `*.keystore`, `keystore.properties`, `local.properties`.
  - API models generated from `backend/openapi/v2.json` (P-14).
  - CI job `android` (`setup-java`, Gradle cache): `./gradlew lint testDebugUnitTest
    assembleDebug assembleRelease`. The release build in CI is **unsigned** (no key in CI yet,
    spec §12.7), so a CI-only flag skips the signing config.
- Tests: one unit test per package to start; lint clean.
- Docs: TESTING.md (Android commands), README (the new app), `frontend/client-android/README.md`
  (build, sign, versions).
- Accept: you build a signed release APK locally from a clean checkout following the README,
  and `apksigner verify --print-certs` shows the recorded fingerprint.

**T6.11 Network, auth and server profile (spec §4.5, V2_SERVER_ADDRESS §4.2 stage 1, Q11, backlog items)**
- Change:
  - **Server profile** `{primary, fallback?, serviceToken?}`, stored in DataStore. The default
    is the stage-1 profile `http://192.168.1.50:8000`, no fallback.
  - The address-switch rule (§4.2) is implemented and unit-tested now, even though stage 1 has
    no fallback, so stage 2 needs only a new profile.
  - Hidden settings: a 5 s long-press on the version label, then a PIN from local build config
    (P-13). From there: edit the profile, show the device id and app version, "check for update
    now".
  - OkHttp client:
    - `X-Client-Version` on every request;
    - query parameters URL-encoded;
    - 401 → one refresh (shared in flight) and one retry, then logout;
    - 426 → the update screen;
    - optional `CF-Access-*` headers from the profile.
  - Tokens are encrypted with an Android Keystore AES-GCM key and stored in DataStore. No local
    JWKS verification (Q11): only `exp` is read, to refresh early.
  - Login and logout. Logout clears orders, picks and caches. No Register button.
  - WS client for `/v2/ws`:
    - parses `type` first;
    - unlimited backoff (1 s → 30 s cap, with jitter);
    - reconnects on network change;
    - on 4401 refreshes the ticket once, then logs out; on 4426 shows the update screen.
  - Reads `/v2/meta` (location-mode UX).
- Tests (unit): the switch rule, refresh concurrency, the 426 and 401 paths, backoff, frame
  parsing, token storage round trip.
- Docs: the app README (profile, hidden settings).

**T6.12 OTA updater (spec §4.4, §11.2, §12.5) — critical path**
- Change: a separate `updater` package with no dependency on login state.
  - Checks:
    - **first thing at app start**, before the login screen;
    - on resume;
    - `WorkManager` periodic work (≥ 15 min);
    - "check now" in hidden settings.
  - It tries every address in the profile.
  - Download to app cache, then verify before installing:
    1. the SHA-256 against `latest.json`;
    2. `getPackageArchiveInfo` with `GET_SIGNING_CERTIFICATES`: the same package, the same
       signer digest as the installed app, and a higher `versionCode`.
  - Install through a `PackageInstaller` session. If "install unknown apps" isn't granted,
    open the Settings page for it with a one-line explanation.
  - Below `min_supported_version_code` (or on a 426): a blocking update screen. Otherwise a
    banner with "Update" and "Later".
  - Install results are reported in the UI (success shows the new version after restart;
    failures show the reason).
- Tests (unit):
  - version compare;
  - hash mismatch rejected;
  - signer or package mismatch rejected;
  - blocking vs optional decision;
  - no network → no crash and a retry later.
- Accept: on the API 30 emulator, build N updates itself to N+1 published with the T6.5 script.

**T6.13 Device identity and registration (spec §4A.1–4A.2, T6.6)**
- Change:
  - On first start, generate an EC P-256 keypair in the Android Keystore (non-exportable).
  - After every login, call `POST /v2/device/register` with the public key, model,
    `Build.VERSION.RELEASE` and `versionCode`, signing the `sid` from the access token.
  - Show the registration status in hidden settings.
- Tests: the signature payload, and idempotent retries when offline.
- Accept: both rehearsal devices appear as `pending` in `GET /admin/devices`.

**T6.14 OTA rehearsal (Q17, spec §11.3)** *(agent on the emulator, maintainer on the spare MT67)*
- Run with **signed release APKs only** (KNOWN_LIMITATIONS #10), against a dev backend on the
  LAN profile.
  1. Install 2.0.0 (`versionCode 1`) with `adb`. Grant "install unknown apps"
     (`adb shell appops set com.bakingholic.orderchecker REQUEST_INSTALL_PACKAGES allow`, or
     through Settings).
  2. Log in; the device shows as `pending`.
  3. Publish `versionCode 2` and update. Then publish `3` with `--min-supported 3` and check
     the blocking update screen.
  4. Updater without a session: log out (or build a variant with login disabled), publish
     `4`, and update from the login screen.
  5. Negative cases: a wrong `sha256` in `latest.json` is rejected, and so is an APK signed
     with the debug key.
  6. On the MT67 only:
     - note any Play Protect prompt;
     - note the wedge suffix (Enter or Tab);
     - scan into a v2 field;
     - note model and Android build.
- Accept: every step passes on both targets, and the results are recorded in §7.

**T6.15 Feature parity, rebuilt (W4, spec §4.3, KNOWN_LIMITATIONS #4, V2_DELTA Delta 5)** —
before the device day (Q27). Screens are designed for better UX, not copied from Flutter (Q26).
Each sub-task:
- starts with a screen brief in `docs/V2_UX.md` that you approve (Q28);
- has unit tests;
- is **done** when its functional checklist below is covered and you have accepted the UX on
  the emulator.

Later UX rounds ship over OTA. The lists below are the **v1 functional inventory**: what must
stay possible. They are not a layout.
- T6.15a scan input component: keyboard wedge, a focused field that submits on the configured
  suffix, focus restored after every action; no soft keyboard.
- T6.15b Orders · Inbound (**superseded** by T6.17–T6.20, V2_DELTA Delta 12):
  - scan an order (`^\d{6}`) → acquire (404 → sync and retry once) → select it;
  - scan SKUs and quantity → pick;
  - assign, unassign, delete;
  - whole-card scrolling;
  - the over-quantity warning compares resolved SKUs.
- T6.15c Orders · Outbound: scan a label, history with a tag filter (**superseded**: built in
  T6.20).
- T6.15d Item finder (round 1 planned below, "Stock and map").
- T6.15e Stocks (rebuilt as guided actions, planned below, "Stock and map").

#### Stock and map (T6.15e, T6.15d, T6.25, T6.26; V2_STOCK_SPEC, V2_STOCK_DELTA)

> **2026-12-04: T6.15d, T6.25 and T6.26 are superseded by step 13** (Finder tray and cluster
> map, [FINDER_MAP_SPEC.md](FINDER_MAP_SPEC.md), V2_STOCK_DELTA rounds 3–9). Kept below as
> history; T6.15e stays as built.

Precedence: V2_STOCK_DELTA > this plan > V2_STOCK_SPEC > WAREHOUSE_MAP_SPEC. Order: T6.15e and
T7.13 (briefs written together), then T6.15d, then T6.25 → T6.26. Designed for `single` mode
first; `multi` stays tested.

**T6.15e Stockkeeping, guided actions (S1, S2, S11)**
- Goal: DELTA R1.2: Receive, Count, Move as scan location → scan item → quantity → confirm.
- Refs: S1, S2, S11, R1.2; V2_UX problems C11, C12.
- Change: the guided flow with a "task" mode (blind, locked), shared with T9.4; `single` mode
  confirms the known location; the confirm step shows before → after; the v1 form and its stock
  list leave Stockkeeping (the list goes to Finder, T6.15d).
- Tests: each action in both location modes; a wrong item or location refused in task mode; a
  first location for an item without one.
- Docs: V2_UX brief first (Q28), client-android README.
- Accept: emulator, your UX acceptance.

**T6.15d Finder round 1**
- Goal: SPEC §3.2: the item card with bins and quantities from the stock snapshot, bin lookup,
  the stock list as the empty state.
- Refs: V2_UX §3.1 (F2, F3), C13.
- Change: Android only; no backend change.
- Tests: card from the snapshot, bin lookup, live updates.
- Docs: V2_UX brief (shares the item card with T7.13).
- Accept: emulator, your UX acceptance.

**T6.25 Map backend and layout tools (S3–S7)**
- Goal: serve the layout with its location rule.
- Refs: WAREHOUSE_MAP_SPEC §5–§6, §8; SPEC §4; DELTA R1.3.
- Change: the converter writes `bins: []` and a `locationRule` (`exact` today); samples to a
  fixture; `GET /v2/layout` (operator and admin, ETag / 304) from read-only `data/warehouse/`
  merging `room-bins.json`; `WAREHOUSE_MAP` in `/v2/meta` features; `POST /v2/events` as log
  lines; v2 snapshot and OpenAPI.
- Tests: the layout validation (cells in the grid, connector ids exist, no prefix in two rooms,
  no `room-bins.json` id missing from the layout); ETag / 304; flag off; events logged.
- Docs: OPERATIONS (volume, flag), API, `tools/warehouse-layout/README.md`.
- Accept: `client_v1.json` byte-identical; the converter re-run reproduces the committed JSON.

**T6.26 Android map**
- Goal: WAREHOUSE_MAP_SPEC §7, §9 with DELTA R1.3.
- Refs: S5, S10.
- Change: layout cache with ETag; the `exact` and `prefix` matchers; the Compose map (floors,
  rooms, walls, tap sheet with stock from the snapshot); the route from Picking (nearest-first
  Dijkstra, stairs or lift); "Show on map" on the Finder card; the hidden-settings switch; events.
- Tests: both matchers; the spec's three reference routes (with the fixture bins and `prefix`);
  offline from cache; flag off → no entry points.
- Docs: V2_UX brief, client-android README.
- Accept: emulator now; the floor **trial** when v2 is on the floor (T6.16).
- T6.15f Account and the connection banner.

#### Picking simplification (T6.17–T6.20, T6.24; V2_PICKING_SPEC, V2_PICKING_DELTA)

Picks go straight into an order, and unassigning returns stock. Precedence: V2_PICKING_DELTA >
this plan > V2_PICKING_SPEC. Replaces "assign, unassign, delete" in T6.15b. Order: T6.17 → T6.18 →
T6.19 → T6.20 → T6.24 (T6.21–T6.23: login requests). v1 routes and `client_v1.json` stay unchanged.

**T6.17 Stock engine: partial restore, order lock, strict stock**
- Goal: pick into and remove from an order with correct stock under concurrency.
- Refs: SPEC §4.2–4.3, P2–P7; Q62, Q64, Q73; DELTA R1.5.
- Change: `restore_pick_quantity` (shortfall first, newest allocation first); `pick_for_order` and
  `unassign_from_order` that lock the order row first and merge duplicate rows (P6);
  `delete_user_by_username` locks the worker's orders first; `STOCK_STRICT` (default `0`) for
  every pick, v1 included; `/meta` `features.strict_stock`.
- Tests: SPEC §8 engine and races, in both location modes × both strict values.
- Docs: `.env.example`, OPERATIONS, SYSTEM_REFERENCE §7.5–7.6, KNOWN_LIMITATIONS #14.
- Accept: no migration; v1 tests unchanged; PostgreSQL races pass.

**T6.18 `/v2` order picks and operator-only order work**
- Goal: the v2 API of SPEC §4.1, closed to admins.
- Refs: Q59–Q61, Q69, Q75.
- Change: `POST /v2/shopee/orders/{order_sn}/picks` and `…/picks/unassign`; the four `/v2/pick-items`
  operations removed; claim, pick, unassign and outbound answer 403 to admins in v2;
  `client_v2.json` and `openapi/v2.json` regenerated.
- Tests: every row of SPEC §4.2 over HTTP; 404 on the removed paths; 403; v1 unassign still moves
  to the pool.
- Docs: API, SYSTEM_REFERENCE §6, §10A.
- Accept: `client_v1.json` byte-identical.

**T6.19 Release script and seed scenario**
- Goal: free pool rows at v1 retirement, and test the app with realistic data.
- Refs: SPEC §4.5, §6; Q66, Q72.
- Change: `scripts.release_unassigned_picks` (count, `--confirm`); `seed_dev --scenario picking`.
- Tests: the script restores pool rows only; the scenario is idempotent and removable.
- Docs: OPERATIONS, SYSTEM_REFERENCE §11.

**T6.20 Android: Picking (Input, List) and Outbound screens**
- Goal: the client of mock r2.
- Refs: SPEC §5, DELTA rounds 3–5 (Q63, Q70, Q71, Q76–Q79).
- Change: Home with Picking, Outbound, Stockkeeping, Finder; Input (Order: scan box; Item: SKU,
  quantity, Submit, the order's card); List (scan/type search incl. tracking number, expanded
  cards, *Picked · n* collapsed at the bottom); tap a line → select + Remove → Unassign dialog;
  selection cleared when the order leaves the list; warnings for extra SKUs; pool code removed.
- Tests: `OrderLogicTest`, a controller test (no order, order leaves, 409, warnings).
- Docs: V2_UX, SYSTEM_REFERENCE §12, V2_DEVICE_DAY_TODO (rebuild the APKs).
- Accept: `lint`, unit tests and both builds pass; checked on the emulator against the T6.19 data.

**T6.24 Closes reach operators**
- Goal: an order completed by a close, or dropped by a sync (Q83), leaves its owner's list at once.
- Refs: DELTA rounds 8–9 (Q81, Q83).
- Change: period close and sync auto-close send `shopee_orders_update` to the claimers of the
  orders they completed; close response unchanged.
- Tests: owners per close (PostgreSQL), frames per owner, also after a partial sync.
- Docs: SYSTEM_REFERENCE §7.1, §7.7, §8.
- Accept: `client_v1.json` byte-identical.

#### Login requests (T6.21–T6.23, T7.12; V2_LOGIN_REQUEST_SPEC, V2_LOGIN_REQUEST_DELTA)

A worker asks from the login screen, an admin approves in the console. Precedence:
V2_LOGIN_REQUEST_DELTA > this plan > V2_LOGIN_REQUEST_SPEC. Order: T6.21 → T6.22 → T6.23 and T7.12
(either order). After T6.18, which changes the same v2 snapshot. `client_v1.json` stays unchanged.

**T6.21 Login request store and service**
- Goal: the state machine of SPEC §3 under the rules of SPEC §4.
- Refs: L1–L4, L7, L8; P-22; DELTA R1.2.
- Change: `login_request_mgr` (Redis, atomic transitions, TTLs, limits, nonces); a service that
  verifies the device signature and status, re-checks the user on collection and ends in
  `get_tokens`; the new session is bound to the device.
- Tests: every transition; approve/approve, approve/cancel and collect/collect races; bad, replayed
  and wrong-key signatures; unknown, revoked device; unknown and admin username; user deleted or
  reset in between; expiry of both windows; limits; Redis down → 503.
- Docs: SYSTEM_REFERENCE §4–5, OPERATIONS, `.env.example`.
- Accept: no migration; no token in a log line or stored value.

**T6.22 Routes and contract**
- Goal: the endpoints of SPEC §3.
- Refs: L5, L6; P-11.
- Change: three gated `/v2/auth/login-requests` operations; three `/admin/login-requests`
  operations; an admin-only WebSocket message `login_requests_update`; `client_v2.json`,
  `openapi/{v2,admin}.json` regenerated.
- Tests: HTTP flow end to end; 403 for non-admins; operators never receive the message.
- Docs: API, SYSTEM_REFERENCE §6, §10A.
- Accept: `client_v1.json` byte-identical.

**T6.23 Android: ask for approval**
- Goal: enable the login screen's button (V2_UX §2.7).
- Refs: L1, L3, L4, L6.
- Change: signed create, poll and cancel; waiting view (code, countdown, Cancel); denied, expired
  and unregistered-device messages; success continues like a password login. Leaving cancels.
- Tests: poll state machine, cancel, expiry, network loss while waiting.
- Docs: V2_UX, SYSTEM_REFERENCE §12.
- Accept: emulator end to end with the console; a new install gets a clear message.

**T6.16 Device day** *(maintainer, runbook in RELEASE.md written by T6.7)* — **postponed**
(Delta 5). Checklist: [V2_DEVICE_DAY_TODO.md](V2_DEVICE_DAY_TODO.md) (archived). This round pilots one
device (Q20).
1. Back up the devices' state (nothing to keep apart from v1, which stays installed).
2. Per device:
   1. `adb install` the published 2.0.0 (or newer) APK;
   2. grant "install unknown apps";
   3. open the app: the update check runs first;
   4. log in, and confirm `pending` in `GET /admin/devices`.
3. One real OTA to a dummy build on both devices.
4. Record per device: model, Android build, wedge suffix, Play Protect behaviour.
5. Operators keep v1 for anything v2 can't do yet (pilot order: Q20, pinned).

### Step 7: Vue admin at `/console/` (V2-3, V2-6, D1, Q13) — now, alongside T6.15 (Delta 5)

- **T7.1 Skeleton and hosting.**
  - `frontend/admin-web/`: Vue 3 + Vite (`base: '/console/'`), Vue Router, Pinia, Naive UI.
  - TS types from `backend/openapi/admin.json` via `openapi-typescript`.
  - The admin `Dockerfile` gains a Node build stage, and both apps go into one nginx image.
  - nginx `location /console/`: SPA fallback to `/console/index.html`; `immutable` caching for
    `/console/assets/`; security headers repeated (TF.5 rule).
  - CI job `admin-web`: lint, type-check, unit tests, build.
  - Check with `nginx -t` after envsubst.
- **T7.2 Login and session handling.**
  - `POST /auth/admin`; the access token lives in memory and the refresh token in
    `sessionStorage` (P-20).
  - 401 → one refresh. The WS client uses v1-framed `/ws`.
- **T7.3–T7.9 Screens, rebuilt one at a time (Q26). The order follows Q29; the list is spec §5's:**
  - users (plus "log out everywhere", T6.2);
  - orders and scan history (`limit`/`offset`, `X-Total-Count`);
  - inventory;
  - period closure;
  - BOM inspection;
  - Shopee config (`X-Config-Token`);
  - CSV exports (Blob download).
  - Each starts with a brief in `docs/V2_UX.md` (Q28). It is done when every operation the
    Flutter screen offers is covered and tested, and you have accepted the UX on the dev
    server. During the overlap the admin API only changes additively (spec §5).
- **T7.10 Devices view:** the read-only list from `GET /admin/devices`.
- **T7.11 Retire the Flutter admin** once every v1 admin operation is covered in Vue and used for 2 weeks (Q8,
  pinned): Vue moves to `/` and `frontend/admin/` is removed. BOM inspection is to be
  deprecated, not rebuilt (V2_DELTA Delta 13, Q85: the view only, the BOM backend stays), so the
  remaining gap is Stocks and Finder. **Closed by T7.13 (done 2026-12-01);** T7.11 now waits for
  the v1 sunset and removal step (Delta 15).
- **T7.13 Stock & finder round 1 (V2_STOCK_SPEC §3.3, S8).** Read-only stock table (search,
  filters, CSV export), the item card shared with T6.15d, and the item's change history from
  `stocks_log` through one additive, paged admin endpoint. Brief first, written with T6.15e's.
  With it, T7.11 only waits for two weeks of use. Tests: history paging and filters, table
  search. Accept: mobile and desktop (D7), your UX acceptance.
- **T7.12 Login requests (V2_LOGIN_REQUEST_DELTA L4, L5).** Badge in the shell, list on the
  Dashboard (worker, device, IP, age, code), Approve and Deny; live via `login_requests_update`.
  Tests: list logic, expiry. Accept: usable on mobile and desktop (D7).

### Step 8: device control (spec §4A, W5(b)–(d), Q9) — brought forward (V2_DELTA Delta 13)

The worker switch from the console needs part of it: T8.1, T8.4a, T8.6 and T8.7 below. T8.2,
T8.3, T8.4b and T8.5 follow under "Device control" (planned 2026-12-04).

#### Worker switch (T8.1, T8.4a, T8.6, T8.7; V2_WORKER_SWITCH_SPEC, V2_WORKER_SWITCH_DELTA)

An admin approves and revokes devices, logs one device out, and switches its worker. Precedence:
V2_WORKER_SWITCH_DELTA > this plan > V2_WORKER_SWITCH_SPEC. Order: T8.1 → T8.4a → T8.6 and T8.7
(either order; both need T8.4a's routes). `client_v1.json` stays unchanged. Branch off `dev`
once the login-request work (T6.21–T6.23) is merged there.

**T8.1 Approve and revoke (without the device token, W3)**
- Goal: device status means something: `active` is trusted for a direct switch, `revoked` is
  locked out.
- Refs: SPEC §2 finding, §4.4; W2, W7, W9; P-24; DELTA R1.2.
- Change: `POST /admin/devices/{id}/approve` and `/revoke`; revoking revokes the device's
  sessions and closes their sockets (`disconnect_session`); `/v2/device/register` from a revoked
  device also revokes the calling session; the Android app on 403 "Device revoked" logs out
  locally with a message; log events with admin and device.
- Tests: every transition and its 409; revoke ends all sessions on that device only (the same
  worker on another device stays logged in); a revoked device refused on register (and its
  session gone), refresh, login requests; v1 sessions untouched; Android: 403 on register logs
  out.
- Docs: SYSTEM_REFERENCE §4–5 (devices, sessions), API.
- Accept: no migration; `client_v1.json` byte-identical; v2 snapshot unchanged (admin routes
  only, plus the register behaviour).

**T8.4a Per-device logout and assignment (T8.4 part: `logout`, `assign_user`)**
- Goal: the server side of SPEC §4.1–4.3.
- Refs: W1, W4, W5, W8; P-23, P-25, P-27.
- Change: `POST /admin/devices/{id}/logout`; `POST /admin/devices/{id}/assign` (`username`,
  `mode`: `direct` | `preselect`), which ends the device's sessions and stores the assignment;
  `DELETE /admin/devices/{id}/assign` (cancel); the signed `POST /v2/device/state` (gated like the
  rest of `/v2`) returning nothing, the assignment, and in direct mode a token pair, collected
  once and bound to the device; the reason for the last logout (W8); an admin-only WS message
  `devices_update` when an assignment is collected, replaced or expires; `online` gains
  `reachable` (P-27).
- Tests: direct and preselect; collected once (two polls race); bad signature, replayed nonce,
  another device's key; `pending` device refused for direct (W2), allowed for preselect; a
  revoked device gets nothing; expiry; a new assignment replaces the old; worker deleted, reset or
  turned admin in between; admin username refused; the new worker's sessions on other devices
  untouched; poll rate limit; Redis down → 503 on state and assign, password login still works.
- Docs: SYSTEM_REFERENCE §5–6, §10A; API; OPERATIONS (`DEVICE_ASSIGNMENT_TTL_SECONDS`).
- Accept: no migration; v2 snapshot grows by one operation; `client_v1.json` byte-identical; no
  token in a log line or a stored value.

**T8.6 Console: device actions**
- Goal: SPEC §4.4 on the Devices page and the Dashboard cards.
- Refs: W1, W2, W4; P-26; brief in V2_UX first (Q28).
- Change: actions per status; the worker picker (search, current worker marked, mode choice
  with direct as the default); "waiting for the device" until collected or expired, live from
  `devices_update`; confirmations; "logged out, reachable" status.
- Tests: actions shown per status; the waiting state on collect, replace and expiry; picker
  filtering.
- Docs: V2_UX brief, admin-web README.
- Accept: usable on mobile and desktop (D7); your UX acceptance on the dev server.

**T8.7 Android: switch on the login screen**
- Goal: SPEC §4.5.
- Refs: W1, W5, W8.
- Change: the signed state poll every 5 s while the login screen is in the foreground; direct →
  the path of an approved login request ("Logged in by the admin as …"); preselect → that worker
  selected, password step open; the logout reason under "Session ended".
- Tests: the poll stops in the background and after login; direct, preselect, nothing; expiry;
  network loss; the reason text.
- Docs: V2_UX §2.7, client-android README.
- Accept: emulator end to end with the console: switch while logged in, while logged out, and
  while the app is closed then opened within 10 minutes.

#### Device control (T8.2, T8.5, T8.4b, T8.3; V2_DEVICE_CONTROL_SPEC, V2_DEVICE_CONTROL_DELTA)

The rest of step 8. Precedence: V2_DEVICE_CONTROL_DELTA > this plan > V2_DEVICE_CONTROL_SPEC.
Order (DC10): T8.2 → T8.5 → T8.4b → T8.3, each backend first, then console, then Android in the
same task. `client_v1.json` stays byte-identical throughout. Branch `feat/device-control` off
`dev` at `6a21190`. Runs in parallel with the warehouse map (T6.25, T6.26): shared files are
append-only, and whoever merges second rebases and regenerates the snapshots (SPEC §5).
versionCode is bumped at release only. Acceptance of all four is on device day 2, with the map
trial (DC9 is checked there).

**T8.2 Device token on the update endpoints**
- Goal: only approved devices can fetch updates once the maintainer closes public access, with
  no app release tied to closing it.
- Refs: SPEC §2 T8.2; DC1, DC2; V2_DELTA Q5, Q9; W3, W7; P-69–P-72.
- Change: backend: `needs_token` (optional) on the register and state requests, `device_token`
  (optional, once) in their answers for an `active` device; revoke clears `token_hash`; a
  dependency on `/v2/client/latest` and `/apk/{version_code}` reads `X-Device-Token` and applies
  P-70; `has_update_token` on the admin device list; OPERATIONS documents the setting and the
  order (both devices show a token → flip it). Console: the Devices column. Android: P-71
  storage, `needs_token` on register and poll, `X-Device-Token` on both update calls (the
  checker's every-address loop unchanged).
- Tests: issue on register and poll, only for `active`, only with `needs_token`; a second issue
  replaces the first; revoke clears it; setting off: no, wrong and right token all served;
  setting on: none or unknown → 401, revoked device → 401, valid → 200 for both routes; the token
  never in a log line (caplog); `pending` device gets none; Android: storage round trip, decrypt
  failure → `needs_token`, header sent on check and download, update still tried on every
  address.
- Docs: API (both v2 routes, register, state), SYSTEM_REFERENCE §4–5 and the OTA section,
  OPERATIONS, admin-web README.
- Accept: no migration; v2 snapshot additive; `client_v1.json` byte-identical; with the setting
  off nothing changes for a build without T8.2.

**T8.5 Per-device config**
- Goal: the server can push the server profile and the scan settings to one device.
- Refs: SPEC §2 T8.5; DC8, DC12; V2_SERVER_ADDRESS §4.2; P-73–P-76.
- Change: migration `auth.devices.config` JSONB (additive). `GET /v2/device/config`
  (device token, gated; 401 without a valid token whatever P-70's setting) → `{version,
  server_profile?, scan_input?, scan_suffix?, scan_accept_any?, label?}`; `config_version` in the
  register and state answers; `GET`/`PUT /admin/devices/{id}/config` (admin; validation:
  addresses http(s), `scan_input` only `wedge`); `devices_update` on a change. Console: a Config
  section in the device panel. Android: a scan-input setting read by `ScanField` (only `wedge`
  implemented), `ScanPrefs` overridden by pushed values, the profile push with P-76, fetch at
  start, after register, and on a version change.
- Tests: migration up/down; validation each key; `camera` refused; service token added only with
  a profile and never stored; version changes with content only; device without token 401;
  revoked 401; admin round trip; Android: apply each key, unset keys keep local values, profile
  kept when the new primary does not answer, no logout on a profile change.
- Docs: API, SYSTEM_REFERENCE §5 and §10A, OPERATIONS (`DEVICE_ACCESS_CLIENT_*`), V2_UX device
  panel, client-android README.
- Accept: the migration gate; v2 snapshot additive; a profile pushed to the emulator moves it to
  another address without a relogin.

**T8.4b Device commands and audit**
- Goal: the admin can make a device update now or reload its config, and every device action is
  audited.
- Refs: SPEC §2 T8.4b; DC6, DC7, DC11; P-77.
- Change: `POST /admin/devices/{id}/commands` (`update_now` | `refresh_config`), `DELETE` to
  cancel; delivery per P-77; signed `POST /v2/device/ack`; `pending_commands` on the admin device
  list; `record_audit` for approve, revoke, logout, assign, cancel, rename, config edits, commands
  and acks (DC11; login requests stay log-only). Console: two actions and a "waiting / done /
  failed" line. Android: handle `device_command` on the socket and `commands` in the poll;
  `update_now` = check and download now, install prompt when no scan is in progress;
  `refresh_config` = T8.5's fetch; ack after each.
- Tests: a new command replaces the old of its kind; expiry; delivered by socket when logged in,
  by poll when not, once acked never again; ack signature, replay, another device's key; revoked
  device gets none; audit rows for every action listed; Android: update_now with nothing newer
  (ack done, "up to date"), with a build (download, prompt deferred during a scan), refresh.
- Docs: API, SYSTEM_REFERENCE §5 and the audit section, V2_UX device panel, V2_WORKER_SWITCH_DELTA
  pointer (R1.2 audit changed by DC11).
- Accept: no migration; v2 snapshot additive; update_now from the console reaches the emulator
  both logged in and on the login screen.

**T8.3 QR enrollment**
- Goal: a new or reinstalled device is set up by one scan (or a typed code): approved, with its
  token and config.
- Refs: SPEC §2 T8.3; DC3–DC5, DC9, DC12; V2_SPEC §4A.2; P-78.
- Change: `POST /admin/devices/enrollment-code` (admin) → code, QR text, expiry;
  `POST /v2/device/enroll` per P-78 → device, token, config; audit; `devices_update` when used.
  Console: "Enroll a device" on Devices: the QR drawn with `bwip-js` (runtime dependency
  approved, DC13; added in this task, QR symbology only imported), the code in large type, countdown, "enrolled:
  <model>" live. Android: hidden settings → "Enroll by QR": one scan-input interface (wedge now,
  typed code as the fallback; the camera plugs in later, DC12), then registration as `active`,
  token stored, config applied.
- Tests: code once, expiry, one per admin, wrong code and rate limit, signature, `pending` →
  `active`, `active` stays and gets a new token, revoked → 403 and the code survives, the QR text
  format; Android: parse the QR text (and reject others), typed code path, success applies token
  and config.
- Docs: API, SYSTEM_REFERENCE §5, OPERATIONS (`DEVICE_ENROLL_ADDRESS`), V2_UX, client-android
  README, V2_DEVICE_DAY_TODO (enroll the MT67s, DC9 checks).
- Accept: no migration; v2 snapshot additive; enrollment of a fresh emulator from the console
  QR text; DC9 on device day 2.

### Step 9: tasks (V2_TASKS_SPEC, V2_TASKS_DELTA)

An admin assigns a **count** task or a **manual picking** task to a worker; claimed orders show
as tasks too (derived). Tasks complete implicitly. Precedence: V2_TASKS_DELTA > this plan >
V2_TASKS_SPEC. Order: T9.1 → T9.2 → T9.3 and T9.4 (either order). Independent of step 8, but they
share generated files (V2_TASKS_DELTA R1.6). `client_v1.json` stays unchanged. Branch off `dev`
once PR #8 is merged.

**T9.1 Task model, service and stock paths**
- Goal: SPEC §3–§5 under SPEC §8, count only (T5).
- Refs: T1–T5, T7, T11, T12; R1.3–R1.5; P-28–P-32.
- Change:
  - migration: `orders.tasks` (type `count` | `pick`, status, assigned worker with
    `ON DELETE SET NULL` plus the name as text, created by and at, note, reference, blocked
    reason) and `orders.task_lines` (count: SKU, location in `multi` mode; pick: the line as
    entered plus its leaves); nullable `pick_item_entries.task_line_id`;
  - one shared BOM expansion function, used by `order_payload` and tasks (P-28);
  - count → `apply_stock_update(set)` with a `task` reference in the stock log (P-29);
  - task picks through `deduct_for_pick` / `restore_pick_quantity`;
  - completion on the server (exact leaves); can't finish, cancel, reassign (picks move), close
    as picked;
  - task picks filtered out of `get_pie_data`, `count_unassigned_picks`,
    `release_unassigned_picks` and the order payloads.
- Tests: SPEC §11 list, in both location modes; single mode never merges on a count; a task pick
  never in a v1 pick payload, a v2 order payload or the release script; BOM leaves snapshotted
  (a BOM edit after creation changes nothing); orders still expand as before (payload tests
  unchanged).
- Docs: SYSTEM_REFERENCE (schema, stock references, tasks), KNOWN_LIMITATIONS if a quirk turns
  up.
- Accept: migration gate passes; contract v1 tests unchanged.

**T9.2 Routes, live updates and contract**
- Goal: the API of SPEC §11 step 2.
- Refs: T4, T11; P-31.
- Change: `/admin/tasks` (create, list with filters, detail with stock log rows, cancel,
  reassign, close as picked) and order-tasks per worker (read-only); `/v2/tasks` (list including
  order-tasks, count, pick, unassign, can't finish), gated like the rest of `/v2`; `tasks_update`
  to the assigned worker's v2 sockets and to admins, **never** v1; v2 snapshot and OpenAPI
  regenerated.
- Tests: only the assigned worker acts; admins refused on `/v2/tasks` (Q75); v1 sockets never get
  `tasks_update`; HTTP flows end to end.
- Docs: API, SYSTEM_REFERENCE §6, §10A.
- Accept: `client_v1.json` byte-identical; the v2 snapshot grows additively.

**T9.3 Console: Tasks page**
- Goal: SPEC §6 console part, plus order-tasks per worker (R1.3).
- Refs: T6, T8, T9 (decided, V2_TASKS_DELTA Round 2); P-26 style confirmations.
- Change: Warehouse → Tasks: create a count (item search; bin in `multi` mode) or a pick (lines,
  with bundles shown expanded, reference); list by worker, type and status, live; detail with
  the counted vs. recorded difference; cancel (return or keep picked stock), reassign, close as
  picked.
- Tests: create forms, list filters, live updates, the cancel choice.
- Docs: V2_UX brief first (Q28), admin-web README.
- Accept: mobile and desktop (D7); your UX acceptance on the dev server.

**T9.4 Android: Tasks**
- Goal: SPEC §6 Android part.
- Refs: T6, T7, T11; R1.3, R1.5.
- Change: a fourth home button with the open count; the list (manual tasks and order-tasks,
  oldest first, live); the count screen (scan location, scan item, enter quantity; blind by
  default); the pick-task screen on the Picking layout; can't finish with a reason.
- Tests: list merging and order; count validation (wrong item or location); pick-task progress
  and completion; can't finish.
- Docs: V2_UX brief first, client-android README.
- Accept: emulator end to end with the console, in `single` mode (your production mode) and
  `multi` mode.

### Step 10: localization, Indonesian default (V2_LOCALIZATION_SPEC, V2_LOCALIZATION_DELTA)

Every user-visible string of the Android client and the Vue console in Indonesian (default) and
English, chosen in the app. Precedence: V2_LOCALIZATION_DELTA > this plan >
V2_LOCALIZATION_SPEC. Order: T10.1 → T10.2 → T10.3 → T10.4 (Android first, Q86); T10.5 after
T10.2, T10.6 after T10.3 and T10.5; T10.7 → T10.8 and T10.9 (per-worker language, LOC DELTA
rounds 4–5; the backend ships before the Android build). `client_v1.json` stays byte-identical; no new runtime
dependency. Each Android task ships as a normal OTA build (LQ9). The maintainer reviews the
Indonesian text as each task's UX acceptance (LQ8).

**T10.1 Android: language foundation**
- Goal: the app can show either language, chosen in hidden settings, Indonesian by default.
- Refs: SPEC §4.1, L2, L3; LQ2, LQ3; P-37.
- Change: `res/values/strings.xml` (Indonesian, the fallback) and `res/values-en/strings.xml`;
  a `UiText` type (resource id + args, plurals) for messages built outside Compose
  (`OpsController.say`/`failed`, `AppViewModel` login errors), resolved in the UI; hidden
  settings → Language (Indonesia / English); the choice applied in
  `MainActivity.attachBaseContext` (`createConfigurationContext`) and on change by recreating the
  activity. Move a first slice of strings (shell, home, device info, settings) to prove the path.
- Tests: key parity between `values/` and `values-en/` (same names, same format arguments);
  `UiText` resolution; the setting survives a restart; default is Indonesian with an English
  system language.
- Docs: client-android README (adding a string), V2_UX §2.2 note.
- Accept: emulator in both languages; the scanner test in hidden settings still works.

**T10.2 Android: every string, the glossary and status labels**
- Goal: no English literal left in the UI; Indonesian per the delta glossary.
- Refs: DELTA glossary, LQ10, LQ11; L4, L7.
- Change: every `Text("…")`, `say("…")`, fallback and dialog moved to resources (Picking,
  Outbound, Stockkeeping, Finder, Tasks, login, update screens); English plurals as
  `<plurals>`; a status label table keyed by the raw Shopee status (raw value as the fallback);
  the login-request countdown formatted per language; Android lint `HardcodedText` (or a
  unit test over the sources) to stop new literals in `Text(…)`.
- Tests: parity test from T10.1; status table covers every `ShopeeOrderStatus`; the literal
  check fails on a planted literal.
- Docs: V2_UX briefs where screen text is quoted.
- Accept: the maintainer reads every screen in Indonesian on the emulator (LQ8), including the
  "Pengiriman keluar" tab at MT67 width (LQ13) and "Close" buttons kept in English (LOC DELTA R2);
  OTA build.

**T10.3 Backend: error codes on v2**
- Goal: operator- and admin-facing errors carry a stable `code` (LQ4).
- Refs: SPEC §4.3, L1, L8; P-38.
- Change: `DomainException(status, detail, code=None)`; the handler adds `code` when set; a
  small helper for the `HTTPException` sites that v2 routes reach; codes first for claim, pick,
  unassign, outbound, stock (receive, count, move), tasks, login and login requests, device
  state; an `ErrorBody` model with optional `code` in the v2 OpenAPI; a code list in API.md.
  `detail` text unchanged.
- Tests: each coded error returns its code on `/v2` and the unchanged body on v1 routes
  (`client_v1.json` byte-identical); `client_v2.json` grows only by the optional field.
- Docs: API.md (error codes), SYSTEM_REFERENCE §15 checklist line ("a new user-facing error
  gets a code").
- Accept: Ruff, full pytest with PostgreSQL; OpenAPI exports and the console `schema.d.ts`
  regenerated.

**T10.4 Android: translate error codes**
- Goal: server errors shown in the chosen language.
- Refs: LQ4; P-38.
- Change: `ActionResult.Failed` keeps `code`; `failureText` maps known codes to resources,
  else shows `detail` (an older server or a new error).
- Tests: known code → resource; unknown code and no code → `detail`.
- Accept: emulator: a claimed order, an over-pick and a wrong-shelf count in Indonesian; OTA build.

**T10.5 Console: language foundation and every string**
- Goal: the console in Indonesian by default, English in the account menu.
- Refs: SPEC §4.2, L5–L7; LQ5, LQ7; P-37.
- Change: `src/i18n/` with `t()`, `id.ts` (default) and `en.ts` typed so a missing key fails
  `vue-tsc`; a plural helper (English forms; Indonesian one form); account menu → Language next
  to Theme, remembered per browser like the theme (`lib/theme.ts` pattern); Naive UI `locale` /
  `date-locale` (`idID`, `dateIdID`) on `NConfigProvider`; `<html lang>` follows; `lib/time.ts`
  (`timeAgo`, `formatShort`, `formatDay`) and `formatLeft` per language with month tables;
  `statusLabel()` becomes the status table (same as T10.2); every view, component, dialog and
  `message.*` call moved to `t()`. CSV headers stay English (LQ7).
- Tests: `time.test.ts` in both languages; dictionary key parity; `statusLabel` table; the
  language choice persists; existing component tests updated.
- Docs: admin-web README (adding a string), V2_UX §2.3 note.
- Accept: desktop and phone width in both languages (D7), "Pengiriman keluar" in nav and
  headings at phone width (LQ13); the maintainer's text review (LQ8).

**T10.6 Console: translate error codes**
- Goal: as T10.4, for the console's error messages.
- Change: the API client keeps `code`; one `errorText(err)` mapping known codes, else `detail`.
- Tests: mapping and fallback.
- Accept: a refused action in both languages.

**T10.7 Backend: the worker's language**
- Goal: the language is stored per account and handed out with every token pair (LQ3 revised,
  LQ15, LQ18).
- Refs: SPEC §7; LOC DELTA R4/R5 (LQ3, LQ15, LQ18, LQ20); P-39, P-40, P-43.
- Change: migration adding `auth.users.language` (nullable, `CHECK (language IN ('id','en'))`,
  no backfill, LQ20); `User.language`; `create_access_token` takes the user's resolved language
  and adds the `lang` claim (P-40), so login, admin login, refresh, approved login requests and
  the direct switch all carry it (all go through `get_tokens`); the three endpoints of P-39
  (scope checks: an operator only sets their own, `/admin/*` needs admin; unknown username 404;
  an invalid value 422); `UserResponse.language`; `features.worker_language` in `/meta` and
  `/v2/meta` (P-43); OpenAPI exports and the console `schema.d.ts` regenerated.
- Tests: the claim on each of the five token paths, `"id"` for NULL; the claim follows a change
  on the next refresh; each endpoint's success, scope refusal, 404 and 422; an operator cannot
  set another account's; `client_v1.json` byte-identical, `client_v2.json` grows only by the
  new path and the feature flag; migration up/down in the PostgreSQL gate.
- Docs: API.md (endpoints, claim, flag), SYSTEM_REFERENCE (auth: claims; users table),
  OPERATIONS if the release notes need a line.
- Accept: Ruff, full pytest with PostgreSQL, the migration gate.

**T10.8 Android: language per worker**
- Goal: each worker sees their own language from the first Home frame; nobody's language before
  login (LQ16, LQ17, LQ19).
- Refs: SPEC §7.3; LOC DELTA R5; P-37, P-41, P-42, P-43.
- Change: `AccessClaims` reads `lang`; session start (password login, approved request, direct
  switch on the state poll) applies it before Home (P-41: the view model exposes the language,
  `MainActivity` stores it and recreates); logout, a revoked device and "no session" at start go
  back to Indonesian; **Device info** gets Language (Indonesia / English) above Log out, saved
  with `PUT /v2/me/language` and applied on success (P-42), shown only when the server has
  `features.worker_language` (P-43); the hidden-settings Language section is removed (LQ16).
- Tests: claim parsing (present, missing, unknown value → Indonesian); the session-start rule
  on each path and on logout (pure logic, no activity); a failed save keeps the language; the
  switch is hidden without the flag; string parity still green.
- Docs: client-android README, V2_UX (Device info), SYSTEM_REFERENCE §12.
- Accept: emulator against a local backend: worker A (English) and B (Indonesian) take turns on
  one device by password, approved request and admin switch; Home never shows in the wrong
  language; after logout the login screen is Indonesian; the change survives an app restart
  offline. OTA build (LQ9).

**T10.9 Console: language per account**
- Goal: the console shows the logged-in admin's language; admins can set a worker's (LQ17,
  LQ18).
- Refs: LOC DELTA R5; P-39, P-40, P-42.
- Change: the session store reads `lang` from the access token and sets the language on login
  and on `restore()` (before mount, so no flash); logout and the login page use Indonesian; the
  account menu's Language saves with `PUT /admin/me/language` and applies on success (P-42); the
  `localStorage` key `oc.console.language` is no longer read or written (LQ20); Workers view: a
  language column and a set-language action (`PUT /admin/users/{username}/language`), with a
  note that it applies at the worker's next login (LQ19).
- Tests: claim → language on login and restore, missing claim → Indonesian; logout resets it;
  a failed save keeps it; the Workers action calls the endpoint and refreshes the row; i18n
  parity green.
- Docs: admin-web README (i18n section), V2_UX §2.3 note.
- Accept: two admin accounts with different languages in two browsers; a reload keeps each
  account's language; a worker's language set in Workers shows on their next Android login.

### Step 11: dev account, permissions and maintenance tools (DEV_SCOPE_SPEC, DEV_SCOPE_DELTA)

A dev role above admin (in practice only the maintainer), permissions per role instead of
scope-name checks, and the maintenance scripts as dev-only console actions calling the same
service functions as their CLI. Precedence: DEV_SCOPE_DELTA > this plan > DEV_SCOPE_SPEC.
Order: **T11.1 first and on its own** (DQ18); then T11.2 → T11.3 → T11.4, T11.5, T11.6 (any
order). `client_v1.json` byte-identical throughout. Runtime dependencies `python-multipart`
and `pandas` are approved for T11.6 only (DQ8). Step 12 (Shopee sync, the other review) may
touch `shopee_service` in parallel: rebase over it, the hooks are in different functions.

**T11.1 Shopee IP status and banner**
- Goal: admins and devs see the server IP Shopee last saw, and a banner while Shopee rejects
  it (DQ5, DQ15–DQ17).
- Refs: DEV DELTA R1–R2; P-44, P-45, P-46.
- Change: a small `ip_status` helper in `shopee_service` called at both parse sites
  (`shopee_request` after `ShopeeResponse.model_validate`, `refresh_shopee_token` after
  `ShopeeTokenResponse.model_validate`): `source_ip_undeclared` → store the IP (existing regex),
  set `undeclared_since` if unset, `last_seen_at`; any other parsed response → clear
  `undeclared_since`; broadcast `shopee_ip_update` to admins only on a change.
  `GET /admin/shopee/ip` (`require_admin`, no unlock). Console: a store fed by that endpoint
  and the frame; a warning banner in `AppShell` with the IP, since when, copy, a link-free hint
  to declare it in the Shopee Open Platform, and dismiss (per tab, per run); Settings → Shopee
  shows the IP line without unlocking. Strings in `id.ts`/`en.ts`.
- Tests: helper: undeclared sets, a repeat keeps `undeclared_since`, a later error of another
  kind and a success both clear, a 429 gateway path doesn't touch it, Redis down doesn't break
  the call; the token-refresh site too; the frame is sent once per change and never to
  operator sockets (WS contract); endpoint 200 for admin, 403 for an operator;
  `client_v1.json` unchanged. Console: store, banner shows/hides/dismisses, parity.
- Docs: API.md, SYSTEM_REFERENCE (Shopee, WS types, Redis keys), ARCHITECTURE Redis keys,
  OPERATIONS § Shopee (what to do on the banner), admin-web README.
- Accept: Ruff, full pytest with PostgreSQL, console checks; a mocked `source_ip_undeclared`
  on a local backend shows the banner, the next good call clears it.

**T11.2 Permissions per role (no behaviour change)**
- Goal: every guard asks for a permission; nothing changes for `client` and `admin` (DQ1).
- Refs: SPEC §1.1, §2; P-47, P-49.
- Change: **first** a table-driven test over every route of the app × {anonymous, client,
  admin} → today's status code (generated from `app.routes`, so a new route without an entry
  fails). Then `src/permissions.py`, `require()`, the aliases, the inline checks of SPEC §1.1
  (`outbound.py`, `pick_items.py`, `queries/tasks.py`, `websocket.py`, `login_user`'s
  `required_scope` → "has `console`", the device and login-request services' "is a worker" →
  "has `orders.work`"), the WS broadcast filter and the first snapshot's `is_admin`.
  `GET /admin/me` (P-49). Console: session store loads permissions; nav, routes and the
  worker filters use them.
- Tests: the route table unchanged before and after; `ROLE_PERMISSIONS` per role; an unknown
  scope gets 403 everywhere; WS contract tests unchanged; `client_v1.json` unchanged.
- Docs: SYSTEM_REFERENCE (auth: roles and permissions), API.md (`/admin/me`), KNOWN_LIMITATIONS
  if the TODO in `models.py` was referenced.
- Accept: Ruff, full pytest with PostgreSQL, console checks; console login as admin looks
  exactly as before.

**T11.3 The dev role, admin accounts and the audit log**
- Goal: one dev account created on the server; a dev manages admin accounts from the console;
  admins never see the dev (DQ2–DQ4, DQ13).
- Refs: DEV DELTA R1; P-48, P-50, P-51, P-52, P-55.
- Change: migration: CHECK `ck_users_scope`, table `auth.audit_log`. `dev` in
  `ROLE_PERMISSIONS`. `account_service`: create, reset password, remove admin accounts (dev
  only; the seeded `ADMIN_USERNAME` account can be reset but not removed), writing the audit
  log. `scripts.create_account` (P-55). Filters of P-50 on every admin list, frame and action.
  `/admin/dev/accounts` (`admins.manage`), `/admin/dev/audit`. Console: Dev → Accounts and
  Dev → Audit (plain tables; layout per DQ14 later).
- Tests: CLI (prompt, refuse existing, `--reset`, audit row); admin can't list, reset, rename,
  delete, switch to or approve a login request for a dev (404); dev can do all admin actions
  and manage admins; dev can't work orders; CHECK refuses another value; migration up/down.
- Docs: OPERATIONS (§ Admin & account initialization: `create_account`, the dev account),
  SYSTEM_REFERENCE (users, audit log), API.md.
- Accept: Ruff, full pytest with PostgreSQL, the migration gate, console checks; the
  production scope query of P-48 before deploy.

**T11.4 Shopee tokens to dev, auth-code exchange**
- Goal: only a dev sees or changes the Shopee tokens, and gets the first token pair from the
  console instead of `shopee_get_token.py` (DQ5, DQ6).
- Refs: DEV DELTA R1; legacy `docs/archive/legacy/shopee_get_token.py`; P-51, P-52.
- Change: `shopee_service.exchange_auth_code(code)` (signs `/api/v2/auth/token/get` like the
  legacy script, stores the pair through `token_mgr`, resets circuit and cache like the
  existing save, never returns the tokens; also hooked for P-45); `scripts.shopee_get_token
  <code>` prints only "saved"; `admin_shopee` token endpoints move to `shopee.credentials`;
  `GET /admin/dev/shopee/auth-link` builds the authorization URL; console Dev → Shopee:
  link, code field, the existing token view/save (moved from Settings). Audit rows without
  the code or tokens.
- Tests: signature and body against the legacy script's; success stores and resets; a Shopee
  error is returned as a coded error and stores nothing; admin now 403 on the token endpoints,
  200 on the IP; audit row content has no secret.
- Docs: OPERATIONS (§ Shopee token storage: the console flow replaces the manual one),
  API.md, SYSTEM_REFERENCE.
- Accept: Ruff, full pytest with PostgreSQL, console checks; the real exchange is done by the
  maintainer against the sandbox (MARKETPLACE_SANDBOX_SPEC) or production.

**T11.5 Log viewer**
- Goal: a dev reads and filters the backend log in the console (DQ10, DQ11).
- Refs: SPEC §5; P-54.
- Change: `log_service.read(level, logger, q, request_id, before, limit)` over the files of
  P-54 with masking; `GET /admin/dev/logs` (`logs.read`); console Dev → Logs: filters, newest
  first, "load older", refresh and a 10 s auto-refresh toggle, a row expands to its JSON.
- Tests: reading across a rotation boundary, filters, paging cursor, non-JSON lines, every
  mask pattern, no file → empty; admin 403. Grep the code base for log calls that format
  tokens or passwords; fix any found (each with a test).
- Docs: OPERATIONS (§ Application logging), API.md.
- Accept: Ruff, full pytest with PostgreSQL, console checks; the maintainer opens it on the
  server.

**T11.6 Excel import**
- Goal: the legacy `db_helper.py` as a dev console action and a CLI (DQ7–DQ9, DQ12).
- Refs: SPEC §1.5, §4; legacy `docs/archive/legacy/db_helper.py` and its README; P-51, P-53.
- Change: add `pandas` and `python-multipart` (`uv add`, lock). Port the helper into
  `services/import_service.py` against today's models: targets (`items`, `stocks`, `bom`,
  `bom_marketplace`, `shopee_items`, `all`), update and seed modes, preflight checks, column
  synonyms, sheet detection, the marketplace `shopee_id` rule; stock writes through today's
  stock queries where they exist, respecting `STOCK_LOCATION_MODE`; one transaction per apply;
  a structured report. `scripts.import_warehouse` (dry run by default, `--apply`, `--seed`, no
  `--force` in the console). `/admin/dev/imports` upload → dry run → apply (P-53). Console
  Dev → Import.
- Tests: per target with small fixture workbooks: synonyms, sheet detection, the marketplace
  rule (`Varian` set / empty), preflight failure, update vs seed, dry run writes nothing,
  apply is atomic (a failing row rolls back all), the production seed confirmation, one
  import at a time; stock targets in both `STOCK_LOCATION_MODE`s; the CLI and the endpoint
  give the same report.
- Docs: OPERATIONS (§ Importing warehouse data: the console and the CLI, the targets and
  column names, replacing the legacy README), API.md, SYSTEM_REFERENCE.
- Accept: Ruff, full pytest with PostgreSQL, console checks; the maintainer runs a dry run on
  a copy of real data before the first apply.

### Step 12: order claims (SHOPEE_SYNC_REFRESH_REVIEW, SHOPEE_CLAIM_DELTA)

Workers who scan an order the server doesn't have yet can get "Order not found" even after the
app's refresh, and a claim held by someone else gives no way forward. Precedence:
SHOPEE_CLAIM_DELTA > this plan > SHOPEE_SYNC_REFRESH_REVIEW. Order: **T12.1 now, on its own**
(CQ4); T12.2 → T12.3 → T12.4 after localization's current task. T12.4 needs T11.3 (audit log)
and T12.3. `client_v1.json` byte-identical throughout; `client_v2.json` grows additively. Plan
step 11 (T11.1) hooks other functions of `shopee_service`: whichever lands second rebases. The
rest of the Shopee sync refactor (SHOPEE_SYNC_REVIEW) stays parked for v3 (Delta 17).

**T12.1 Refresh fix and one-order lookup on a missed claim**
- Goal: a scanned order that exists on Shopee is claimed on the first try, whatever its age and
  whether a sync is running (review R1, R2; S5).
- Refs: CLAIM DELTA R1 (CQ1, the Delta 17 revisit), R2 (CQ8, RR5); review §1–§3; P-56, P-57, P-58.
- Change: `shopee_cache_manager.py`: start time of the last successful sync, `mark_synced(started)`.
  `sync_shopee_orders`: note the request time for `refresh=true`, the in-lock check of P-56,
  pass the run's start to `mark_synced`. `acquire_order`: the lookup of P-57 (SN shape check,
  circuit check, lock, re-check, one-SN fetch, upsert, notify stale owners, claim again; a
  Shopee failure is logged and answers 404).
- Tests: **first** the race repro (a `refresh=true` call that waits behind a running sync must
  fetch: fails on today's code), then: a sync that started after the request still short-cuts;
  a failed sync never counts. Lookup: found → stored and claimed (PostgreSQL); empty list → 404,
  nothing stored; Shopee 502 → 404, logged, circuit untouched; circuit open → 404 without a
  call; an SN without the shape → 404 without a call; a sync storing the same order while the
  lookup waits → no duplicate key, one row, claim succeeds (PostgreSQL, two threads); the order
  claimed by someone else meanwhile → 409 as today. `client_v1.json` and `client_v2.json`
  unchanged.
- Docs: SYSTEM_REFERENCE §7.1 (refresh rule, the lookup), API.md (acquire: what a 404 now
  means), KNOWN_LIMITATIONS #18 (the claim path no longer misses orders outside the window),
  SHOPEE_SYNC_REVIEW banner (S5 done here).
- Accept: Ruff, full pytest with PostgreSQL; before the tests are final, the maintainer runs
  `python -m scripts.shopee_order_probe` on the server (CQ8, CLAIM DELTA R2) so the "unknown SN"
  fake matches Shopee; after deploy, the maintainer claims a made-up SN (expect 404 and one
  `shopee.claim_lookup` line with `found: false`) and, when one turns up, a real order older
  than 2 days that the database lacks.

**T12.2 Scan queue (Picking order scan, Outbound)**
- Goal: no scan is silently dropped or refused because the previous one is still saving (CQ2).
- Refs: CLAIM DELTA R1 (CQ2); review §7; P-59, P-60, P-61, P-62.
- Change: Android: a `ScanQueue` in `ops/` (pure Kotlin: states queued, sending, failed,
  done-neutral; FIFO; no duplicate waiting values), driven by `OpsController` for `acquire` and
  `outbound`; queue lines under the scan field on Picking (Order mode) and Outbound, with ×
  on red lines; the order scan's 404 refresh as a queue state; the blocking dialog removed for
  claims; `OrderScan` stops checking `saving`; leave/logout/switch confirm. Strings in both
  languages.
- Tests: `ScanQueueTest` (order, one at a time, no duplicate, failure kept until the same value
  succeeds or is dismissed, timeout and offline = failed, neutral duplicate clears),
  `OpsControllerTest` (two order scans during a slow claim both reach the server in order; an
  outbound `duplicate_scan` is neutral; a claim 404 → refresh → claim inside the queue), the
  leave confirm. `HardcodedTextTest`, `StringResourcesTest` green.
- Docs: V2_UX (the scan queue, replacing "Still saving" on these screens), SYSTEM_REFERENCE
  (Android scan handling), Android README.
- Accept: lint, unit tests; emulator against a local backend with an artificial delay: 5 fast
  outbound scans all recorded, a failed one stays red, rescanning clears it; device day 2
  checklist gains "10 fast outbound scans" and "two orders back to back".

**T12.3 Who holds the order**
- Goal: a worker who scans an order someone else holds sees who (CQ3).
- Refs: CLAIM DELTA R1 (CQ3, the 409 finding); P-63.
- Change: `queries.acquire_order` adds `owner` to the `order_claimed_by_other` params; API.md
  code table; Android `ServerError` mapping and `code_order_claimed_by_other` with the name (both
  languages); console `error.order_claimed_by_other` the same.
- Tests: v2 and `/admin` bodies carry `params.owner`; v1 body byte-identical
  (`client_v1.json`); Android `ServerErrorTest` and console `errors.test.ts` (param parity).
- Docs: API.md, SYSTEM_REFERENCE (claim).
- Accept: Ruff, full pytest with PostgreSQL, Android and console checks.

**T12.4 Take over a claim; console release and reassign**
- Goal: a held order can move to the worker who has it in hand, without an admin, and admins
  can fix claims from the console (CQ3).
- Refs: CLAIM DELTA R1 (CQ3, takeover moves the picks); P-61, P-64–P-68.
- Change: `queries.transfer_order(order_sn, to)` (one transaction: order and its order picks,
  row-locked; refuses a done order) used by `POST /v2/shopee/orders/{order_sn}/takeover`,
  `/admin/shopee/orders/{order_sn}/release` (409 `order_has_picks` while it has picks) and
  `/reassign`; audit log entries; frames per P-67. Android: the red claim line and the alert
  offer "Ambil alih" with a confirm naming the holder; `msg_order_gone` text. Console: Release
  / Reassign on a claimed order. New codes in API.md and both clients.
- Tests: takeover moves the order and only its order picks (task picks stay); stock unchanged
  in both `STOCK_LOCATION_MODE`s; the new holder can add to and remove the earlier picks; the
  old holder's pick and unassign then get `order_not_claimed`; done → 409; unknown → 404; two
  takeovers at once → one holder (PostgreSQL); release with picks → 409, without → owner NULL;
  reassign to a non-worker → 404 `worker_not_found`; frames to the three audiences; audit rows;
  `client_v1.json` unchanged, `client_v2.json` +1 route; `tests/contracts/route_roles.json`
  regenerated for the three routes (`PYTHONPATH=. uv run python tests/test_route_roles.py
  --write`). Android and console tests for the action and the confirm.
- Docs: API.md, SYSTEM_REFERENCE (claims, picks, audit actions), V2_UX, console README.
- Accept: Ruff, full pytest with PostgreSQL, Android and console checks; emulator: worker B
  takes over worker A's order with a pick, removes that pick, and A's app says the order left
  the list.

### Step 13: Finder tray and cluster map (FINDER_MAP_SPEC, V2_STOCK_DELTA rounds 3–9)

Replaces T6.15d, T6.25 and T6.26 (on hold since 2026-12-04). Tapping an item in the Finder opens
a bottom tray that says where it is: as text first (F1), then on a cluster map (F2 data, F3
drawing). Recording locations is the real gap: **30 of the 355 parts sold in the last 90 days
are located (8.5 %)**, so the step also gives admins the to-do list and clears the 931 empty
stock rows. Production runs `single`. Precedence: V2_STOCK_DELTA > this plan > FINDER_MAP_SPEC >
WAREHOUSE_MAP_SPEC.

Not in this step: the Picking route (MQ6, parked until locations are used extensively), finer
positions (MQ10), label renaming in the console and names for unnamed clusters (MQ4), per-floor
positioning (MQ5), Finder F3/F4, live search and recent searches (MQ13).

```mermaid
flowchart LR
  T1["T13.1 empty-row script"]
  T2["T13.2 parts to record (console)"]
  T3["T13.3 an item's parts (v2)"] --> T4["T13.4 Finder tray (F1)"]
  T5["T13.5 layout data v2"] --> T6["T13.6 layout server"]
  T6 --> T7["T13.7 console labels"]
  T6 --> T8["T13.8 map in the tray (F3)"]
  T4 --> T8
```

Order: **T13.1 and T13.2 first** (they help operations record now, whatever the map's fate),
then T13.3 → T13.4, then T13.5 → T13.6 → T13.7 and T13.8. A **V2_UX brief** for the tray (T13.4)
and the map in it (T13.8) comes before each Android task, as for every screen rebuild.
`client_v1.json` byte-identical throughout; `client_v2.json` grows additively (T13.3, T13.6).
No migration. **Step 8** (`feat/device-control`) regenerates the same snapshots
(`openapi/v2.json`, `client_v2.json`, `route_roles.json`, console `schema.d.ts`) and edits the
same docs row in PROJECT.md: whichever merges second rebases and regenerates.

Planning defaults: P-79–P-91 in §2 (P-69–P-78 are taken by step 8 on `feat/device-control`).

**T13.1 Remove the empty stock rows (MQ17)**
- Goal: the 931 rows with no stock and no location stop showing as "no location" (V2_STOCK_DELTA
  rounds 6, 8).
- Refs: STOCK DELTA R6 (MQ17), R8, R9; P-79.
- Change: `scripts/stock_drop_empty.py` (like `stock_merge_single`): dry run reports the rows it
  would remove, plus the untouched negatives and located 0 rows; `--confirm` removes them in one
  transaction with their `stocks_log` rows. `drop_empty` added to `REASONS`.
- Tests (both `STOCK_LOCATION_MODE`s, PostgreSQL): the dry run changes nothing; only `stock = 0`
  rows with a NULL or blank location go; a negative row, a located 0 row and a row with stock
  stay; one log row per removed row; a second run removes nothing; v1 `/items/find` for a removed
  item then shows no location (as before).
- Docs: OPERATIONS (maintenance scripts), SYSTEM_REFERENCE (stock reasons).
- Accept: Ruff, full pytest; the maintainer runs the dry run on the server (expect 931), then
  `--confirm`, then the §7 stock-row query of FINDER_MAP_SPEC shows only located rows.

**T13.2 Parts to record (console, MQ14)**
- Goal: admins see which selling parts still have no location, most sold first: the to-do list
  for recording rounds.
- Refs: STOCK DELTA R7, R8, R9 (MQ9, MQ14); FINDER_MAP_SPEC §6.2, §7; P-80.
- Change: `queries/stocks.unrecorded_parts(days=90)`; `GET /admin/stock/unrecorded` returning
  the rows and `{sold, located}`; console Stock & finder: a tab *Belum dicatat* (*To record*)
  with the coverage line, the table (opening the item card), CSV export; i18n both languages.
- Tests (PostgreSQL): the round 7 cases (a marketplace listing with a plain and an assembled
  part; a listing sold by its own SKU; an unknown SKU), plus an order older than 90 days left out,
  a located part left out, a part at 0 with a location listed, an assembled item never listed,
  the counts; route roles regenerated; console store test.
- Docs: API.md (admin), console README, V2_UX §2.11.
- Accept: Ruff, full pytest, console checks; on the server the counts match the maintainer's
  round 8 query (355 / 30) before any recording.

**T13.3 An item's parts (v2)**
- Goal: the tray of an assembled item can show its parts (MQ15).
- Refs: STOCK DELTA R5, R9 (MQ15); FINDER_MAP_SPEC §4.3; P-81.
- Change: `GET /v2/items/{sku}/parts` in a v2 router (workers and admins, like
  `/v2/items/find`; version-gated), reusing
  `order_payload.expand_lines`; API.md; snapshots.
- Tests: plain item; one-level and nested standard BOM (quantities multiplied); a barcode isn't
  resolved here (the SKU comes from a find result); unknown → 404; worker and admin tokens 200;
  `client_v1.json` unchanged, `client_v2.json` +1 route; route roles.
- Docs: API.md, SYSTEM_REFERENCE (v2 routes).
- Accept: Ruff, full pytest with PostgreSQL.

**T13.4 Finder tray, without the map (F1)**
- Goal: FINDER_MAP_SPEC §4.1, §4.3, §4.5 with the round 3–9 decisions: tap an item, see where it
  is and how many; record it when nobody has.
- Refs: STOCK DELTA R3, R9 (MQ1, MQ2, MQ13, MQ15); V2_UX §3.1; P-82, P-83, P-84.
- Change: Android: a pure `ops/FinderLogic.kt` (tray content from the snapshot: locations with
  quantities, the no-stock state, the parts state; the location match of P-83); the tray and the
  location sheet in `FinderScreen`; `OpsRepository.itemParts` (T13.3); *Catat lokasi* into
  `StockScreen` with the lock of P-84. The v1 result row stays as the list. Strings in both
  languages. Version bump when it ships.
- Tests: `FinderLogicTest` (one location, several (`multi`), none, rows at 0 hidden, an assembled
  item with a located and an unrecorded part, the location row matching case and spaces, no match
  for a partial value), the tray updating on a `stocks_update` frame, the parts call failing (the
  tray says the parts couldn't load, the rest still shows), *Catat lokasi* starting Count locked
  to the item; `HardcodedTextTest`, `StringResourcesTest`.
- Docs: V2_UX brief first (§3.1 rewritten as built), client-android README.
- Accept: lint, unit tests; emulator against a local seeded backend; your UX acceptance.

**T13.5 Layout data v2 (F2)**
- Goal: FINDER_MAP_SPEC §3: clusters, landmarks and floor; no rooms or walls; labels.
- Refs: STOCK DELTA R3 (clusters), R9 (MQ3, MQ4, MQ11a, MQ12); R1.3 (location rule); P-85, P-86.
- Change: `tools/warehouse-layout/layout_to_json.py` writes schema `version: 2` (`regions` with
  kinds `cluster`/`stairs`/`lift`/`wc`/`floor`, `outlines`, the location rule) and maintains
  `cluster-locations.json` (P-85); the validation (P-86) as a module the server reuses; the
  committed `warehouse-layout.json` regenerated, the sample bins moved to a test fixture.
- Tests: the converter on `Layout.xlsx` reproduces the committed JSON; floor detection (the
  largest unnamed inside region per floor); default labels for new clusters and written labels
  kept on a re-run; each validation refusal; `Rak` ↔ `101`.
- Docs: `tools/warehouse-layout/README.md` (schema v2, editing labels), FINDER_MAP_SPEC banner.
- Accept: Ruff, tests; the maintainer checks the generated labels and the floor regions on a
  plot of each floor (the README says how).

**T13.6 Layout server (F2)**
- Goal: serve the layout and its labels; record the trial events.
- Refs: STOCK DELTA S4–S6, R9 (MQ11d); P-87, P-88.
- Change: `GET /v2/layout` from read-only `data/warehouse/` (layout and `cluster-locations.json`
  merged, validated at load, cached by mtime); `WAREHOUSE_MAP` setting and
  `features.warehouse_map`; `POST /v2/events`; compose volume; snapshots.
- Tests: ETag and 304; a changed file gives a new ETag; an invalid file → 503
  `layout_invalid` and a log line, the last good layout is never served half-merged; missing →
  404; worker and admin tokens 200, none 401; flag in `/meta` (v1 `/meta` schema unchanged:
  `features` is a free map); events: logged, unknown name 422, too many props 422;
  `client_v1.json` unchanged.
- Docs: OPERATIONS (volume, flag, updating the layout), API.md, SYSTEM_REFERENCE.
- Accept: Ruff, full pytest; the maintainer deploys the data with the flag off.

**T13.7 Location labels in the console**
- Goal: admins read `L2 Cluster 3 · 203` where they read `203` today.
- Refs: STOCK DELTA R9 (MQ11b–d); P-89, P-90.
- Change: a `layout` store (fetch with ETag, kept for the session), `displayLocation` and
  `locationFromInput` in `lib/`; used by Stock & finder (table, item card, to-record tab, search),
  Tasks (count targets) and Orders (pick lines); CSV `location_label`.
- Tests: both functions (id wins over label, unknown id shown raw, no layout → ids), the store's
  304 path, a search by label finding the id's rows.
- Docs: console README, V2_UX §2.11.
- Accept: console checks; your look on the Stock page.

**T13.8 The map in the tray (F3)**
- Goal: FINDER_MAP_SPEC §4.2, §4.4 with round 9: the floor drawn with the item's cluster
  highlighted; labels and typed labels in the app.
- Refs: STOCK DELTA R3, R9 (MQ1, MQ5, MQ11b, MQ11c); WAREHOUSE_MAP_SPEC §7 (drawing, without the
  route and the pin); P-89, P-90, P-91.
- Change: Android: layout cache (ETag, kept offline); the `exact` and `prefix` matchers;
  `displayLocation` and `locationFromInput` in `ops/`, used by every screen that shows or takes a
  location; a Compose floor drawing (clusters, landmarks, outlines, highlight with fill, thicker
  outline and bold label; pinch-zoom and pan); floor chips; cluster tap = the location sheet of
  T13.4; *not on the map* for unmatched locations; events (P-88); the switch (P-91). No "Kamu
  disini" pin, no route. *Full map* screen only if it costs little (MQ1). Version bump when it
  ships.
- Tests: both matchers; both label functions (the round 9 rules); cache offline and 304; flag or
  switch off → text tray only; floor chip choice (most stock first); cluster tap lists the
  cluster's items; events sent once per action and never blocking.
- Docs: V2_UX brief first, client-android README.
- Accept: lint, unit tests; emulator; then the floor **trial** on device day 2 (T6.16): do workers
  open the map, and how often is an item unrecorded (the events).

### Step 14: CI hardening (CI_HARDENING_SPEC, CI_HARDENING_REVIEW, CI_HARDENING_DELTA)

**Closed 2026-12-05** ([archive/CI_HARDENING_DELTA.md](CI_HARDENING_DELTA.md) round 2):
T14.1–T14.6 done (#34, #35, #43, #44, #45). The spec, review and delta are in `docs/archive/`;
CI as it is now: TESTING.md "Continuous integration".

CI only, no CD: no deploy, publish, image push or signing step. Precedence: CI_HARDENING_DELTA >
this plan > CI_HARDENING_REVIEW > CI_HARDENING_SPEC. Decided in delta round 1: `ty` as the
backend type checker (CD1); Flutter CI untouched and outside `ci-ok` (CD2, CQ4); WS2 and WS5
skipped, already enforced by `test_models_match_migrated_schema` and
`test_exports_match_the_app` (CQ3, review §2); the dependency lock bump went first (CQ1, #30,
v0.8.1). One PR per task, in this order: **T14.1 → T14.2 → T14.3 → T14.4 → T14.5**; T14.6 after
T14.1 is green on `dev`. Every new check goes in green (spec §2.3): fix mechanical findings;
suppress the rest per line with `TODO(ci-hardening)` and count them in the PR description.

**T14.1 Pipeline hygiene and `ci-ok` (WS7)**
- Change: `ci.yml`: concurrency cancels PR runs only; `timeout-minutes` on every new or changed
  job; a `changes` job (`dorny/paths-filter`, PRs only) with outputs `backend` (`backend/**`,
  `tools/warehouse-layout/**`: the layout tests read those files), `android`
  (`frontend/client-android/**`, `backend/openapi/**`: the app generates from `v2.json`),
  `admin-web` (`frontend/admin-web/**`, `backend/openapi/**`), each with
  `.github/workflows/**`; jobs run when `github.event_name != 'pull_request'` or their output
  is true. `workflow-lint` (actionlint, pinned image). `ci-ok` (`if: always()`, needs every job
  but `flutter` and later `integration`, and `changes` itself). Every `uses:` outside `flutter`
  pinned to a commit SHA with the version in a comment; `persist-credentials: false` on
  checkout.
- Tests: actionlint locally and in CI; the PR's own run (touches only the workflow, so every
  filtered job runs).
- Docs: TESTING.md CI table; RELEASE.md §2.
- Accept: CI green on the PR and on `dev`; then a docs-only PR runs `changes`, `workflow-lint`,
  `flutter` and `ci-ok` and skips the rest.

**T14.2 Security scans (WS1)**
- Change: `security` jobs (never path-filtered, all in `ci-ok`): gitleaks (pinned image,
  `--redact`, PR commits only on PRs, full history otherwise; `.gitleaks.toml` allowlists
  `docs/external/`, CQ2), Semgrep `p/default` (pinned image, `.semgrepignore`), pip-audit on the
  exported lock with `--disable-pip --no-deps`, `npm audit --omit=dev --audit-level=high` in
  admin-web; `dependency-review` on PRs (`fail-on-severity: high`); `.github/dependabot.yml`
  (`github-actions`, `uv` /backend, `npm` /frontend/admin-web, `gradle`
  /frontend/client-android; minor and patch grouped; `ty` in its own group; no `pub`).
- Tests: a scratch branch with a fake AWS key fails gitleaks without printing it (then deleted).
- Docs: TESTING.md; the PR lists maintainer actions (dependency graph, Dependabot alerts).
- Accept: all scans green on the PR and on `dev`.

**T14.3 Backend type checking and format check (WS3)**
- Change: fix the 55 `ty` errors in `src/` (review §2 WS3) without behaviour changes; per-line
  `# ty: ignore[<rule>]` with a reason only for third-party stub gaps (redis-py, SQLAlchemy
  `rowcount`). `backend` job: `uv run ruff format --check src tests alembic scripts` and
  `uv run ty check` after `ruff check`.
- Tests: full pytest with PostgreSQL unchanged; a deliberate type error fails `backend`.
- Docs: TESTING.md commands; CLAUDE.md definition of done gains `ty check`.

**T14.4 admin-web lint (WS4, console only)**
- Change: `eslint.config.js` (`@eslint/js`, `typescript-eslint`, `eslint-plugin-vue`
  recommended; ignore `src/api/schema.d.ts`, `dist/`); `"lint": "eslint ."`; `npm run lint` in
  `admin-web` after `npm ci`. Dev dependencies only. No Prettier.
- Docs: TESTING.md, `frontend/admin-web/README.md`.

**T14.5 Manual integration job (WS6)**
- Change: an `integration` job on `workflow_dispatch` or the PR label `run-integration`
  (`labeled` added to the PR event types); PostgreSQL and Redis service containers and
  `uv run uvicorn`, no Shopee credentials; waits for `GET /meta`. A pytest module with a new
  marker **`smoke`** (`integration` is taken by the PostgreSQL tests), excluded from the default
  run: `/meta`, admin login, one read per main resource. Not in `ci-ok`.
- Docs: TESTING.md. Playwright against the console (nginx image) is a later follow-up.

**T14.6 Repository settings guide (CQ5)**
- Change: after T14.1 is green on `dev`, a step-by-step guide for the maintainer: `ci-ok` as the
  only required check on `dev` and `master`, the old per-job required checks removed; for
  T14.2, dependency graph and Dependabot alerts on.
- Docs: TESTING.md "Continuous integration" (or RELEASE.md), whichever the guide lands in.

### Housekeeping (any time; D2.1)

- **TH.1**
  - Delete `frontend/client/web/` and `frontend/admin/windows/`.
  - Update README lines 19–20, ARCHITECTURE "Frontends", and Known Limitation #7 (admin only;
    the client web build is dropped).
  - Update TESTING.md Flutter commands if needed.
  - Check `flutter analyze` for both apps.
- **TH.2** Doc drift:
  - package chunk size (docs say 10, code says 50)
  - Known Limitation #6's references to `AGENTS.md` / `GEMINI.md`
  - document or retire the `STOCK_SINGLE_LOCATION_BYPASS` alias (covered by T2.9)
- **TH.3** Drop the Windows operator client ([V2_DELTA.md](V2_DELTA.md) D1, ex V2-2):
  - Delete `frontend/client/windows/`.
  - Supported targets become: operator client **Android only**, admin **web only**. Update
    KNOWN_LIMITATIONS #7 and #8, SYSTEM_REFERENCE §1/§2/§12.1, ARCHITECTURE "Frontends",
    README, and TESTING if it mentions Windows.
  - `flutter analyze && flutter test` in `frontend/client`.

### Step 15: Console worker colours and order jump (CONSOLE_UX_SPEC, CONSOLE_UX_DELTA)

**Closed 2026-12-06** ([archive/CONSOLE_UX_DELTA.md](CONSOLE_UX_DELTA.md) round 2): T15.1
and T15.2 accepted after the v0.9.0 deploy. The spec and delta are in `docs/archive/`; what is
built: SYSTEM_REFERENCE (console, worker colours, `?sn=`) and V2_UX §2.5, §2.12.

Frontend only, in `frontend/admin-web`. Precedence: CONSOLE_UX_DELTA > this plan >
CONSOLE_UX_SPEC. All questions decided in delta round 1. T15.1 and T15.2 are independent; one
PR each. UX acceptance is pinned for later (delta UX-A, TODO.md).

**T15.1 Worker colours (WC1–WC6)**
- Goal: see at a glance who claimed each order.
- Refs: spec §2, delta round 1, P-92.
- Change: `lib/workerColor.ts` (P-92) with a composable reading `stores/workers.ts` and the
  theme; `OrderCard.vue`: `box-shadow: inset 4px 0 <colour>` on claimed cards, a dot before the
  owner name; unclaimed unchanged (WC4). A small `WorkerDot.vue` used by `TasksView.vue` section
  headers, `ScanRow.vue`, `WorkersView.vue`, `DayGroup.vue` (dot only, WC3).
- Tests: `workerColor.test.ts`: stable per name, only palette entries, distinct for ≤12
  workers, tie-break order independent of input order, unknown name = plain hash, light and
  dark differ; an `OrderCard` test: line for a claimed card, none for an unclaimed one.
- Docs: V2_UX.md Orders and Tasks sections; SYSTEM_REFERENCE console section.
- Accept: build, lint, typecheck, Vitest green; UX acceptance pinned (UX-A).

**T15.2 Order jump from Tasks (OJ1–OJ5)**
- Goal: an order number on Tasks lands on that order, not just on the Orders page.
- Refs: spec §3, delta round 1, P-93.
- Change: `TasksView.vue`: desktop cell links to `/orders?sn=<sn>`, mobile card becomes the
  link (OJ5). `OrdersView.vue`: on `?sn=`, Ongoing (mobile: Orders tab); clear hiding filters
  with a toast (OJ1); open its status group and card; `scrollIntoView` (centre; instant with
  reduced motion); fading outline (OJ2); drop the query. Not found after load: History with
  that search and a message (OJ3). `OrderCard.vue` and `PairedBoard.vue` rows get `data-sn`.
  i18n strings in `en.ts` and `id.ts`.
- Tests: Vitest for the tab switch, filter clearing, group and card opening, the scroll call,
  query removal, the History fallback, and both Tasks link forms.
- Docs: V2_UX.md §2.12 and Orders; SYSTEM_REFERENCE (the `?sn=` deep link).
- Accept: build, lint, typecheck, Vitest green; UX acceptance pinned (UX-A).

### Step 16: Shopee package reconciliation

Planned 2026-12-06 from live data and a Shopee `get_order_detail` check (the findings are the Cause below).
No spec or delta: the scope is one bug. The maintainer's answers: stale package rows are marked
**superseded** (not deleted); dead Shopee packages are **kept and filtered**; the migration is
accepted. Everything below not marked ✅ is a planning default the maintainer can veto.

**Cause.** `sync_shopee_orders_to_db` only inserts and updates `shopee.order_info`. When Shopee
re-arranges a shipment it issues a new `package_number` and keeps the old one in `package_list`
as `LOGISTICS_INVALID` or `LOGISTICS_REQUEST_CANCELED`; a package that Shopee stops returning
stays in our table forever. The console counts `order.info.length` as the packages
(`lib/orders.ts` `packageCoverage`, `packState`; `OrderCard.vue`; `PairedBoard.vue`), so such an
order looks split and stays *partly packed*. `split_up` is no signal: Shopee sets it on
re-arranged orders too. Separately, orders frozen at `SHIPPED` stop refreshing (T16.6).

- **P-257 ✅** Superseded rows are kept with `order_info.superseded_at` (nullable timestamptz).
- **P-258 ✅** Dead Shopee packages stay stored; they are filtered when counted or shown.
- **P-259** A package is *live* when `superseded_at IS NULL` and its status is not
  `LOGISTICS_INVALID` / `LOGISTICS_REQUEST_CANCELED`. A real split is 2+ live packages.
- **P-260** Reconcile only for an order whose chunk was fetched and whose `package_list` is
  not empty; a failed chunk or an empty list supersedes nothing. A returned package clears its
  `superseded_at`.
- **P-261** Superseded and dead tracking numbers still match scans (an old label resolves to
  its order) but never count towards live totals.
- **P-262** The v1 contract stays as is: `info` is not filtered; each entry gets an additive
  `live: bool` (`client_v1.json` may only grow). The console uses it. A frozen v1 client keeps
  showing every package.
- **P-263** Existing stale rows are cleaned by a one-off script (`--confirm`), not by widening
  the sync window.

Dependencies: T16.1 → T16.3 → T16.4. T16.2 before T16.3 (needs the constraint to key on).
T16.5 after T16.3. T16.6 anytime.

**T16.1 Enum and dead statuses**
- Goal: the enum matches Shopee; one place says which statuses are dead.
- Refs: P-259.
- Change: `ShopeeLogisticsStatus`: add `PENDING_ARRANGE` and `COD_REJECTED`, rename the member
  value to `LOGISTICS_REQUEST_CANCELED` (live data uses one L). `DEAD_LOGISTICS_STATUSES` next
  to it. Nothing else reads the enum today.
- Tests: the enum values against a literal list; the dead set.
- Docs: SYSTEM_REFERENCE (order data).
- Accept: Ruff, `ty`, pytest green.

**T16.2 Migration: `superseded_at` and uniqueness**
- Goal: a package row is one per `(order_sn, package_number)`, and can be marked superseded.
- Refs: P-257.
- Change: first run on the server a duplicate check
  (`SELECT order_sn, package_number, count(*) FROM shopee.order_info GROUP BY 1,2 HAVING count(*) > 1`);
  the migration **fails** with a clear message on duplicates rather than pick a winner. Then
  add `superseded_at` and `UNIQUE (order_sn, package_number)`; downgrade drops both. Additive.
- Tests: the migration gate; a test that a duplicate insert fails.
- Docs: SYSTEM_REFERENCE migration table and `order_info` columns.
- Accept: migration gate green; maintainer ran the duplicate check on the server first.

**T16.3 Reconcile in the sync**
- Goal: rows Shopee no longer returns are superseded; the live set matches Shopee.
- Refs: P-259, P-260.
- Change: `sync_shopee_orders_to_db` keys `existing_infos` on `(order_sn, package_number)`; after
  the upserts of an order, set `superseded_at = now` on its rows missing from the returned
  `package_list`; clear it on rows returned. `ODPackageList` unchanged.
- Tests: re-arrange (a new number appears, the old row is superseded); a package that returns;
  a failed chunk; an empty `package_list`; the same package number on two orders; a dead status
  stays stored and unsuperseded. Both `STOCK_LOCATION_MODE`s are not involved (no stock).
- Docs: SYSTEM_REFERENCE sync section; KNOWN_LIMITATIONS #18 cross-reference.
- Accept: full pytest with PostgreSQL green.

**T16.4 Live flag and console**
- Goal: the console counts live packages; the contract grows additively.
- Refs: P-262, P-261.
- Change: `ShopeeOrderInfoResponse.live` (computed from P-259), regenerate
  `frontend/admin-web/src/api/schema.d.ts`. `lib/orders.ts` (`packageCoverage`, `packState`),
  `OrderCard.vue` and `PairedBoard.vue` count `info.filter(i => i.live)`; label matching still
  uses all tracking numbers (P-261). Check the Flutter admin (`frontend/admin`) and Android
  client for any package count (today they only read pickup code and tracking numbers).
- Tests: `client_v1.json` unchanged or grown; backend response test; Vitest for coverage, state
  and the split line with one live + one dead package; both layouts of the card (desktop and
  below 768 px) checked.
- Docs: SYSTEM_REFERENCE, V2_UX.md Orders.
- Accept: backend gate; `flutter analyze && flutter test` where touched; console build, lint,
  typecheck, Vitest green.

**T16.5 Cleanup script**
- Goal: reconcile the orders already stale.
- Refs: P-263.
- Change: `scripts/reconcile_packages.py`: dry run by default, `--confirm` to write; selects
  orders with more than one `order_info` row, refetches them through the sync's chunk fetcher
  and reconciler (T16.3), prints counts only, no buyer data. Run after the migration.
- Tests: the selection, dry run writes nothing, `--confirm` supersedes.
- Docs: `docs/OPERATIONS.md` (command), `docs/TESTING.md`.
- Accept: ruff, `ty`, pytest green; maintainer ran it on the server.

**T16.6 Document the frozen-at-SHIPPED limit**
- Goal: say that an order stops refreshing once it is `SHIPPED` and past the list window.
- Change: KNOWN_LIMITATIONS #19 (cause: `local_active_order_sns` takes only
  `ACTIVE_ORDER_STATUSES`; countermeasure: incremental sync, SHOPEE_SYNC_REVIEW Step C); the
  TODO item is closed out here.
- Accept: docs only.

### Step 17: Console Finder tray (CONSOLE_FINDER_TRAY_SPEC, CONSOLE_FINDER_TRAY_DELTA)

Planned 2026-12-06 from the spec (checked against `dev` @ `9982d88`) and delta rounds 1–2.
Console only; no migration; `client_v1.json` unchanged. Ships in **v0.11.0** as a normal
feature. Everything below not marked ✅ is a planning default the maintainer can veto.

- **P-264 ✅** The map follows the server's `WAREHOUSE_MAP` (`/meta` `features.warehouse_map`);
  no layout or the flag off → no head and no map (delta Q1).
- **P-265 ✅** Desktop grid on the Stock tab: left column two rows (tables, map), right column
  the sidebar over the full height. The map is collapsed behind a head bar (*Peta ▸*) and
  expands when an item, a bin result or a cluster is selected; the head collapses it. A manual
  collapse sticks for the session (store, not `localStorage`). The table area is about 45 vh
  with internal scroll while the map is open (delta Q2, Q9).
- **P-266 ✅** One `selection` (`{kind:'item', sku}` or `{kind:'location', location}`) drives the
  sidebar, the map highlight and the table row. A location selection shows the items stored
  there (delta Q5).
- **P-267 ✅** Phone: the same head under the toolbar; the map inline (at most about 50 vh); the
  tray is a non-modal bottom panel (half height, *Perbesar* to 80 %, ✕) that collapses the map
  while expanded; items opened from *To record* and *Changes* keep the full-width drawer
  (delta Q4, Q11).
- **P-268 ✅** The map is SVG with pointer events: no new dependency. Zoom 1–5×, drag, ＋ −
  reset; a cluster is a focusable button with an `aria-label`; a highlighted cluster is never
  shown by colour alone (as on Android).
- **P-269 ✅** No *Catat lokasi*, no parts of assembled items (pinned in TODO.md), no trial
  events (delta Q6, Q7).
- **P-270** Map logic lives in `lib/floorMap.ts` (`clusterFor` with `locationRule` exact/prefix,
  `mapPlan`, `regionAt`), the same rules as `WarehouseLayout.kt` and the server's
  `layout_data.py`; the `Layout` type in `lib/locations.ts` grows `grid`, `outlines`, `cells`,
  `labelAt` (all optional, so labels keep working on an older file).

Dependencies: T17.1 → T17.2 → T17.3 → T17.4 → T17.5. T17.6 last.

**T17.1 UX brief**
- Goal: the two layouts and the states drawn before code (as for every screen rebuild).
- Change: `docs/UX.md` §3.6 draft (Finder tray as built-to-be: the head, the states, the phone
  panel); a prototype under `docs/prototypes/` only if the maintainer asks.
- Accept: the maintainer's go-ahead on the brief.

**T17.2 Layout types, `/meta` flag, pure map logic**
- Goal: the data the map needs, tested without a DOM.
- Refs: P-264, P-270.
- Change: widen `Layout` in `lib/locations.ts`; `lib/floorMap.ts`; a `meta` read for
  `features.warehouse_map` (or an existing store if there is one).
- Tests: `floorMap.test.ts` (exact and prefix rules, a location on no cluster, several floors
  ordered by stock, `regionAt` on a cell run edge, a layout without `grid` yields no map).
- Accept: Vitest, `vue-tsc`, ESLint.

**T17.3 `FloorMap.vue`**
- Goal: render a floor, highlight, zoom, tap, keyboard.
- Refs: P-268.
- Change: SVG from `grid`, `outlines` and region `cells`; labels; highlight with fill, thick
  outline and bold label; zoom and pan; focusable clusters.
- Tests: component test (clusters rendered, highlight, tap emits the region, a non-cluster
  region does not, keyboard Enter).
- Accept: Vitest; looked at in a browser.

**T17.4 Selection and the page layout**
- Goal: the desktop grid, the head, the selection model, the location list.
- Refs: P-265, P-266.
- Change: a small `stores/finderTray.ts` (selection, open state, manual-collapse flag);
  `StockView` grid; `FinderMapHead.vue`; `LocationItems.vue` (items at a location); floor chips.
- Tests: store (selection opens the map, manual collapse sticks, manual open re-arms), view
  (matchMedia stub: grid areas, no layout or flag off → today's page, row → highlight, cluster
  → location list).
- Accept: Vitest; checked at desktop width.

**T17.5 Phone**
- Goal: P-267.
- Change: the head and inline map below 768 px; the bottom panel; the map collapses while the
  panel is at 80 %; the drawer stays for To record and Changes.
- Tests: view tests under the mobile stub (panel instead of the aside, auto-collapse).
- Accept: Vitest; checked at 390 px (UX.md §1.3).

**T17.6 Close out**
- Goal: docs match the build; TODO and the tracker closed.
- Change: UX.md §3.6 as built, SYSTEM_REFERENCE (console Stock & finder), TODO.md §5 item and
  the backlog row "A map in the console" removed; the spec and delta moved to `docs/archive/`
  with a dated banner and a row in its README (planning flow step 6); the strings in EN and ID.
- Accept: ruff untouched, `npm run typecheck`, lint, Vitest, build and `check:api` green;
  both widths checked; the maintainer's UX acceptance.

### Step 18: Tokopedia and TikTok Shop orders (MARKETPLACE_DELTA, CATALOG_DATA_DISCUSSION)

Planned 2026-12-11 from delta rounds 1–10 and findings F1–F40, checked against
`docs/marketplace-sandbox-session` with `dev` merged. **Not started: each task needs the
maintainer's go-ahead.** Ships in v3. v1 is already out of use and is removed **after** v3, so
`client_v1.json` only grows additively here. Anything below not marked ✅ is a default the
maintainer can veto.

**The shape.** Three moves, each reviewable alone: rename the database without changing behaviour
(T18.1), make room for a second marketplace and give the API neutral names (T18.2, T18.3), then
add Tokopedia. One TikTok Shop connection brings both platforms' orders. They share the orders
table with Shopee's, so claiming, picking, outbound, history and retention work on them.

- **P-271 ✅** (MQ2, Round 10) Renames; data and keys are kept:

  | Now | Becomes |
  |---|---|
  | `shopee.orders` | `marketplace.orders` |
  | `shopee.order_info` | `marketplace.packages` |
  | `shopee.order_item_list` | `marketplace.order_lines` |
  | `shopee.order_recipient_address` | `marketplace.recipients` |
  | `warehouse.bom_headers_marketplace`, `bom_details_marketplace` | `warehouse.listing_boms`, `listing_bom_parts` |
  | their `shopee_id` | `source` + `listing_id` |
  | `/shopee/orders…`, `shopee_orders_update`, `get_shopee_orders` | `/orders…`, `orders_update`, `get_orders` |

  `warehouse.shopee_items` is dropped. Kept: `order_sn` (already a general order number, in over
  400 places and in the client contract) and everything that is really Shopee's (its service,
  tokens, IP check, permissions).
- **P-285 ✅** (Round 10) **An id somebody else issued is a string; our own row numbers are ints.**
  `item_id` and `model_id` on order lines and `listing_id` become text. Shopee's numbers are
  turned into text where they arrive; its variant `0` ("no variant") stays NULL.
- **P-286 ✅** (Round 10) `marketplace.orders` gains `source` (the connection: `shopee`, `tiktok`)
  and `platform` (where the buyer ordered: `shopee`, `tokopedia`, `tiktok_shop`, or an unfamiliar
  one as it came), plus `marketplace_status` and `delivery_option`. Syncs filter on `source`;
  people see `platform`. `order_sn` stays the only key, because a scan holds nothing but the
  number: if a sync meets a number that another source owns, it raises an issue and never
  overwrites.
- **P-272** A Shopee call never carries another source's order number: Shopee's queries filter on
  `source`, and the fetch itself drops anything that isn't 14 characters.
- **P-273** The TikTok client may make five calls: token get, token refresh, shops, order search,
  order detail. The published app has permissions that may allow more (Round 4), so the server
  refuses every other call.
- **P-274** `TIKTOK_SYNC` = `off` (default), `shadow` (reads and maps, logs counts and issues,
  stores no order) or `on`.
- **P-275** Tokens live in Redis beside Shopee's. The access token (7 days) is refreshed when less
  than 2 days are left; a failed refresh is retried and stops nothing while the token still works.
  The authorization (about 90 days) warns devs from 14 days before its end.
- **P-276 ✅** Every 5 minutes (MQ10), sharing the Shopee pause. Reads orders by `update_time`
  since the last good run minus 10 minutes; the first run reads 2 days. Hourly, our open orders are
  read again by id. The cursor is kept in Redis and moves only after a fully good run.
- **P-277** Status map: `AWAITING_SHIPMENT` → `READY_TO_SHIP`; `AWAITING_COLLECTION` →
  `PROCESSED`; `IN_TRANSIT` → `SHIPPED`; `DELIVERED` → `TO_CONFIRM_RECEIVE`; `COMPLETED` and
  `CANCELLED` as they are. `UNPAID` and `ON_HOLD` are skipped. Anything else is an issue
  (P-279). An order we never stored that is already delivered, completed or cancelled is skipped.
- **P-278** Quantity = the order's lines with the same `sku_id`, leaving out cancelled lines.
  `product_id`, `sku_id` and `seller_sku` go where Shopee's item id, variant id and SKU go, so the
  listing BOMs work as they are.
- **P-279 ✅** (D2, LQ1, LQ2) New table `marketplace.order_issues`: source, order id, reason, first
  and last seen, resolved. Unknown status, missing deadline or missing field; never buyer data.
  Admins see open issues and unmapped lines. Only devs see an unfamiliar platform, the
  authorization's end and "no Tokopedia order for 2 days" (calendar days, business time).
- **P-280 ✅** (MQ11, MQ12) One order is one parcel; a `split` or `combined` tag is only logged. An
  unscanned instant or same-day order is never reported as missing.
- **P-281** (MQ4) The server decides what a scanned code is: 14 characters starting with six digits
  → ask Shopee; 18 digits → ask TikTok; anything else is never sent to a marketplace as an order.
  No configurable barcode rules.
- **P-282** (MQ3) Picks deduct stock like Shopee's. At switch-on operators stop picking these
  orders loose, so nothing is deducted twice.
- **P-283** (MQ1, Round 10) In v3 the old route, command and frame names keep working beside the
  new ones, so no app build breaks. They go with the v1 clean-up after v3 (TODO.md §6).
- **P-284** The Shopee sync refactor stays its own v3 step. Nothing here needs it.

Dependencies: T18.1 → T18.2 → T18.3 → T18.4 → T18.5 → (T18.6, T18.8, T18.9, T18.10) → T18.12 →
T18.13. T18.7 after T18.1. T18.11 waits for MQ8 and blocks nothing.

**T18.1 Rename the database, ids as text**
- Goal: neutral names and safe ids, with no change anyone can see.
- Refs: P-271 (tables), P-285.
- Change: one migration: create schema `marketplace`; `SET SCHEMA` and `RENAME` (no data copied);
  the four id columns to text (`USING id::text`; the BOM foreign key dropped and re-added);
  listing BOM key `(source, listing_id)`, with `source` from today's `marketplace` text (all
  `SHOPEE`; anything else stops the upgrade); drop `warehouse.shopee_items` and the empty
  `shopee` schema. Models, queries (`stock_coverage` has raw SQL), scripts, `seed_dev`; the import
  reads listing ids as text (T18.7 adds its checks) and ignores a `shopee_items` sheet, whose
  target goes from the API, console and script. `init.sql` stays: older migrations need
  `shopee` to exist on an empty database. Test schema lists and the migration gate.
- Tests (PostgreSQL): upgrade keeps every row and link; downgrade restores it, with
  `shopee_items` empty; a Shopee order resolves to the same items before and after; a 19-digit
  listing id is kept exactly through the import. **The last one fails today.**
- Accept: the full suite, the migration gate and `client_v1.json` unchanged.

**T18.2 Room for a second marketplace**
- Goal: other marketplaces' orders can be in the table without harming the Shopee sync.
- Refs: P-286, P-272. **Risk: today `local_active_order_sns` sends every open order's number to
  Shopee. One TikTok id among them may fail the whole 50-order request (CQ9 is unanswered), which
  would stop open Shopee orders updating.**
- Change: migration (four columns; existing orders are `shopee`); the `source` filter in
  `local_active_order_sns` and `multi_package_order_sns`; the 14-character guard in
  `fetch_chunk_details`; `platform` and `delivery_option` in the order payload; OpenAPI exports
  and `schema.d.ts`. The downgrade stops with a message if any other source's order is stored.
- Tests (PostgreSQL): a stored TikTok order never reaches a Shopee request, by sync, claim or
  `reconcile_packages`; a Shopee order with a number TikTok owns is refused, not overwritten.
- Accept: the migration gate; the Shopee sync behaves as before.

**T18.3 Neutral API names**
- Goal: the API stops saying "Shopee" where it means any order.
- Refs: P-271 (routes), P-283.
- Change: new routes and the `get_orders` command beside the old; order frames sent under both
  names; the console and Android use the new ones; `API.md`.
- Tests: both names give the same answer; `client_v1.json` unchanged; an app that knows only the
  old names still gets its orders.
- Accept: console at both widths; Android on the MT67 AVD.

**T18.4 TikTok connection**
- Goal: the server can read the shop and keep itself authorized.
- Refs: P-273, P-275; findings F2, F16–F19; `tools/marketplace-sandbox/` as the reference.
- Change: `services/tiktok/client.py` (signing, the allow-list, success only on `code` 0, 429
  with `Retry-After`) and `tokens.py`; `scripts.tiktok_connect` (prints the link, asks for the
  redirect address hidden, checks `state`, stores tokens and the shop); settings in
  `.env.example`, the app secret as a Docker secret; OPERATIONS.
- Tests: the documented signature example; any other call refused before it is sent; errors with
  HTTP 200; a failed refresh keeps the working token; nothing secret in logs.
- Accept: connects to the Development Shop.

**T18.5 The sync**
- Goal: orders arrive, change and close by themselves.
- Refs: P-274, P-276–P-280; F18, F23, F26, F27, F33.
- Change: `services/tiktok/mapping.py` (pure) and `sync.py`; upsert under the existing
  `SYNC_UPSERT_LOCK_KEY` (a number another source owns is an issue, P-286); superseded packages as in T16.3; `close_shipped_outbound` and the same
  broadcasts after it; migration for `marketplace.order_issues`.
- Tests: one per status; a bulk order's units; cancelled lines; no deadline; id-less stub; unknown
  platform still stored, with the warning; unknown status is an issue and not pickable; a failed
  page moves no cursor; shadow stores no order; an open scan closes when its order ships.
- Accept: shadow, then on, against the Development Shop.

**T18.6 Claiming a new order**
- Goal: an order scanned before the sync saw it can be claimed.
- Refs: P-281; T12.1.
- Change: `_claim_after_lookup` picks the marketplace by the code's shape; `ORDER_SN_SHAPE` is
  narrowed to 14 characters.
- Tests: 18 digits asks TikTok only; 14 characters asks Shopee only; 12 and 19 digits ask nobody;
  a TikTok failure is still a 404.
- Accept: `client_v1.json` unchanged.

**T18.7 Import checks**
- Goal: the workbook can't bring in damaged ids or untidy data.
- Refs: CATALOG_DATA_DISCUSSION revision 2.
- Change: an id that Excel stored as a number over 15 digits is an error that blocks, naming the
  row; the `MarketPlace` column gives the source (Shopee; TikTok or Tokopedia → `tiktok`; empty →
  Shopee; anything else is an error); §3's checks on SKUs and quantities.
- Tests: each error; Shopee's numeric ids import as before.
- Accept: a dry run of the real workbook on the server gives the same counts as before.

**T18.8 What needs attention**
- Goal: nothing is dropped without somebody seeing it.
- Refs: P-279, CD3.
- Change: `GET /admin/order-issues` (console accounts): open issues, and unmapped lines of open
  orders from **every** marketplace, ids as strings (19 digits don't fit a JavaScript number);
  a list and banner on the Orders page for admins; the technical warnings behind a new dev-only
  permission, checked by the server.
- Tests: admin against dev access; an issue resolves when its order becomes readable; the alarm
  stays quiet while the sync is off or failing.
- Accept: both widths (UX.md §1.3); EN and ID.

**T18.9 Console orders**
- Goal: the marketplace is visible, and urgent orders look urgent.
- Refs: P-280; Round 8.
- Change: a marketplace mark and filter on cards, pairs and history; `isInstant` reads
  `delivery_option` first, then the courier name, with hyphens treated as spaces.
- Tests: each of the four Tokopedia urgent options; every Shopee courier classified as today.
- Accept: both widths; EN and ID.

**T18.10 Android**
- Goal: operators see which marketplace an order is from.
- Change: the mark on the order card; wording that says "Shopee" where it now means any
  marketplace. No change to scanning: its six-digit rule already lets TikTok ids through.
- Tests: an order with and without the new field.
- Accept: at the MT67's size; the Flutter apps untouched.

**T18.11 Claiming from a Tokopedia label** (blocked: MQ8, device day)
- Goal: one scan of the label claims the order.
- Change: none if the label carries the order id as a barcode. Otherwise claiming also accepts a
  tracking number we have stored.

**T18.12 Switch-on**
- Goal: live without surprises.
- Refs: P-274, P-282.
- Change: a DEPLOY_RUNBOOK section for the maintainer: back up, migrate (the old version can't run
  on the renamed database, so **rolling back means `alembic downgrade` first**, and only before
  TikTok orders are stored; after that, turn the sync off instead), connect, `shadow` for a day,
  compare its counts with Seller Center, tell operators, `on`. `off` again stops new orders; those
  already stored stay. **Publish the new scanner app only once the server has settled:** it calls
  the T18.3 routes, which a rolled-back server doesn't have, and Android can't go back a version.
  Before the v3 deploy, create `.secrets/tiktok_app_secret` (empty until TikTok is connected):
  `compose.prod.yaml` names it (T18.4).
- Accept: the maintainer's go-ahead at each stage; SKUs filled in first (at most 34 listings).

**T18.13 Close out**
- Goal: docs match the build.
- Change: SYSTEM_REFERENCE, API, OPERATIONS, KNOWN_LIMITATIONS; the marketplace files moved to
  `docs/archive/` with banners; TODO.md.

---

### Step 19: Compact console and order fixes (CONSOLE_COMPACT_SPEC, CONSOLE_COMPACT_DELTA)

Intro, planning defaults P-287–P-292 and the open tasks are in
[IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) until the step's last task is done.

**T19.1 Small fixes** (delta Q3–Q5, Q9)
- Goal: the sidebar scrolls, the TikTok Shop mark is black/white, no text says Tokopedia isn't
  integrated, and *Sync orders* syncs both connections and says what it did.
- Refs: spec §3.2–§3.5, P-288, P-289.
- Change: `AppShell.vue` menu `flex-shrink: 0`; `MarketplaceMark.vue` theme-aware TikTok colour;
  `paired.strayNote`, `close.strays`, `day.straysNote`, `history.scanLeft` (EN, ID) and the two
  comments; backend `tiktok.sync.sync_for_console()` returning an outcome, the endpoint (P-288),
  route roles snapshot; console `stores/orders.ts` `sync()` calls it, `SyncActions` shows a
  message per outcome. Backend 1.1.0.
- Tests: the menu doesn't shrink (CSS rule present, scroll in a short window checked in a
  browser); the mark's colour per theme; the texts no longer name Tokopedia; backend outcomes
  (off, ok, recent ok, recent failed, running, failed) and the endpoint (calls both, refresh,
  answer shape, roles); console message per outcome.
- Docs: UX.md §3.4 (*Sync orders*), SYSTEM_REFERENCE §7.1 (triggers), OpenAPI regenerated and
  `check:api`.
- Accept: definition of done; the sidebar scrolls at 1366×500.

**T19.4 Size tokens and the shell** (Q1, Q2, Q12)
- Goal: the console at 100 % zoom looks like today's at 80 %, and the size can be changed.
- Refs: spec §3.1 options A and C (shell part), P-287, P-291, P-293.
- Change: `lib/size.ts` (the setting, like `lib/theme.ts`) and the tokens built from its factor:
  `themeOverrides` in `App.vue` and CSS variables on the root; *Size* in the account menu; `AppShell.vue` top
  bar, sidebar and drawer on the tokens; `ShopeeIpBanner` and the attention alerts as one-line
  strips with *Details*; on desktop the page title in the top bar. Hand-set sizes in the shell
  move to the tokens.
- Tests: the overrides hold the 0.8 values by default and follow the setting; the setting is kept
  and read back like the theme; banners fold; existing shell tests.
- Accept: at 1600×750 and 390 px the shell matches today's at 80 % (screenshots side by side).

**T19.2 Timestamp probe** (Q6)
- Goal: real samples of the times both marketplaces give, before T19.3's rule is final.
- Refs: spec §3.6, P-290.
- Change: `scripts/shopee_order_probe.py --times` (adds `pay_time`, `payment_method`,
  `pickup_done_time` to the optional fields; prints `order_status`, `create_time`, `update_time`,
  `pay_time`, `pickup_done_time`, `ship_by_date`, `days_to_ship`, `cod`, `payment_method` per
  order; no buyer data); `scripts/tiktok_order_probe.py` reading orders by id or the latest
  N awaiting shipment (`status`, `commerce_platform`, `is_cod`, `create_time`, `paid_time`,
  `update_time`, `rts_time`, `rts_sla_time`, …). Times also on the business clock. Read-only.
  OPERATIONS *Order timestamps (read-only, T19.2)* for the maintainer.
- Built (2026-12-12): both scripts, `tests/test_shopee_order_probe.py` (+3),
  `tests/test_tiktok_order_probe.py` (6).
- Tests: the printed summary holds no buyer field.
- Accept: the maintainer's samples (a prepaid and a COD Shopee order, one Tokopedia / TikTok
  order seen in *awaiting shipment*) recorded in the delta; P-290's rule kept or corrected.

## 5. Backlog (not scheduled)

**Moved to [TODO.md](../../TODO.md) §6 (parked) and §7 (backlog) on 2026-12-05**, when v2 closed
(V2_DELTA Delta 18), sorted by area. The list as it stood is in git history (the commit before
the close-out). New backlog items go to TODO.md.

---

## 6. Finding coverage

Every finding in the base review maps to a task or to an explicit deferral.

| Finding | Task | | Finding | Task |
|---|---|---|---|---|
| F-C1 | T1.1 | | F-M5 | T4.5 |
| F-C2 | T1.2 | | F-M6 | T4.6 |
| F-C3 | T2.5 + T2.6 | | F-M7 | T2.8 |
| F-C4 | T2.2 | | F-M8 | T4.3 *(placed in planning)* |
| F-H1 | T4.1 | | F-M9 | T2.7 |
| F-H2 | T4.5 | | F-M10 | T1.7 |
| F-H3 | T1.3 | | F-M11 | T1.8 |
| F-H4 | T1.4 | | F-M12 | T4.2 |
| F-H5 | T1.5 | | F-M13 | T4.5 |
| F-H6 | T4.3 | | F-M14 | T2.3 |
| F-H7 | closed (D1.2) | | F-M15 | T2.1 + T2.4 |
| F-H8 | backlog: client v2 (D1.2) | | F-M16 | T2.2 |
| F-H9 | T2.12 *(placed in planning)* | | F-M17 | T2.13 *(placed in planning)* |
| F-M1 | T1.6 | | F-M18 | T5.1 (`ws` ticket: frozen, accepted) |
| F-M2, F-M3 | T4.8 | | Low items | T3.1 (versions), T2.9 (alias), T2.2 (deps), T5.3–T5.4, TH.1–TH.2; Dockerfile migrate-on-start accepted (D1.2) |
| F-M4 | T4.8 + T0.2 (WS 403 check) | | WS error string frames | T1.9 *(placed in planning)* |

### 6.1 v2 decision coverage

| Decision (V2_DELTA) | Task |
|---|---|
| V2-5 + D1 `/v2` scope, P-10, P-11 | T6.3 |
| D1 `/console/` | T7.1 |
| D1 APK served by the backend, Q5 | T6.5 (T8.2 device credential later) |
| D1 TH.3 Windows dropped | TH.3 |
| Q1 MT67 keyboard wedge (Q22 broadcast API pinned) | T6.15a, T6.14 |
| Q6 option C, stage 1 | T6.11 (stage 2: live 2026-12-06, OPERATIONS "Domain access") |
| Q7 directories | T6.10, T7.1 |
| Q9 device token (revisited: key signatures now, token in T8.2; V2_WORKER_SWITCH_DELTA W3) | T8.1, T8.2 |
| Worker switch W1–W9 (V2_WORKER_SWITCH_DELTA), P-23–P-27 | T8.1, T8.4a, T8.6, T8.7 |
| Tasks T1–T13 (V2_TASKS_DELTA), P-28–P-32 | T9.1–T9.4 |
| Stock S1–S12 (V2_STOCK_DELTA) | T6.15e, T6.15d, T6.25, T6.26, T7.13; rounds 3–9 (FINDER_MAP_SPEC): T13.1–T13.8 |
| Q10, Q19, Q24 sessions, instant revocation | T6.2 |
| Q11 no local JWKS | T6.11 |
| Q12 Android deps, Q18 identity and signing | T6.10 |
| Q13 Vue deps | T7.1 |
| Q14 committed OpenAPI files | T6.1 |
| Q15 no device owner, Q16 `adb`, Q17 rehearsal | T6.14, T6.16 |
| KNOWN_LIMITATIONS #10 (release manifest) | T6.10, T6.14 |
| Pinned: Q8 retirement, Q20 pilot, Q21 Google registration, Q25 sync review | T7.11 / T6.16 / your task / backlog |
| Delta 5: Q26 rebuild not port, Q27 device day postponed, Q28–Q30 per-screen loop | T6.15, T7.3–T7.9 (`docs/V2_UX.md`); T6.14 step 6 and T6.16 wait |

---

## 7. Progress tracker

Status values: `todo` · `in progress` · `done` · `blocked` · `skipped`. Update the row in the
same change as the task.

| Task | Status | Notes |
|---|---|---|
| T0.1 | done | `.coverage` added to `backend/.gitignore` |
| T0.2 | done | snapshot `tests/contracts/client_v1.json`; WS frame + 403 handshake tests |
| T0.3 | done | `tests/integration/` (alembic from empty, full down/up round trip, model drift check); `compose.test.yaml` gains `test-postgres` |
| T0.4 | done | baseline (2026-11-20, Python 3.14.10): 138 passed, coverage 66.4 %, Ruff lint clean, 19 files not Ruff-formatted (left as is); `flutter analyze` clean in both apps. Docker socket unavailable to the agent; PostgreSQL tests ran against a rootless Podman `postgres:18.4-alpine` |
| T1.1 | done | renamed to `active_orders_query()` |
| T1.2 | done | `KEY_RETENTION_SECONDS`; hourly prune; cancel never prunes |
| T1.3 | done | exact matches use `lower() =`; substring search escapes `\ % _` |
| T1.4 | done | P-2 applied: done orders → 409 "Order already completed" |
| T1.5 | done | `queries.get_refresh_token` now unused (T5.3) |
| T1.6 | done | |
| T1.7 | done | |
| T1.8 | done | |
| T1.9 | done | **New finding fixed:** `users_update` WS frames sent every user's `password_hash` to admin sessions (ORM rows passed through `jsonable_encoder`). Now `UserResponse` only |
| T2.1 | done | P-1 applied (unset = production). **Deviation:** `compose.yaml` does not set `APP_ENV` (it is read from the env file), because hard-coding `development` there would defeat fail-closed for deployments still on the base file. `compose.test.yaml` and `.env.example` set `development`. Staging uses production rules. API docs are switched off (T2.4) instead of refusing startup |
| T2.2 | done | `compose.prod.yaml` uses Compose `!reset`/`!override` (needs v2.24.4+). Prod image built and checked with Podman: alembic + uvicorn present; no dev or `fastapi-cloud` packages. P-8 applied; `httpx` added to the dev deps (the TestClient needed it via `fastapi[standard]`) |
| T2.3 | done | |
| T2.4 | done | |
| T2.5–T2.7 | done | Create returns 200 (matches the admin app's `== 200` convention). Reset and delete are client accounts only. Dormant switch verified by enabling it temporarily (9/9 tests pass), then restored |
| T2.8 | done | |
| T2.9 | done | merge command still T4.3 |
| T2.10 | done | live = any Shopee host without `sandbox`/`test-stable` |
| T2.11 | done | daily, plus once at startup |
| T2.12 | done | also removed `exc_info=True` there (the traceback repr carried the URL) |
| T2.13 | done | P-4 applied; the login routes are now async, and Argon2 runs in a thread |
| T2.14 | done | **Deviation from P-5 numbers** (no access to real payloads to check): `content`/`sku` 1024 (raw scans may be multi-line QR), `order_sn` 64, `location`/`move_to` 128, tags 16×64, close list 10,000. Contract snapshot updated deliberately (+11 constraint lines only). **Please check against real label/QR lengths** |
| T2.15 | done | |
| T3.1 | done | backend version 0.4.0 from `pyproject.toml`; `API_VERSION` override only in development; `JWT_VERSION` deprecated and ignored; iss/aud = `*:<APP_ENV>` unless set explicitly |
| T3.2 | done | `python -m scripts.seed_dev`. **New finding (fix in T4.5):** split orders have several `order_info` rows, but `ShopeeOrder.info` is a scalar relationship, so the API's `info` list shows one arbitrary package (SQLAlchemy "Multiple rows … uselist=False"). Outbound close is unaffected |
| T3.3 | done | P-6 applied. Gate verified locally for both paths (`PREV_TAG=187122c`). `alembic -x url=` added so the gate can never fall back to `.secrets/database_url`. Action versions: checkout@v4, setup-uv@v5, flutter-action@v2 (Flutter 3.47.5) |
| T3.4 | done | `docs/RELEASE.md`, including the v0.4.0 window. **Gap found and fixed:** the startup guard checks only the configured `ADMIN_PASSWORD`, while an existing admin kept its old hash, so `scripts.set_admin_password` was added |
| T3.5 | done | maintainer, 2026-11-21: `v0.4.0` tagged at `2081206` (steps 0–5), `dev` pushed, branch protection and required checks set |
| T3.6 | done | maintainer, 2026-11-21: v0.4.0 window run, together with the step 4 window |
| T4.1 | done | sync routes/dependencies are plain `def`; async paths use `asyncio.to_thread`; guarded by `tests/test_event_loop.py` (fails on the old code) |
| T4.2 | done | picks and stock: one transaction per operation, WS after commit. Other services already ran one query per operation; nothing else needed |
| T4.3 | done | migration `b7c4e1a9d2f3`. **Deviation:** there is no per-item default-location column (`WarehouseItem.location` is derived from bins), so the Q3 order is "location ascending, unlocated last". Multi `set`/`add` without a location targets the item's only bin, otherwise the unlocated bin (this fixes a duplicate-row path). Lock tests verified to fail without `FOR UPDATE` |
| T4.4 | done | `scripts.clear_open_pick_entries --confirm`; run in production by the maintainer with v0.4.0 (2026-11-21) |
| T4.5 | done | **Extra finding:** `active_orders_query` outer-joined `order_info`, which duplicated split orders in every list. Fixed together with the list-shaped `info` |
| T4.6 | done | the contract snapshot caught the first attempt (`format: date-time` was lost); fixed with `WithJsonSchema` |
| T4.7 | done | features: `self_registration`, `pick_stock_restore`, `utc_datetimes` |
| T4.8 | done | **Extra finding:** a resync wrote the buyer note back after the retention purge, and a failed tracking lookup nulled stored tracking numbers. Both fixed. Decision: a partial sync answers 502 after storing the chunks that arrived |
| T5.1 | done | `X-Config-Token` header; the admin app's `makeRequest` gained `extraHeaders`. The WS `?token=` ticket stays (frozen v1 contract) |
| T5.2 | done | `limit` (default 500, max 2000) and `offset`; the response stays a list and `X-Total-Count` carries the total; the admin app has a "Load older history" button. Order history is sorted by `done_at` (the admin date filter's `doneAt!` used to crash while `done_at` was always null, which T4.5 fixed) |
| T5.3 | done | Stale imports from T4.5 were removed too. `PickItemEntryLog` was kept at first; the maintainer approved dropping it (TF.4) |
| T5.4 | done | nginx also proxies `/meta`. The `/bom/tree` response uses `exclude_unset`, so marketplace nodes keep their exact shape |
| TH.1 | done | removed the git-ignored `frontend/admin/windows/flutter/ephemeral` symlinks too. KL #7 now covers the admin web only: the client's `IOWebSocketChannel` is correct for Android and Windows, so F-H7 no longer applies |
| TH.2 | done | CODE_REVIEW/BRANCH_SPLIT_REVIEW keep their historical wording |
| TF.1 | done | v0.5.0 fix (ex KNOWN_LIMITATIONS #10): admin CSV exports download on the web through a Blob URL (`csv_download_web.dart`; `package:web` was already a dependency). `path_provider` and `open_file` removed from the admin app |
| TF.2 | done | v0.5.0 fix (ex KL #11): `GET /stocks` without `join_warehouse` returned 500; `get_stocks_data` returns column rows in both modes. `tests/integration/test_admin_fixes_pg.py` |
| TF.3 | done | v0.5.0 fix (ex KL #12): deleting a user restores the stock of its pick entries (`pick_restore`, actor = deleting admin) in the same transaction, and broadcasts picks/outbounds/orders to admins and stocks to all |
| TF.4 | done | migration `c3f8a2d5e6b1` drops `orders.pick_item_entries_log`; never written, superseded by `stocks_log` (`ref_type='pick_entry'`). Gate passed for empty → head and `v0.4.0` → head |
| TF.5 | done | admin web stuck on an old build: nginx served unhashed Flutter `.js` as `immutable` for a year. Now `no-cache` (ETag revalidation); security headers repeated per location (nginx drops inherited `add_header`); `.env*` kept out of the image; builder pinned to `cirruslabs/flutter:3.44.0` (no newer image exists; CI runs 3.47.5). One hard reload per admin browser after the v0.5.0 deploy (RELEASE.md) |
| TF.6 | done | backend version 0.5.0; client toolchain files synced to Flutter 3.47.5 (migrator output, `pubspec.lock`) |
| TH.3 | done | `frontend/client/windows/` deleted (2026-11-27); README, ARCHITECTURE, KNOWN_LIMITATIONS #7/#8, SYSTEM_REFERENCE §1/§12.1 say Android only; `flutter analyze && flutter test` clean. SYSTEM_REFERENCE §2 and TESTING had no Windows mention |
| T6.0 | done | committed on `feat/v2-step6` |
| T6.1 | done | shared `tests/contract_harness.py`; v1 snapshot regenerated byte-identical; `openapi/{v2,admin}.json` (info.version stripped to avoid churn on bumps) |
| T6.2 | done | migration `d4a7e2c9b1f0`. **Deviations:** `sessions.device_id` is added by T6.6 together with its FK (no column without FK meanwhile); sessions gain `expires_at` (extended on rotation) so cleanup has one rule. Revocation sets `revoked_at` and deletes refresh rows; logout ends the whole session. `scripts.set_admin_password` revokes admin sessions. Ticket value is JSON `{username, sid}`; pre-session tickets are rejected. Not yet done: the emulator check of a v1 device after "log out everywhere" (Accept) — run with T6.14 |
| T6.3 | done | v2 routes are built from the v1 routers' `APIRoute`s (FastAPI 0.139 keeps included routers wrapped, so `app.routes` can't be searched). `X-Client-Version` is declared optional in OpenAPI and enforced as 400 by the gate. Release metadata reader `services/client_releases.py` landed here (T6.5 adds endpoints and the script) |
| T6.4 | done | **Addition:** close code **4400** for a missing/malformed `X-Client-Version` (P-9 named only 4401/4426). Version check shared with HTTP (`client_releases.check_client_version`) |
| T6.5 | done | Releases volume mounted **read-only**; the script runs on the host (`--dir`). APK path parameter is an int (no traversal). Range requests/resume left to `FileResponse` defaults |
| T6.6 | done | migration `e5b8f3a1c2d4`. **Deviations:** column `current_username` (not `current_user`, a reserved SQL word); `cryptography` declared in `pyproject.toml` (already installed, P-12). Device touch rides on the per-request session lookup (no extra query); `app_version_code` is written immediately on change, `last_seen_at` throttled. Registration itself is not version-gated |
| T6.7 | done | version 0.6.0; RELEASE.md v0.6.0 window. APK publish moved to the device day (no APK exists before T6.10). Tag and release PR are the maintainer's (docs/RELEASE.md §1) |
| T6.10 | done | AGP 9.5.2 (built-in Kotlin) + Kotlin 2.4.21, Gradle 9.9.2, Compose BOM 2026.11.01. **Deviations:** `compileSdk` 37.2 (the BOM needs ≥ 37.1; `targetSdk` stays 37); bytecode 17 without a Gradle toolchain (any JDK ≥ 17 builds); OpenAPI spec validation off (exports strip `info.version`); debug-only cleartext to `10.0.2.2` for emulator rehearsal; backups disabled (tokens, device key). Launch checked on the API 30 emulator |
| T6.11 | done | Checked on the API 30 emulator against a local backend: login, `/v2/ws` connected, `/v2/meta` read, admin "log out everywhere" returns the device to the login screen within seconds, hidden settings unlock. **Additions:** Access block pages (`cf-mitigated`, redirect to `*.cloudflareaccess.com`) count as unreachable (V2_SERVER_ADDRESS F5); WS close 1008 handled like 4401; build-time `oc.defaultServer` override for emulator rehearsal. Manual DI (`AppGraph`), no Navigation dependency yet |
| T6.12 | done | **Accept met** on the API 30 emulator: build 1 updated itself to build 2 published with `scripts.publish_client_release` (permission grant restarts the app on Android 11; one confirm tap). Negative check on device: an APK published under a higher code but really older is refused ("not newer") through the real PackageManager. **Finding:** Google Play Protect may show "App scan recommended" for the first sideloaded update → "Install without scanning"; check whether the MT67 has Play services (device day). Downloads are cleared at the next start, since a successful install kills the process first |
| T6.13 | done | Emulator registered as `pending` (model, Android 11, versionCode) with a real Keystore signature verified by the backend; a second login reuses the device and binds the new session. Registration is skipped when the stored record already matches the current `sid`. Accept for the second device (spare MT67) belongs to T6.16 |
| T6.14 | done (2026-12-06) | **Emulator part done (2026-11-22, API 30 image with Play services)**, signed R8 release builds (`rehearsal` build type = release + cleartext to `10.0.2.2`, throwaway key; production release rules unchanged): 1–2 install 1, `appops` grant, login, device `pending` ✅; 3 update 1→2, then 3 with `--min-supported 3` → blocking screen → update ✅; 4 logged out, update to 4 from the login screen ✅; 5 tampered `sha256` → "damaged", APK with another key → "not signed with this app's key", app stays on 4 ✅. **Finding:** Play Protect shows "App scan recommended" on **every** update (new APK hash), passed with More details → Install without scanning: one extra step per update on Play-services devices. **Open:** the MT67 part (step 6) with the real key, on the device day, which is postponed (Delta 5 Q27; V2_DEVICE_DAY_TODO.md) **Device day 2 postponed again (2026-12-01, Delta 16).** **Device day 2 (2026-12-06):** on the MT67, "App scan recommended" showed only on the first update; later updates needed only the install confirmation tap (day 1 noted it on every install). **Done 2026-12-06:** step 6 met on the MT67 with the real key (Play Protect, wedge suffix, v2 scanning, model and build), closed by the maintainer. |
| T6.15 | in progress → **done (closed by the maintainer 2026-12-12):** T6.15d is the Finder tray (T13.4) and the old "Client v2" list was folded into T6.11/T6.15 | Rebuilt, not ported (Delta 5 Q26). **T6.15a done (2026-11-23):** `ScanField` (read-only while scanning, so no soft keyboard; suffix Enter/Tab per device; 300 ms double-fire filter; inline status line instead of modal alerts; tap or "Type" to type by hand) and a scanner test in the hidden settings. **Finding on the emulator:** an editable Compose field asks for the soft keyboard (explicit show request) when hardware keys arrive, and hiding the keyboard on every key restarts the input method mid-scan and reorders characters (`SKU-0001` read as `SK-U0001`); hence read-only scanning with key capture. Checked with `adb input` key events. **Shell + scaffold (2026-11-23, V2_UX §2.2, D7/D8):** home (Orders / Stockkeeping / Finder), username → Device info with Log out; Orders = Picking (main) + Outbound tabs, Stockkeeping, Finder copied from v1 with its pop-ups; fixed while copying: Enter in Stockkeeping no longer runs Set, deletes ask first, the selected order survives leaving Orders, over-quantity checked on the resolved SKU. Data from `/v2/ws` snapshots. Checked on the emulator against a local seeded backend (pick, over-quantity alert, unassign, delete, outbound, add stock, finder, logout). Found and fixed: the scan field took focus back after a SKU scan (quantity went into the scan field) and after a pop-up. Next: per-screen rebuild rounds **Login picker built (2026-11-25, V2_UX §2.7)**; admin approval: T6.23. **2026-11-27 (Delta 12):** T6.15b/c superseded by T6.17–T6.20; T6.15d Finder not now (Q84); next is a Stockkeeping (T6.15e) brief. **2026-11-27 (V2_STOCK_DELTA):** T6.15e rebuilt as guided actions (shares the count screen with T9.4), T6.15d Finder round 1 planned; map T6.25, T6.26. **Checked 2026-12-01:** T6.15d Finder round 1 not built (Finder is still the v1 copy); T6.15f half done: account = Device info with Log out in the shell, no connection banner yet (only the "Live updates" row in Device info) **2026-12-06: T6.15f connection banner built (build 10 / 2.6.0):** `ui/ConnectionBanner.kt`, an amber strip on Home after 5 s without live updates (archive/ANDROID_CONNECTION_BANNER_SPEC); `ConnectionBannerTest` (3); checked on the MT67 AVD (spec §9; not checked stacked with the update banner). Published with v0.11.0. The row stays open for T6.15d and the old "Client v2" list (TODO.md §2.1). |
| T6.16 | done (2026-12-06) | Delta 5 Q27. v0.6.0 tagged and deployed (2026-11-22). **Device day 1 (2026-11-28, on v0.7.0):** laptop smoke tests, publishing, install, registration, OTA (optional, required, logged out, tampered), wedge suffix and revocation (v1 and v2) done; Play services present, Play Protect asks on every install. Open: model and build (day 2), operators' feedback. Findings 1–4 (Outbound focus, Count keeps the shelf, short screen, small icons) fixed in `fix/android-device-day-1`. Checklist: V2_DEVICE_DAY_TODO.md. One device this round (Q20) **Device day 2 postponed again (2026-12-01, Delta 16).** **Device day 2 (2026-12-06):** model `NLS-MT67`, build `MT67-GL_V3.02.013_111012`, screen 480×800 at density 240 (finding 3's baseline AVD is 480×854 at 240). Play Protect: on day 2 "App scan recommended" showed only on the first update; later updates needed only the install confirmation. Operators accepted T6.20 and the login requests (T6.23, T7.12). LQ13: *Pengiriman keluar* fits on the MT67; LQ12: operators accepted the new words. The MT67's screen is now the Android layout baseline (TESTING.md). **Done 2026-12-06:** steps 1–4 done, step 5 superseded (both scanners on v2 since day 1), operators' feedback in; closed by the maintainer. The map's floor trial belongs to T13.8. Checklist archived (`archive/V2_DEVICE_DAY_TODO.md`). |
| T6.17 | done | No migration. `release_unassigned_picks` query added here too (script: T6.19). Each rule was broken on purpose and a test failed: order lock, deletion lock, shortfall first, newest first, status check, strict, duplicate merge. Three `test_stock_queries` tests fail on a host whose `.env` sets `STOCK_LOCATION_MODE`; run with it blank |
| T6.18 | done | `client_v1.json` unchanged; `client_v2.json` and `openapi/v2.json` regenerated. Removing the v2 pick models breaks the old Android code, so T6.18 and T6.20 must land together |
| T6.19 | done | Scenario orders use the fixed prefix `991231DEVPK` so seeding stays idempotent and removable |
| T6.20 | done (accepted by operators 2026-12-06) | Checked on a throwaway API 30 emulator against a local backend with the T6.19 data: claim, pick, over-quantity alert, barcode, unknown code, unassign (two bins, mistyped 50), List search by SN and tracking number, live limit in the dialog, close while selected, strict stock, Outbound, logout; no soft keyboard while scanning. **Found and fixed there:** a scan field disabled while saving cannot take the focus back, so the next barcode went into Qty; a 409 now reloads the orders (closes are not pushed to operators) **Accepted 2026-12-06** by operators after device day 2. |
| T6.21 | done | Redis only, no migration. Race guards broken on purpose once (collect): the tests failed. Not in `.env.example` (variables documented in OPERATIONS like `LOGIN_*`) |
| T6.22 | done | v2 snapshot grew additively; `client_v1.json` unchanged |
| T6.23 | done | Checked on the API 30 emulator with real Redis and PostgreSQL: approve, deny, cancel. **Addition:** tokens that arrive after Cancel are given back (logout). Good on the emulator (2026-11-27, L1–L9 kept); final review pinned for the device day **Final review passed 2026-12-06** (operators, after device day 2). |
| T6.24 | done | Backend only, no migration, no contract change. Includes Q83: orders a sync takes off the list without a close |
| T7.1 | done | `frontend/admin-web` (Vue 3.5, Vite 8, Vue Router 5, Pinia 4, Naive UI 2.45, openapi-typescript 7). **Deviations:** TypeScript 5.9, not 7 (`openapi-typescript` needs 5); `schema.d.ts` is **committed** with a CI freshness check (`check:api`), since the Docker build context has no `backend/`; no ESLint (not on the Q13 list; `vue-tsc` strict is the lint); `@vue/test-utils` left out (its `js-beautify` chain had 5 moderate audit findings; logic tests need only Vitest). Docker: `console` stage from the named context `admin-web` (Compose `additional_contexts`), so the Flutter context is unchanged. nginx: `^~ /console/` (else the static-file regex wins), `absolute_redirect off` for `/console` → `/console/` (nginx put its internal port 80 into the Location), no `always` on the `immutable` header so 404s are not cached. Checked: `nginx -t`, routes and headers with `nginx:alpine` + the template |
| T7.2 | done | Session store (access token in memory, refresh token in `sessionStorage`, one shared refresh, logout with server revoke), HTTP refresh-once, `/ws` client with endless backoff. Checked in headless Firefox (WebDriver BiDi) against a local v0.6.0 backend through the Vite proxy: wrong password message, login, reload keeps the session, access token stored nowhere, unknown path → overview, live updates connected; a server-side logout of the session returns the console to the login screen with "Session ended" in 1.5 s (socket closed → ticket 401 → refresh refused) |
| T7.3–T7.9 | done (2026-12-06) | **Shell first (2026-11-23, V2_UX §2.3, D7/D8):** responsive shell (sidebar ≥ 768 px, drawer below) with groups Administration (Workers, Devices, Settings) · Orders · Warehouse (Stock & finder, BOM); dashboard with device cards (online, status, worker, app build, last seen) and shortcuts; unbuilt pages are placeholders linking to the classic admin. Backend: additive `online` on `GET /admin/devices` (Q35). **Workers and Orders round 1 built (2026-11-24, V2_UX §2.4–2.5, D9):** Workers (create, reset password, log out everywhere, delete with its consequences listed, devices per worker); Orders (ongoing split with outbound scans, inline filters, browser-saved hand-ticks, reviewed period close, CSV export, history by close / orders / scans with server-side filters). Backend: additive history filters and `GET /admin/history/closes`. Workers and Orders accepted (D10). **Settings round 1 built (2026-11-24, V2_UX §2.6):** Shopee connection with in-place re-unlock that keeps edits; no backend change. **Orders round 4 (2026-11-24, V2_ORDERS_SPEC / V2_ORDERS_DELTA):** steps 1–4 built: R4 picking states and the F2 fix in both v2 apps, split orders partly packed, desktop paired rows (two lists deprecated), late orders kept (ship-by cutoff removed, F4), case-insensitive close (Q44), borrowed courier (Q45), History pairs, search and exact lookup (Q49, additive `q` on closes, courier and buyer in order search, `GET /admin/lookup`), server auto-sync (Q48). **Orders rounds 3–4 (2026-11-24):** auto-close of shipped orders on sync (C1), History by day (C2, replaces `/admin/history/closes`), nightly sync pause (C3), timestamptz migration `f6c9a4b2d3e5` (Q54), exact labels (Q57, replaces Q44), frozen close review (F7). Still placeholders: Stock & finder, BOM. **Nav (2026-11-28, Delta 14):** group Orders renamed Operations, Tasks moved there (`/tasks`, old path redirects), BOM page removed (`nav.test.ts`) **Checked 2026-12-01:** no placeholders left (Stock & finder built in T7.13, BOM page removed) **Closed 2026-12-06 by the maintainer:** the deprecated two-list layout, its switch and `oc.console.ordersLayout` are removed (`feat/remove-two-lists-layout`); desktop Orders is paired rows only, the phone keeps its tabs. |
| T7.10 | done | Devices page (table on desktop, cards on mobile), polled every 30 s, with `online` (2026-11-23). Checked in headless Firefox: emulator shows Online while logged in, Offline after logout |
| T7.11 | todo → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | Checked 2026-12-01: the Vue gap is closed (Stock & finder = T7.13, done; BOM page dropped, Delta 14). Waits for the v1 sunset and removal step (Delta 15); `frontend/admin/` still present |
| T7.13 | done (UX accepted 2026-12-01, Delta 16; operations feedback to come) | 2026-11-27: `GET /admin/stock-changes` (`queries/stock_changes.py`; paged, `sku`/`actor`/`reason`/`from`/`to`, item name, `order_sn` of a pick; 4 PostgreSQL tests + router test). Console Warehouse → Stock & finder (`views/StockView.vue`, `components/stock/`, `lib/stock.ts` with tests): Stock and Changes tabs, the item card, `/orders?find=` link. Checked in Firefox at desktop and phone width against a local `single`-mode backend. Found and fixed: transfer rows read "moved from X at Y". Task links added after step 9 (`task_id` on the endpoint, *open task* → `/tasks?task=N`) |
| T6.15e | done (UX accepted 2026-12-01, Delta 16; operations feedback to come) | 2026-11-27: guided Receive / Count / Move (`ops/StockFlow.kt`, 16 unit tests in both modes; `GuidedStockFlow` with a task lock for T9.4). Checked on the API 30 emulator against a local `single`-mode backend (seed `--stock-mode single`): count at the recorded room, an item recorded elsewhere → *Move it first* → count with the large-change warning, an unknown item inline, receive, move; the stock log shows each change. Found and fixed: the previous result line stayed visible after *Move it first*. No backend change |
| T6.25 | superseded | by T13.5 and T13.6 (2026-12-04, FINDER_MAP_SPEC) |
| T6.26 | superseded | by T13.8 (2026-12-04, FINDER_MAP_SPEC) |
| T7.12 | done | Checked in headless Firefox, desktop and phone width: live card, approve, deny. Good (2026-11-27); final review pinned for the device day **Final review passed 2026-12-06** (operators, after device day 2). |
| T8.1 | done | Approve/revoke routes; revoke ends the device's sessions only; register on a revoked device revokes the calling session (W9, test failed without it); Android logs out on that 403. No migration; `client_v1.json` and `client_v2.json` unchanged; `openapi/v2.json` only the register 403 text. Device token moved to T8.2 (W3) |
| T8.2 | done (accepted 2026-12-06, device day 2) | 2026-12-04: `needs_token` on register and the state poll, `device_token` once in their answers for an `active` device (P-69; replaces the hash; revoke clears it); `update_access` on `/v2/client/latest` and `/apk/{code}` reads `X-Device-Token`, PostgreSQL only; `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN` (default false; on: 401 `device_token_required`), an unknown token logged once an hour while off; downloads log the device; `has_update_token` on the admin list. No migration (column since `e5b8f3a1c2d4`). Console: "Update token: yes / no" on Devices and the cards. Android: `EncryptedUpdateTokenStore` (reuses `AesGcmBox`, alias `oc_update_token`), asks while it holds none, sends the header on check and download on every address, clears it on a revoked answer. Tests: `test_device_tokens_pg.py` (16, mutation-checked: revoke clearing, the access check), two exact-answer asserts in `test_device_assignments_pg.py` gain `device_token`; console `devices.test.ts` (+2); Android registrar (+4), poller (+3), updater (+3). 884 pytest, console 144, Android 209. OPERATIONS: the procedure to close public access. Accept open (device day 2): both MT67s show a token; the maintainer flips the setting later **Accepted 2026-12-06** on device day 2. |
| T8.3 | done (accepted 2026-12-06, device day 2) | 2026-12-05: `managers/device_enroll_manager.py` (Crockford base32, 8 characters, TTL 600 s, one live code per admin, 10 tries a minute per IP; typed codes normalized: case, dashes, I/L→1, O→0), `services/device_enroll_service.py`; `POST /admin/devices/enrollment-code` (409 `enrollment_not_configured` without `DEVICE_ENROLL_ADDRESS`, 503 Redis down), `POST /v2/device/enroll` (gated; signature checked first; a revoked key 403 and the code survives; then the code is consumed, `queries.enroll_device` → `active`, token issued, config answered; audit `device.enroll` under the code's admin; `devices_update`). New codes `enrollment_not_configured`, `enrollment_code_invalid`, `too_many_enrollments`. Console: `bwip-js` 4.11 (DC13; only `qrcode` + `drawingSVG` imported, in the Devices chunk), `lib/qr.ts`, *Enroll a device* button and `EnrollDeviceDialog.vue` (QR, `ABCD-1234`, countdown, "Enrolled: …" from the live list, new code after expiry). Android: `DeviceEnroller` + `parseEnrollInput` (QR text or exactly 8 typed characters), `ui/EnrollSection.kt` in hidden settings (one field for wedge and typing), the QR's address becomes the server when no profile is pushed. Tests: `test_device_enroll_pg.py` (15), console `qr.test.ts` (3), Android `DeviceEnrollerTest` (8). 937 pytest, console 154, Android 240. Accept open (device day 2): DC9 (a QR read off the monitor, Keystore AES-GCM after a restart), see V2_DEVICE_DAY_TODO "Device control" **Accepted 2026-12-06** on device day 2 (DC9). |
| T8.4a | done | Logout, assign, cancel, signed `/v2/device/state`, `devices_update`, `reachable`, `last_assignment`. Redis only, no migration; v2 snapshot +1 operation, `client_v1.json` unchanged. **Additions:** the poll nonce carries the device's Unix time (±300 s; the device id never expires, so this stops a late replay); `last_assignment` (outcome kept 1 h) so the console can show "expired" after a reload. Race guard broken on purpose once (non-atomic take): the test failed |
| T8.4b | done (accepted 2026-12-06, device day 2) | 2026-12-05: `managers/device_command_manager.py` (Redis, one per kind, TTL `DEVICE_COMMAND_TTL_SECONDS`, last outcome 1 h; an ack of a replaced command puts the newer one back), `services/device_command_service.py`; `POST /admin/devices/{id}/commands`, `DELETE …/commands/{kind}` (409 revoked, 503 Redis down); delivery: WS `device_command` via `conn_mgr.send_to_sessions` to the device's live v2 sessions, on a v2 socket's connect, and `commands` in every state answer, until the signed `POST /v2/device/ack` (shares the poll's nonce store); admin list `commands`, `last_command`. Audit (DC11, `services/device_audit.py`): approve and revoke (only when changed), rename, config, assign, assign cancel, logout, command, command cancel, ack (actor `device:<id>`); never fails the action. Console: *Update now*, *Reload settings* (active only) in the ⋯ menu, `commandStates` line. Android: `DeviceCommandRunner` (ids once, waits for an idle scan queue, acks before `update()`), `UpdateManager.checkNow` (ignores "Later"), `WsEventType.DEVICE_COMMAND`, poller `onCommands`. Tests: `test_device_commands_pg.py` (19: replace and coexist, revoked, 422/404, Redis down, socket delivery to the right sessions, poll until ack, connect delivery, expiry, outcome, gone and replaced acks, signature/nonce/key/clock, revoked ack, cancel, the full audit sequence, no double approve row, a failing audit), console `devices.test.ts` (+3), Android `DeviceCommandRunnerTest` (8, the ack before the install checked by request count), poller (+1). 922 pytest, console 151. Known limit: a command kind unknown to an older app makes its state poll fail to decode; a new kind needs a `min_supported_version_code` bump. Accept open: *Update now* from the console reaches the emulator logged in and on the login screen **Accepted 2026-12-06** on device day 2. |
| T8.6 | done | Brief V2_UX §2.8 and its 5 recommendations accepted (2026-11-27); adds `PATCH /admin/devices/{id}` (rename, open point 2; admin API additive, `client_v1.json` and `client_v2.json` unchanged). Device actions, switch dialog, live waiting state from `devices_update`, "logged out, reachable". Accepted by the maintainer on the dev server (2026-11-27) |
| T8.7 | done | Login-screen poll (`DeviceStatePoller`), direct, preselect, logout reason, revoked, clock off. Checked on the API 30 emulator with real Redis and PostgreSQL (2026-11-27): switch while logged in, while logged out (preselect), in the background (no poll until it returns), closed then opened; revoke stops the poll. Found there and fixed: the home snackbar was cancelled by its own key change; "Session ended" stayed red next to a preselection |
| T9.1 | done (2026-11-27) | Migration `a7d1c3e5f2b4`; `queries/tasks.py`; `order_payload.expand_lines` / `_Catalog.expand_line` shared with orders; task picks filtered out of `get_pie_data`, every v1 pick path, `count_unassigned_picks`, `release_unassigned_picks` and `clear_open_pick_entries`. **Planning addition:** `pick_item_entries.owner_user` is nullable for task picks only (CHECK `ck_pick_item_entries_owner`), so a deleted worker's task picks stay with the task (P-32, T12); a reassign moves `owner_user`. Unassigning an over-pick down to exact completes the task. Tests: `tests/integration/test_tasks_pg.py` (both modes), `test_task_rules.py`, tasks downgrade in `test_migrations_pg.py` |
| T9.2 | done (2026-11-27) | `/admin/tasks` (+ `/count`, `/pick`, `/{id}`, `/cancel`, `/reassign`, `/close`), `/admin/order-tasks`; `/v2/tasks` (list with order-tasks, `/count`, `/picks`, `/picks/unassign`, `/block`); `tasks_update` via `send_to_user(min_contract=2)` and to admins. **Planning defaults used:** the admin default list (and its `tasks_update`) is open + blocked + closed in the last 7 days; `tasks_update` carries manual tasks only, order-tasks follow the order and pick events (and `GET /v2/tasks`); no WS command for tasks (the shared command loop would serve v1 too). `client_v1.json` unchanged; `client_v2.json` +5 operations; OpenAPI exports and the console `schema.d.ts` regenerated. Tests: `test_task_routes.py`, `integration/test_task_routes_pg.py` |
| T9.3 | done (UX accepted 2026-12-01, Delta 16; operations feedback to come) | `views/TasksView.vue`, `components/tasks/` (create count and pick, detail with the cancel choice, reassign, close as picked), `stores/tasks.ts`, `lib/tasks.ts`; nav Operations → Tasks (moved 2026-11-28, Delta 14); Dashboard "Blocked tasks" banner (UX-T2). Tests: `lib/tasks.test.ts`, `stores/tasks.test.ts`. Checked against a local backend over the API; no screenshots yet (headless browser not available) |
| T9.4 | done (UX accepted 2026-12-01, Delta 16; operations feedback to come) | Home "Tasks (n)" first; `ops/TaskLogic.kt`, `ui/ops/TasksScreen.kt`, task calls in `OpsRepository` / `OpsController`, `tasks_update` in `WsEventType`. The count reuses T6.15e's `GuidedStockFlow` + `StockLock` (merged from `feat/v2-stockkeeping`, so that branch must merge first or with this one). Tests: `TaskLogicTest`, task cases in `OpsControllerTest`. **Emulator (2026-11-27), local backend:** `multi`: list live, count (wrong shelf and item refused, lowercase location accepted, blind confirm, done → leaves the list), pick task with a bundle (over-pick warning, Remove, done on exact), order-task → Picking with the order, Can't finish; `single`: count without location ("Scan A-01 to confirm", no merge) |
| T8.5 | done (accepted 2026-12-06, device day 2) | 2026-12-05: migration `d7e9a1c3b5f2` (`auth.devices.config` JSONB); `DeviceConfigSettings` (extra keys refused; `server_profile` http(s) host without path, `scan_input` only `wedge`, `scan_suffix` enter/tab); `PUT /admin/devices/{id}/config` (`devices_update`; the admin list carries `config`, so no separate GET); `GET /v2/device/config` (gated, update token always required); `config_version` in register and state answers; `DEVICE_ACCESS_CLIENT_*` added at answer time, never stored. **Deviation:** P-73's `scan_accept_any` dropped, the app has no such setting (accept-any is a code path, not a preference). Console: *Device settings…* in the ⋯ menu (`DeviceSettingsDialog.vue`, `configForm`/`configBody`). Android: `DeviceConfigSync` (start, a new version from register or poll; 401 clears the token; unknown enum values read as not pushed), `ScanPrefs.input` (`ScanInputKind`, only `WEDGE`), `net/probeProfile`, `ApiRequest.headers`. Tests: `test_device_config_pg.py` (19), two exact-answer asserts loosened; console `devices.test.ts` (+4, menus gain `settings`); Android `DeviceConfigSyncTest` (12), registrar and poller (+1 each). 903 pytest, migration gate, console 148, Android 223. Accept open: a profile pushed to the emulator moves it without a relogin (device day 2 with the real addresses) **Accepted 2026-12-06** on device day 2. |
| T10.1 | done | UX accepted (maintainer, 2026-12-05). 2026-12-01: `core/Language.kt` (Language, `LanguageStore` over `SharedPreferences` `ui_prefs`, P-37; `withLanguage`), applied in `MainActivity.attachBaseContext`, recreate on change; `ui/UiText.kt` (`Raw`/`Res`/`Plural`, resolved in the UI; `UiMessage.text` is now `UiText`, string constructor kept); `values/strings.xml` Indonesian (`tools:locale="id"`) + `values-en/`; translated: shell, home, Device info (rows keyed for test tags), hidden settings with **Language**, scanner test headings, login-picker list. `bundle { language { enableSplit = false } }`. Tests: `LanguageTest`, `UiTextTest`, `StringResourcesTest` (key and argument parity, Close stays English; mutation: removing a key fails it); 146 unit tests, lint clean. **Emulator (API 30, English system language):** settings open in Indonesian; stored English applies after a restart; Indonesia chip switches live and the settings stay unlocked; scanner test reads `SKU-0001` and `0001`. Not checked on the emulator: home and Device info (need a backend login). Still English until T10.2: login, update screens, operator screens, controller messages, the scan field's *Type*, scanner-test log lines |
| T10.2 | done | UX accepted (maintainer, 2026-12-05). 2026-12-01: every Android screen and message from resources (252 keys in `values/` and `values-en/`): Picking, Pengiriman keluar, Stok (guided Receive/Count/Move, *Rak* for the shelf scanned, *Lokasi* for where), Cari barang, Tugas, login and login requests, update screens and updater reasons, scan field and scanner test, Device info status (pending/active/revoked). `UiText` now in `core/` with `Concat`; `StockFlow` errors and plan labels, `OrderLogic`/`TaskLogic` texts, `ScanFeedback`, `Screen.Login` error/notice, the logout reason and `UpdateState.Failed.reason` are `UiText`. `HardcodedTextTest` (fails on a planted literal); tests assert English via `core/English.kt`. 148 unit tests, lint clean. **Emulator (API 30) against a throwaway local backend** (clean worktree, Podman PostgreSQL + Redis, `seed_dev --scenario picking`): login, home, Tugas, Ambil barang (Input, Daftar), Pengiriman keluar, Stok, Info perangkat and an alert all in Indonesian. **LQ13:** Outbound is a home button and the screen title, not a tab; *Pengiriman keluar* fits on one line in both at 360 dp. **Deviation:** no order status label table on Android, because the app shows no order status; it lands with the console (T10.5). Not translated on purpose: server `detail` (T10.3/T10.4), SKUs, SNs, suffix key names, the stock mode value, Android installer messages **LQ13 checked on the MT67 2026-12-06 (fits); LQ12 accepted by operators 2026-12-06.** |
| T10.3 | done | 2026-12-01: 53 snake_case codes with `params` on `/v2`, `/admin` and `POST /auth/admin` (claim, pick, unassign, outbound, stock, tasks, login, login requests, device state, version gate, admin devices); `with_code()` tags query-layer errors, `DomainException.from_error` keeps them, `CodedHTTPException` for auth; v1 root bodies unchanged (`client_v1.json` byte-identical, path filter tested). `ErrorBody` added to the generated OpenAPI on coded paths (post-processed, so mirrored and native routes both get it); exports and console `schema.d.ts` regenerated. **Deviation:** `params` values are strings, because the Android generator cannot serialize `Map<String, Any>` (the compiler crashed); they only fill message text. `test_error_codes.py`: plumbing, v2 vs v1 bodies, an AST scan that fails on an uncoded query raise (mutation-checked), every code snake_case and in API.md. 679 backend tests with PostgreSQL, Ruff clean; console 89 tests; Android builds against the new `v2.json` |
| T10.4 | done | UX accepted (maintainer, 2026-12-05). 2026-12-01: `net/ServerError.kt` parses `detail`/`code`/`params` and maps 36 worker-facing codes (orders and picks, stock, tasks, login, login requests, device) to resources; 28 new `code_*` strings, the login and device codes reuse existing texts. `ActionResult.Failed` carries `errorCode`/`params` and its `message` falls back to `detail`; `ApiException.error` the same for login and login requests; the device poller reads `device_revoked`/`clock_off` and still the English detail for an older server. Admin-only codes are left out (they show `detail`). Tests: `ServerErrorTest` (parse, known code in both languages, unknown/no code/missing param → `detail`, every code's arguments in both files, every code in API.md), coded count refusal and alert in `OpsControllerTest`, coded revoke/clock-off in `DeviceStatePollerTest`; `Indonesian` helper beside `English`. 158 unit tests (mutation-checked), lint clean. **Emulator against a throwaway backend at T10.3:** an order claimed by another worker → "Pesanan sudah diambil pekerja lain."; a count refused by the server after the task moved shelves → "Rak salah: tugas ini menghitung rak B-02." **Not checked on the emulator:** an over-unassign (`pick_quantity_exceeded`), because the app's unassign does not let you ask for more than was picked; covered by the unit test. Ships with T10.1-T10.3 as one OTA build |
| T10.5 | done | UX accepted (maintainer, 2026-12-05). 2026-12-02: `src/i18n/` with `t()`, `translate()`, a reactive language ref (`localStorage` `oc.console.language`, default `id`), `id.ts` (511 keys, the source) and `en.ts` typed against it; `{ one, other }` plurals for English. Account menu → Bahasa / Language next to Theme; Naive UI `idID`/`dateIdID` and `<html lang>` follow; `index.html` defaults to `lang="id"`. Every view, component, dialog, `message.*`, table column and lib/store text moved to `t()` (nav labels are getters, column and option lists `computed` or functions: `statusOptions()`, `typeOptions()`, `reasonOptions()`, `orderStateLabel()`, `deviceStatusLabel()`). `statusLabel()` is the status table (LQ6, LQ10) with title-case fallback. `lib/time.ts` per language with Indonesian months. A button labelled just Close keeps "Close" via `common.close`; longer labels say *Tutup* ("Tutup semua 12 scan…", *Tutup sebagai sudah diambil*); Dashboard, Approve and Revoke stay English (V2_LOCALIZATION_DELTA round 3, LQ14). The logout-everywhere toast shows the console's own text instead of the server message. CSV headers stay English (LQ7). Tests: `i18n.test.ts` (key and placeholder parity, Indonesian one form, Close, plurals, live switch, stored choice, Indonesian nav, the status table), `time.test.ts` in both languages; Vitest runs in English (`src/test-setup.ts`); 100 tests, typecheck, `check:api`, build green; placeholder parity mutation-checked. **Visual check** (Playwright Firefox from the scratchpad against a throwaway backend; nothing added to the project): every page at 1366 px and 390 px in both languages; *Pengiriman keluar (n)* fits in the phone Orders tabs and as the desktop "Scan pengiriman keluar" heading (LQ13); the language switches live and survives a reload **LQ12 accepted by operators 2026-12-06.** |
| T10.6 | done | UX accepted (maintainer, 2026-12-05). 2026-12-02: `ApiError` keeps `code` and string `params` (`readError`/`apiError` in `api/http.ts`, also for the console login); `lib/errors.ts`: `codeText(code, params)` and `errorText(e)`, used at every place the console showed a caught error (25 sites, LoginView after its 401/429 texts). An `error.<code>` entry for **every** code in API.md (55, admin and operator), Android's wording where it has one; statuses and task types in params use the console labels (`statusLabel`, task status/type, `deviceStatusLabel`). Fallback: unknown code, no code or a missing param → `status: detail` as before. Tests: `lib/errors.test.ts` (the codes equal API.md's table, placeholders only name that row's params, both languages, labels, every fallback, `readError`), both parity tests mutation-checked; 110 tests, typecheck, `check:api`, build green. **Fix found by a peer review of T10.3:** `fetch_chunk_details` raised `CodedHTTPException` without its `code`, so a failed Shopee detail chunk became a `TypeError` and a 500 instead of the documented 502. All Shopee sync errors are now coded: 502 `shopee_fetch_failed` (order list or details) and 503 `shopee_reauth_required` (circuit open, refresh failed); API.md, SYSTEM_REFERENCE §7.1 and Android (`MESSAGES`, both strings files) updated. New tests in `test_sync_completeness.py` run the real raise sites (the detail-chunk one fails on the old code); 682 pytest with PostgreSQL, Ruff check clean, Android lint and unit tests green. Accept: `/tasks?task=99999` (a coded 404) shows *Tugas tidak ditemukan.* / *Task not found.* |
| T10.7 | done | 2026-12-02: migration `b8e2d4f6a1c3` (`auth.users.language`, nullable, CHECK `ck_users_language`, no backfill); `lang` claim on every access token from `get_tokens` (resolved, `id` for NULL; P-40); `PUT /v2/me/language` (v2 only, gated, `routers/v2/me.py`), `PUT /admin/me/language`, `PUT /admin/users/{username}/language` (client accounts only, 404 `worker_not_found`) via `auth_service.set_language`, which broadcasts `users_update`; `UserResponse.language` (resolved); `features.worker_language` in `/meta` and `/v2/meta` (P-43). `client_v1.json` unchanged; `client_v2.json` grows by `PUT /v2/me/language` only; OpenAPI exports and console `schema.d.ts` regenerated. Tests: `test_worker_language.py` (claim, default, service, routes: scope, 401, 400 without version, 422, 404, meta flag; 21), `integration/test_worker_language_pg.py` (column default, `client_only`, CHECK, password and admin login, refresh follows a change, device-bound session = approved request / direct switch). Expected updates: user payloads gain `language` (`test_admin_users`, `test_ws_contract_v1` users frame, console `devices.test.ts` fixture) |
| T10.8 | done (checked on the device 2026-12-06) | 2026-12-02: `AccessClaims.language` reads `lang` (missing, unknown or not a string = Indonesian, P-40). `core/languageAfter(SessionChange, shown)` is the P-41 rule; `SessionManager` applies it and exposes `language`: `accept` (password login, approved request, direct switch) shows the claim, a refresh ~~and `restore()`~~ keeps the language on screen (2026-12-03: `restore()` now applies the stored token's claim, an app restart being a session start per LQ19; `saveLanguage` refreshes once after a successful save so that claim is current; `SessionChange.Restored(claim)`; tests `anAppRestartShowsTheStoredTokensLanguage`, the save test now restarts too, `aSaveStillCountsWhenTheRefreshAfterItFails`; 180 unit tests, lint 0 errors), `clearLocal` (logout, revoked device, rejected refresh) and no session at start show Indonesian. `LanguageStore` (SharedPreferences, P-37) is written before the flow changes; `MainActivity` compares `AppViewModel.language` with its own, covers the screen and recreates (the shell stays composed, so Device info stays open). New key `worker_language`; the old hidden-settings key is dropped on start (LQ20). Device info: Language row above Log out (Indonesia / English chips), `SessionManager.saveLanguage` → `PUT /v2/me/language`, applied only on success, error line otherwise (P-42); shown only with `features.worker_language` (P-43); Device info fetches `/v2/meta` again when it is missing (an offline start). Hidden-settings Language section removed; strings `info_language`, `language_not_saved` (`settings_language` removed). Tests: claim parsing (`TokenStoreTest`), `languageAfter` per change (`LanguageTest`), per path in `SessionManagerTest` (login with and without the claim, accept, refresh keeps, restore keeps, no session, logout/revoked/ended, save ok, save failed: 500 and offline), `LoginRequesterTest` (approval), `DeviceStatePollerTest` (direct switch), `LanguageChoiceTest` (flag, error texts); 178 unit tests (mutation-checked: refresh/save/end rules), lint 0 errors. **Emulator (API 30, Small_Phone) against a throwaway local backend** (Podman PostgreSQL + Redis, `seed_dev --scenario picking`, `dev_op1` = English via the admin endpoint): password login → English Home; approved login request and admin direct switch from Indonesian `dev_op2` → English Home, frames sampled during each switch show no Home in the old language; logout → Indonesian login; Device info save → switches and stays on Device info; save with the backend down → error, language kept; restart offline keeps English. **Deviation:** P-41 suggested `MainActivity` writes the store; the session writes it instead, so the rule is unit-tested in one place. Not checked: the short AVD **Checked on the MT67 2026-12-06** (device day 2): all good. |
| T10.9 | done | Accepted (maintainer, 2026-12-05). 2026-12-02: `stores/session.ts` reads the access token's `lang` (`tokenLanguage()`, missing or unknown = `id`, P-40) and sets the language on login and on `restore()` (before mount, no flash); a refresh mid-session keeps the language on screen (LQ19); logout and an ended session return to Indonesian, and the "session ended" notice is built after the switch, so the login page is all Indonesian (LQ16). `i18n/index.ts` no longer reads or writes `localStorage` `oc.console.language` (LQ20); `asLang()`, `languageName()` added, `setLanguage` kept for the live switch. Account menu → Bahasa / Language saves with `PUT /admin/me/language` (`lib/language.ts` `saveMyLanguage()`, `HttpClient.put`) and switches only on success; a failure shows `errorText(e)` and keeps the language (P-42). Workers: a Language column (desktop) / row (mobile card) with a dropdown that calls `PUT /admin/users/{username}/language` (`useWorkers().setLanguage`), replaces the row with the answer, and toasts that it applies at the worker's next login; the intro says so too (LQ18, LQ19). New strings in `id.ts`/`en.ts` (`worker.col.language`, `worker.language.done`, `worker.language.note`). Tests: `session.test.ts` (claim on login and restore, missing claim → `id`, refresh keeps it, logout and ended session → `id`), `lib/language.test.ts` (saves then switches, failed save keeps it, no-op, nothing in the browser), `stores/workers.test.ts` (endpoint and row), `i18n.test.ts` (`asLang`, nothing stored); 122 tests, typecheck, `check:api`, build green; the refresh guard, the claim, the logout reset and apply-before-save mutation-checked. No visual check yet. Accept (two admins in two browsers, a worker's language on their next Android login) open |
| T11.1 | done | 2026-12-04: `services/shopee_ip.py` (`note_response`, `status`, `ip_from_message`) called after both parse sites (`shopee_request`, `refresh_shopee_token`); the old inline IP block in `shopee_request` is gone (it raised on a refusal without a message, now that reads as `unknown`). Redis `shopee:ip_status` holds a JSON string (the Redis manager has no hash commands; P-44's "hash" in substance), `shopee:current_ip` still written. WS `shopee_ip_update` (admins, on a change). `GET /admin/shopee-config/ip` (next to the existing config routes rather than `/admin/shopee/ip`). Console: `stores/shopeeIp.ts`, `ShopeeIpBanner.vue` in `AppShell`, Settings → Shopee IP line outside the unlock with Accepted / Refused since tags; strings `settings.ip*`, `shopeeIp.*`. Tests: `test_shopee_ip.py` (17: parsing, set, repeat keeps the run, a new IP, clear on success/token/rate-limit errors, nothing on ordinary answers, Redis down, both parse sites, gateway 429 neutral, endpoint admin 200 / operator 403), `shopeeIp.test.ts` (5). Accepted by the maintainer 2026-12-05, from a mockup of the banner (desktop and mobile, light and dark, EN and ID) |
| T11.2 | done | Accepted: the console as admin looks as before (maintainer, 2026-12-05). 2026-12-04: **first** `tests/test_route_roles.py` + snapshot `tests/contracts/route_roles.json` (88 operations × login/client/admin/dev, evaluated from each route's guard dependencies; FastAPI 0.139 nests included routers, walked through `effective_candidates()`). Then `src/permissions.py` (`Perm`, `ROLE_PERMISSIONS`, `has`, `permissions_of`, `roles_with`), `auth_service.require(perm)` with `require_admin`/`require_operator` as aliases, `login_user(required_permission=)`, inline checks (outbound, pick items, websocket `get_users`, task assignee, Shopee order visibility, login requests, device switches, the worker-only user queries) and the WS audience (`_reaches`, `is_admin`) on permissions; Shopee token routes `require(shopee.credentials)`, IP `require(shopee.ip)`. `GET /admin/me` (`AccountResponse`). Snapshot after the refactor: **client and admin columns identical on every route**; the unknown role `dev` lost its accidental access to the 9 operator routes (fail closed). Console: `stores/account.ts`, `nav.ts` `perm` + `visibleGroups`, router guard, Settings tokens behind `shopee.credentials`, banner and IP load behind `shopee.ip`; the `scope !== 'admin'` filters dropped (the server lists workers only; P-49 said "has no `orders.work`", unnecessary). Tests: `test_permissions.py` (14), route table (3), `account.test.ts` (3); console 130. Accept open: console as admin looks as before |
| T11.3 | done | Accepted: dev account created on the server and checked (maintainer, 2026-12-05). 2026-12-05: Accounts and Audit log show cards on a phone; Dev section layout accepted (DQ14 closed; `views/devViews.test.ts`). 2026-12-04: migration `c3f5a7b9d1e2` (CHECK `ck_users_scope` client/admin/dev; table `auth.audit_log`, index on `at`); `dev` role = admin + `admins.manage`, `audit.read`; `services/account_service.py` (create, reset, remove; audit rows via `queries.record_audit`, which never fail the action); `/admin/dev/accounts` (list, create admin, reset, remove) and `/admin/dev/audit`; `scripts/create_account.py` (the scripts live in `backend/scripts/`, run as `python -m scripts.*`, not `backend/src/scripts/` as DQ12 wrote). Console passwords ≥ 12 (new codes `invalid_username`, `password_too_short`, `username_taken`, `account_not_found`, `account_seeded`, `account_is_you`). P-50 needed no extra filters: since T11.2 every admin worker action needs `orders.work`, which a dev lacks, so they already answer 404. Console: Dev group (Accounts, Audit log), `stores/devAccounts.ts`, `PasswordDialog` `minLength`. Route table: `dev` = `admin` on every existing route, the 5 new routes dev only. Tests: `test_accounts_pg.py` (13: CHECK, CLI create/refuse/reset, dev console flows, seeded and self, codes, audit paging, admins refused, admin worker actions skip the dev, dev console login), route table and permission tests updated, `devAccounts.test.ts` (3). Accept open: create the dev on the server (`SELECT scope, count(*) FROM auth.users GROUP BY 1` first), console look |
| T11.4 | built, acceptance open → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | 2026-12-04: `shopee.credentials` now dev only (admins keep `shopee.ip`): the 4 token routes flip in the route table, nothing else. `services/shopee_auth.py` (`sign` = the legacy formula, `auth_link`, `exchange_code`: stores like a save, clears the stopped sync, notes the IP, never returns tokens; codes `shopee_code_rejected`, `shopee_unreachable`, `shopee_not_configured`). `POST /admin/shopee-config/exchange` (unlock needed), `GET /admin/dev/shopee/auth-link` (redirect must be http(s)). Audit: `shopee.tokens.save`, `shopee.code_exchange` (never the code). `scripts/shopee_get_token.py` (prints only "saved"; it can't clear the server's in-memory stopped sync, documented). Console: Settings = IP only; new Dev → Shopee (`DevShopeeView.vue`): token view/save moved there plus the code card; the auth link opens in the same tab and Shopee's redirect back fills the code, which is then removed from the address bar; password label "Your password". Tests: `test_shopee_auth.py` (13), route/permission tests, `shopeeConfig.test.ts` (+2). Accept open: a real exchange against the sandbox or production; whether Shopee accepts the console URL as `redirect` (it may require the app's registered domain) |
| T11.5 | done | Accepted: log viewer opened on the server (maintainer, 2026-12-05). 2026-12-05: Logs shows cards and stacked filters on a phone (DQ14 accepted; `views/devViews.test.ts`). 2026-12-04: `services/log_service.py`: reads `$LOG_DIR/backend.log` then `.1…N` backwards in 64 KiB blocks; cursor `<inode>:<offset>` so paging survives a rotation; filters level (minimum) / logger prefix / text / request id; a filtered search stops after 200 000 lines and hands back a cursor; non-JSON lines come raw. Masking: JWTs, `shpk…`, and values of fields or `name=value` / `"name": value` pairs whose name holds token, password, secret, key or sign (sign added to P-54's list: Shopee signatures). `GET /admin/dev/logs` (`logs.read`, dev). Grep of the log calls found none that writes a secret value. Console: Dev → Logs (`LogsView.vue`, `stores/devLogs.ts`). Tests: `test_log_service.py` (16: empty, rotation order and paging, cursor across a rename, block boundaries, each filter, raw lines, each mask pattern, ordinary words untouched, masked entries, endpoint dev-only and validation), `devLogs.test.ts` (2). Accept open: open it on the server |
| T11.6 | built, acceptance open → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | 2026-12-04: `pandas` + `python-multipart` added (DQ8). `services/import_service.py` ports `db_helper.py`: targets `items`, `stocks`, `bom`, `bom_marketplace`, `shopee_items`, `all` (legacy aliases kept for the CLI), the legacy sheet names and column synonyms, the marketplace `Varian` rule; `run(source, target, mode, apply, actor)` returns one report (sheets, per-table read/skipped/inserted/updated/deleted, errors, warnings). Decided while building (veto welcome): **dry run = the apply rolled back** (exact counts, nothing kept); **no `--force`** anywhere, preflight errors always block (unknown SKU, detail without header, negative stock, sheet missing, items still used by a table the run does not replace); **seed replaces only the tables the workbook has sheets for** (the legacy `all` seed wiped all seven); `bom` seed needs both sheets (the legacy header-only reseed restored details by hand); stock through `apply_stock_update` (`adjust_set`, `ref_type=import`), a seed sets unnamed bins to 0, repeated rows add up; **items no longer create 0-stock rows** (a bin at 0 does not exist since T4.3); item columns converted by the model column type (the legacy sent three text columns through `int`); detail ids come from the sequence, inserted in the sheet's `ID` order (`order_payload` reads details by id); Shopee items always replaced (no key, as the legacy). Endpoints: `POST /admin/dev/imports` (multipart, dry run, file kept 1 h under `IMPORTS_DIR` with its sha256; `import_id` null when there are errors) and `POST /admin/dev/imports/{id}/apply` (`confirm` = target for a seed when `PRODUCTION_RULES`, so staging too); `warehouse.import` (dev); Redis lock `warehouse:import:lock` (15 min) for console and CLI; audited `warehouse.import(.dry_run)`. Codes `import_bad_file`, `import_too_large`, `import_busy`, `import_not_found`, `import_confirm_required`. `scripts.import_warehouse` (`--seed`, `--apply`, `--confirm`, `--sheet part=Name`, `--json`). Dockerfile creates `/app/data/imports`. Console: Dev → Import (`ImportView.vue`, `stores/devImport.ts`); `http.ts` sends `FormData` as multipart. Tests: `test_import_parse.py` (11: sheet detection, synonyms and types, skips and duplicates, the `Varian` rule both ways, stock rows per mode, bad file, conversions, CLI aliases), `integration/test_import_pg.py` (19: items update dry run vs apply, items seed and the still-used refusal, stock update/seed/errors in both modes, BOM detail replacement and order, orphans, marketplace seed, Shopee items, `all` atomic rollback, upload → apply → 404, errors keep nothing, bad/large/admin, production confirm, one at a time, CLI = console report), `devImport.test.ts` (3), `http.test.ts` (+1). Revised 2026-12-04 (DEV DELTA round 3, DQ19): `warehouse.import` also for admins; the page moved to Warehouse → Import; endpoints moved to `/admin/imports` (`routers/admin_imports.py`, DEV DELTA round 4, DQ20). Accept open: the maintainer's dry run on a copy of real data before the first apply |
| T12.1 | done → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | 2026-12-04: **first** `test_claim_refresh.py::test_a_refresh_waiting_on_a_running_sync_fetches_again` (failed on the old code: the waiting refresh returned without fetching). `shopee_cache_manager`: `_last_sync_started` (monotonic), `mark_synced(started)`, `synced_since(asked)`; `sync_shopee_orders`: a refresh returns early inside the lock only after a sync that started after it was asked (P-56). `shopee_service._claim_after_lookup` (P-57): SN shape `\d{6}[0-9A-Z]{2,26}`, circuit check, lock, claim again, `fetch_chunk_details([sn])`, store, notify stale owners, claim only an **active** order (decided while building: a shipped or cancelled one is stored but answers 404, so a scan never claims an order no list shows); `ShopeeFetchFailed` keeps Shopee's error, so `error_not_found` (CQ8) logs `shopee.claim_lookup` `found: false` and other failures `shopee.claim_lookup.failed`; `shopee.order_chunk.failed` now logs `shopee_error`/`shopee_message` (for the next unexplained 502, CQ6). `queries.ACTIVE_ORDER_STATUSES` exported. Tests: `test_claim_refresh.py` (25: refresh rules, lookup found/unknown/empty/each failure/circuit/SN shape/stored meanwhile/claimed meanwhile/not active/waits on the lock, the chunk error), `integration/test_claim_lookup_pg.py` (4: stored and claimed, unknown stores nothing, a sync storing it meanwhile → one row, two workers → one holder); the lock and the refresh rule mutation-checked. 851 pytest with PostgreSQL, Ruff clean. `client_v1.json`/`client_v2.json` unchanged. Accept open: on the server, claim a made-up SN (404, one `shopee.claim_lookup` `found: false`) and, when one turns up, an order older than 2 days |
| T12.2 | done (accepted 2026-12-06, device day 2) | 2026-12-04: `ops/ScanQueue.kt` (pure Kotlin: `Queued`/`Sending(note)`/`Failed`/`Neutral`; one coroutine reads a channel, so one send at a time in scan order; a value already waiting is refused; a rescan replaces its red or grey line; `dismiss` only for red/grey; neutral clears after 5 s; `clear` on logout; a throwing send = failed). `OpsController`: `orderQueue` (shape check → red without a call; claim; 404 → note *refreshing* → sync → claim; 409 also reloads the snapshots) and `outboundQueue` (`duplicate_scan` → neutral *… already scanned*), `pendingScans`; the blocking dialog and `blocking` are gone; success snackbars for these two dropped (the line going away and the list are the confirmation); `selectOrder(sn, itemMode)` so a claim switches to Item only when no other order scan waits (decided while building, so a scanned second order isn't typed into the SKU field). `ui/ops/ScanQueueLines.kt` under the Outbound field and above Input's mode content (visible in both modes); × is `noKeyFocus`. Logout from Device info asks when scans wait (`queue_logout_*`). Leaving the screen asks nothing: the queues live in the controller and keep sending (deviation from P-62); an admin's direct switch can't be asked. *"+n more"* became *Not shown: n* (lint `PluralsCandidate`). Strings `queue_*` in both languages; `msg_order_acquired`, `fail_acquire`, `msg_outbound_saved`, `fail_outbound` removed (unused). Tests: `ScanQueueTest` (8), `OpsControllerTest` +7 (two order scans during a slow claim both sent in order and the second selected; 404 → refresh → claim in the queue without a dialog; still 404 → red; held by another → red in the app's words; invalid SN → red, no call; outbound queued with a neutral duplicate and a red 500; logout clears); 195 unit tests, lint 0 errors. Accept open: emulator or device with a slow backend (V2_DEVICE_DAY_TODO E) **Accepted 2026-12-06** on device day 2. |
| T12.3 | done | 2026-12-04: `queries.acquire_order` tags `order_claimed_by_other` with `owner` (the holder's username); v1's body unchanged (params only on coded paths). API.md row lists `owner`. Android: `ServerError` maps it with `owner`, `code_order_claimed_by_other` = *Pesanan sedang dikerjakan %1$s.* / *%1$s is working on this order.* (a server without the param shows its `detail`); the scan queue's red line shows it. Console `error.order_claimed_by_other` the same with `{owner}`. Tests: `test_error_codes.py::test_a_claim_conflict_names_the_holder_on_v2_only` (v2 body with `params.owner`, v1 `{detail}` only), `test_orders_pg.py` (code and params from the real query), `ServerErrorTest::aClaimConflictNamesTheHolder`, `OpsControllerTest` red line names the holder; console param parity green. Backend 852 with PostgreSQL, Android 196 + lint 0 errors, console 141 |
| T12.4 | done (accepted 2026-12-06, device day 2) | 2026-12-04: `queries.transfer_order(order_sn, to)` (order row locked like picks; 404 `order_not_found`; 409 `order_completed`; `to` must have `orders.work`, else 404 `worker_not_found`; moves `owner_user` and every **order** pick entry of the order, task picks untouched, stock unchanged; release with picks → 409 `order_has_picks` `{count}`); `shopee_service.take_over_order` / `release_order` / `reassign_order` (audit `order.take_over`/`order.release`/`order.reassign` with `{order_sn, from, to}`, only when the holder changes; `shopee_orders_update` + `pick_item_entries_update` to old and new holder and admins). Routes: `routers/v2/order_claims.py` `POST /v2/shopee/orders/{order_sn}/takeover` (gated, `require_operator`), `routers/admin_orders.py` `POST /admin/shopee/orders/{order_sn}/release` and `/reassign {username}` (`require_admin` = `require(Perm.CONSOLE)`); `OrderHolderResponse`, `OrderReassignRequest`. `route_roles.json` +3 (takeover client only; release/reassign admin and dev), `client_v2.json` +1 (takeover), OpenAPI exports and console `schema.d.ts` regenerated; `client_v1.json` unchanged. Android: a red claim line held by someone offers **Ambil alih** → confirm naming the holder → `takeOver` (line goes, order selected, *… is yours now*; a refusal alerts); `msg_order_gone` says *or taken over*. Console: `ClaimActions.vue` in an expanded claimed card (Give to… + Reassign; Release with a confirm, disabled while the order has picks); `orders` store `release`/`reassign`; `error.order_has_picks`. **Deviation:** the takeover is offered on the queue's red line only, since claims no longer raise an alert (T12.2). Tests: `integration/test_order_transfer_pg.py` (16, both stock modes: moves only order picks, stock unchanged, audit row, who is told; the new holder adds to and removes the earlier picks and the old one gets `order_not_claimed`; unclaimed/own; done 409 and unknown 404 for all three; two takeovers at once → one holder with the picks; release refused with picks then allowed; reassign to admin or unknown → 404; over-unassign still refused; mutation-checked), `OpsControllerTest` +3, console `stores/orders.test.ts`. 868 pytest with PostgreSQL, Ruff clean; Android 199 + lint 0 errors; console 142, typecheck, `check:api`, build. Accept open: emulator or device: worker B takes over worker A's order with a pick, removes that pick, and A's app says the order left the list; console release/reassign **Accepted 2026-12-06** on device day 2. |
| T13.1 | done | Run on the server (maintainer, 2026-12-05, v0.8.0): dry run counted 931 as expected, then `--confirm`. 2026-12-04: `queries.stocks.empty_row_census` / `drop_empty_rows`, `scripts/stock_drop_empty.py` (dry run by default, `--confirm`), reason `drop_empty`; `test_stock_drop_empty_pg.py` in both modes (NULL, blank and spaces removed; negative, located 0 and stocked rows kept; one log row each; second run a no-op). OPERATIONS, SYSTEM_REFERENCE. Accept: dry run on the server (expect 931), then `--confirm` |
| T13.2 | done | Accepted: the *Belum dicatat* tab showed the expected 30 / 355 on the server (maintainer, 2026-12-05). 2026-12-04: `queries/stock_coverage.py` (one recursive SQL statement, resolved like `order_payload._components`), `GET /admin/stock/unrecorded?days=` → `{days, sold, located, unrecorded}`; console Stock & finder tab *Belum dicatat* (coverage line, table opening the item card, CSV), `stores/unrecorded.ts`; reason `drop_empty` labelled. `test_stock_coverage_pg.py` (round 7 cases, the window, an oracle against the payload code on the dev seed, the route), `unrecorded.test.ts`. API, SYSTEM_REFERENCE, V2_UX §2.11. Accept: on the server the tab shows 30 / 355 before any recording |
| T13.3 | done | 2026-12-04: `order_payload.item_parts` (standard BOM down to parts, like an order line by SKU), `GET /v2/items/{sku}/parts` in `routers/v2/items.py` (workers and admins, version-gated) → `{sku, assembled, parts}`; 404 `item_not_found`. `test_item_parts_pg.py` (plain, header without details, nested with sums, unknown and case, admin 200, gate 400). `client_v1.json` unchanged; `client_v2.json` +1 route; route roles, OpenAPI regenerated. API.md |
| T13.4 | done (UX accepted 2026-12-06) | 2026-12-04: `ops/FinderLogic.kt`, `ui/ops/FinderScreen.kt` (tray panel; bin-lookup row; *Catat lokasi* = Count locked to the item with `StockLock(task = false)`, new `err_record_for`), `OpsController.tray`/`lastQuery`/`itemParts`, `OpsRepository.itemParts`; strings in both languages. Two deviations from P-82: the tray is a **panel of the screen, not a modal sheet** (a sheet is its own window and would take the scanner's keys), and **any single result** opens it. `FinderLogicTest`, `StockFlowTest` (recording lock), `OpsControllerTest` (single result opens, location keeps "not found" quiet, parts lookups and URL encoding, logout closes); 211 unit tests, lint clean. V2_UX §3.2, client-android README. No version bump yet (with T13.8 or at release). Accept: emulator, your UX acceptance **UX accepted 2026-12-06.** A similar tray for the console's Stock & finder is requested, not planned (TODO.md §5). |
| T13.5 | done | 2026-12-04: `backend/src/layout_data.py` (schema v2 rules, `validate` per P-86, `merge`, `norm`; dependency-free); `tools/warehouse-layout/layout_to_json.py` rewritten into functions: schema v2 (`regions` cluster/stairs/lift/wc/floor, `outlines`, `locationRule`, no pin), the largest unnamed region per floor = `floor`, `cluster-locations.json` kept (defaults per P-85, written labels never rewritten), `--plot` SVGs; sample bins dropped (T13.8 has its own fixtures). `cluster-locations.json` committed: 15 named clusters, `L1-rak` → `101`. `test_layout_data.py` (committed files reproduce, floor sizes 518/190/350/343, default numbering and skips, each refusal, prefix rule, merge). README. Accept: the maintainer checks the labels and floor regions on the plots |
| T13.6 | done | 2026-12-04: `services/layout_service.py` (reads both files from `WAREHOUSE_DATA_DIR`, validates together, merges, caches by size and mtime, ETag = hash), `routers/v2/layout.py`: `GET /v2/layout` (any login, not gated; 304; 404 `layout_missing`; 503 `layout_invalid`, never half-served) and `POST /v2/events` (gated, fixed names, ≤ 8 scalar props, one `client_event` log line). **One change to P-88:** events answer 200 `{recorded: true}`, not 204, because the v2 contract requires a 200 on every operation the app calls. `WAREHOUSE_MAP` → `features.warehouse_map`; `WAREHOUSE_VOLUME` in `compose.yaml`; `.env.example`. `test_layout_routes.py` (merge and ETag/304, a changed file, an invalid pair and bad JSON → 503 with a log line, missing → 404, login needed, the flag in `/meta` and `/v2/meta`, events logged and refused). `client_v1.json` unchanged; `client_v2.json` +2. OPERATIONS (settings, "Warehouse layout"), API.md (routes, codes), SYSTEM_REFERENCE. Accept: the maintainer copies the files to the server with the flag off |
| T13.7 | done (UX accepted 2026-12-06) | 2026-12-04: `lib/locations.ts` (`labelIndex`, `displayLocation`, `displayLocations`, `labelOf`, `locationFromInput`; exact and prefix rules), `stores/layout.ts` (ETag revalidation, ids without a layout); labels in Stock & finder (table, picker, search, item card, changes), Orders (pick lines), Tasks (detail, count dialog); `lib/stock.ts` `filterStock`/`describeChange` take the label. Server: `layout_data.LabelIndex`, `layout_service.label_lookup`, stock CSV gains `Location Label`. Tests: `locations.test.ts`, `layout.test.ts` (304 path), `stock.test.ts` (search by label, change text), backend `test_layout_data.py` and `test_layout_routes.py` (CSV). 154 console tests. Console README, V2_UX §2.11, API.md. Accept: your look at the Stock page **UX accepted 2026-12-06.** |
| T13.8 | built, acceptance open (build 9 / 2.5.0) → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | 2026-12-04: `ops/WarehouseLayout.kt` (model, `LocationIndex`: exact and prefix matchers, `displayLocation(s)`, `fromInput`; `regionAt`, `mapPlan`), `ops/LayoutStore.kt` (10-minute refresh, file cache for offline), `ui/ops/FloorMap.kt` (clusters, landmarks, floor, outlines; highlight = fill + thick outline + bold label tag; plain labels only where they fit; zoom, pan, tap), the tray's map with floor chips, *not on the map*, cluster tap → location tray, parts' clusters; labels and typed labels in Finder, Stockkeeping (also count tasks) and Picking; trial events (`OpsController.event`); *Peta gudang* switch in the hidden settings (`ScanPrefs.mapOnDevice`, on by default) and `mapShown` = flag and switch. **Not done:** the separate *Full map* screen (MQ1, optional). **After merging step 8 (2026-12-05):** `warehouse_map` is a T8.5 device key (model, console form *Peta gudang* Ikuti perangkat / Nyala / Mati, `DeviceConfigSync` sets the switch; joins `config_version` only once set), and `LayoutStore` sends the ETag (`ApiResponse.etag`, 304 keeps the copy; `test_device_config_pg`, `devices.test.ts`, `DeviceConfigSyncTest`, `LayoutStoreTest`). `WarehouseLayoutTest`, `LayoutStoreTest`, `MapShownTest`, `OpsControllerTest` (events); 225 unit tests, lint clean. **Emulator, 2026-12-04** (API 30, local backend with `WAREHOUSE_MAP=true` and the committed layout): an item at `203` shows *L2 Cluster 1 · 203* and the highlighted cluster; the cookie kit shows chips for Lantai 2 and 3 and its parts; tapping `301` opens its location tray; *Catat lokasi* on an unrecorded item with the location typed as *L2 Cluster 5* recorded 7 at `210` and the tray redrew with the map; the six events reached `backend.log`. Found and fixed there: a highlighted label overflowing a narrow cluster (now on its own tag) and landmark labels overlapping (now only where they fit). V2_UX §3.2, client-android README. Accept: your UX acceptance, then the floor trial (T6.16) **2026-12-06:** the floor trial after UX acceptance is this row's own (no longer T6.16, which closed). |
| T14.1 | done | Green on PR #34 and on `dev`. Path filter seen working on the first Dependabot PRs (2026-12-05): #40 (Gradle) ran only `android`, #38 (npm) only `admin-web`, #41/#42 (uv) only `backend` and `migrations`; `ci-ok` passed with the skips and failed on #39 (its `admin-web` failed). 2026-12-05: `ci.yml`: `changes` (dorny/paths-filter v4.0.3; backend also on `tools/warehouse-layout/**`, android and admin-web also on `backend/openapi/**`), `workflow-lint` (actionlint 1.7.12, clean locally), `ci-ok`; PR-only cancel; timeouts; every `uses:` outside `flutter` SHA-pinned (checkout v7.0.1, setup-uv v10.4.2, setup-java v6.3.0, setup-android v4.0.4, setup-gradle v6.4.1, setup-node v7.2.0); `persist-credentials: false`. TESTING.md, RELEASE.md §2. Accept: green on the PR and `dev`, then a docs-only PR skips the filtered jobs |
| T14.2 | done | Merged as #35; green on the PR. 2026-12-05: jobs `gitleaks` (v8.30.1, redacted; PR range or full history; `.gitleaks.toml` allowlists `docs/external/`: full history 0 findings), `semgrep` (1.188.0, `p/default`; `.semgrepignore`; 31 findings → 0: 16 by ignored paths (tests, archive), 2 by pinning the flutter actions at their tags' SHAs, 13 by inline `nosemgrep` with reasons in 12 files, 2 of them `TODO(ci-hardening)`: RSA 2048, nginx as root), `pip-audit` (2.10.1, `--disable-pip --no-deps`; clean), `npm-audit` (clean), `dependency-review` (v5.0.1, PRs, high; ran with `continue-on-error` until the dependency graph was on, removed in T14.3); all in `ci-ok`. `.github/dependabot.yml` (Actions, uv with `ty` alone, npm, Gradle; to `dev`; 7-day cooldown, which Semgrep asked for). TESTING.md |
| T14.3 | done | Merged as #43; green on the PR. 2026-12-05: `ty` 0.0.61 found 55 errors in `src/`: 31 fixed in code (typed `responses` dicts ×9; `model_validate` instead of `**` unpacking ×9 diagnostics in 2 places; walrus in `order_payload`; `load_marketplace` takes `int | None`; dict comprehension for header ids; `Sequence` for `done`; `builtins.list` under a method named `list`; `norm` as a def; `user is None` guards ×2; `_supplier_barcode` returns `str`; `parse_utc_offset` narrowing; `v2_tag` takes `str | Enum`), 24 suppressed per line with `# ty: ignore[<rule>]` and a reason (CHECK-constrained `Literal` ×7, NULL language mapped by its validator, owner never NULL in those queries ×5, redis-py stubs ×3, exceptions tagging ×2, FastAPI `Request` default and `openapi` override, `rowcount`, `Literal[EVENT_NAMES]`, console-scope username ×2); the old mypy `# type: ignore` codes replaced. CI `backend`: `ruff format --check` (already clean) and `ty check`; job renamed `backend (lint, types, unit, contract, PostgreSQL)`. Dependency review now blocking (graph on). Full pytest with PostgreSQL: 973 passed; a deliberate return-type error fails `ty check`. TESTING.md, plan §1.3/§1.4, CLAUDE.md |
| T14.4 | done | Merged as #44; green on the PR. 2026-12-05: dev dependencies `eslint` 10, `@eslint/js`, `typescript-eslint` 8, `eslint-plugin-vue` 10, `vue-eslint-parser`, `globals`; `eslint.config.js` (recommended sets; the 47 rules eslint-plugin-vue marks `layout` off: formatting is not linted, no Prettier; ignores `dist/`, `src/api/schema.d.ts`); `npm run lint` in CI after `npm ci`. Baseline 1518 → 0: 1516 layout warnings (rules off), `vue/multi-word-component-names` fixed by renaming `Hl.vue` → `HighlightText.vue`, 2 `vue/no-v-html` suppressed per line with the reason (bwip-js QR SVG; escaped close summary). Vitest 167 passed, vue-tsc, build, Semgrep clean. TESTING.md, admin-web README |
| T14.5 | done | PR #45, green (the job skipped without the label, as intended). 2026-12-05: job `integration (API smoke)`: `workflow_dispatch` or the PR label `run-integration` (`labeled` added to the PR event types); PostgreSQL + Redis services, schemas as `init.sql`, `alembic upgrade head`, Uvicorn with a random per-run admin password (masked), `SHOPEE_AUTO_SYNC_SECONDS=0`, no Shopee credentials; waits for `/meta`; prints the backend log. `tests/smoke/test_api_smoke.py`, marker `smoke` (deselected in `addopts`): 13 tests (`/meta`, `/v2/meta`, JWKS, 401 without token and with a wrong password, 9 admin reads). Run locally against a real backend: 13 passed; the default run deselects them. Manual CI run (workflow_dispatch on the branch, run 47509369407): `integration` 13 passed, password masked, every other job green. Not in `ci-ok`. Playwright against the console: backlog |
| T14.6 | done | Applied by the maintainer 2026-12-05 (checked through the API: the ruleset requires only `ci-ok`; dependency graph on, 375 packages; Dependabot alerts on, 0 open). 2026-12-05: TESTING.md "Repository settings": replace the ruleset's four required checks with `ci-ok` (UI steps and a `gh api` alternative); Dependabot alerts on. Accept: the maintainer applies it; a PR shows `ci-ok` as the only required check |
| T15.1 | done (accepted 2026-12-06) | 2026-12-05: `lib/workerColor.ts` (`PALETTE` 12 × light/dark, `hashIndex` FNV-1a, `assignColors` sorted tie-break, `workerColor`, `cardLineStyle`), `stores/workerColors.ts` (shared assignment, loads the worker list once), `lib/useWorkerColor.ts` (theme), `components/WorkerDot.vue`. OrderCard left line + dot; dots in ScanRow, DayGroup (History), Tasks section headers, Workers (table and cards). Tests: `workerColor.test.ts` (9: palette contrast 3:1 on light and both dark backgrounds, stable hash, 12 distinct, order independent, clash moves the later name, >12 workers, unknown name, theme variant, card line). Accept: UX acceptance pinned for later (CONSOLE_UX_DELTA UX-A) **Accepted 2026-12-06** after the v0.9.0 deploy (smoke test passed). |
| T15.2 | done (accepted 2026-12-06) | 2026-12-05: `ordersBoard.reveal(sn)` (clears only the hiding filters: category, courier, hide done, search, and the tag chip in paired rows; opens group and card; `focus`), `lib/orderJump.ts` (`orderJumpLink`, `findJumpTarget` with frame retries, reduced motion), `OrdersView` handles `?sn=` after the orders load (Ongoing, scroll, `.oc-jump` outline fading over 2 s, query dropped; not ongoing → History with that search), `data-jump` on paired rows and on cards outside paired. Tasks: desktop cell is a `RouterLink`, mobile card is wrapped in one. Strings `orders.jump.*` (EN, ID). Tests: `ordersBoard.test.ts` (+6: not found, filters kept when shown, only hiding filters cleared, group and card opened, tag chip in paired, tag chip kept outside paired), `orderJump.test.ts` (3). Not checked in a real browser. Accept: UX acceptance pinned for later (CONSOLE_UX_DELTA UX-A) **Accepted 2026-12-06** after the v0.9.0 deploy (smoke test passed). |
| T16.1 | done | 2026-12-06: `ShopeeLogisticsStatus` now has Shopee's 13 values (`PENDING_ARRANGE`, `COD_REJECTED` added; `REQUEST_CANCELLED` → `REQUEST_CANCELED`), `DEAD_LOGISTICS_STATUSES`. Nothing read the enum, so no behaviour change. Tests: `test_models.py` (+2: enum equals the literal list, dead set; fail at import without the change). Ruff, `ty` clean; pytest 594 passed, PostgreSQL integration tests skipped (no `TEST_DATABASE_URL`; the change touches no DB). |
| T16.2 | done | 2026-12-06: migration `a8c2e4f6b1d3` (`superseded_at`, unique `(order_sn, package_number)`; stops with a message on duplicates). The maintainer ran the duplicate check on the server: empty. Model updated. Test: `test_order_info_superseded_migration` (guard raises, clean upgrade, constraint rejects a duplicate, downgrade drops the column); the existing round-trip and no-drift tests pass. PostgreSQL 18.4 via Podman. |
| T16.3 | done | 2026-12-06: `sync_shopee_orders_to_db` keys packages on `(order_sn, package_number)` (one query by order) and supersedes the stored packages an order's non-empty `package_list` no longer returns; clears the mark on return; `ODPackageList` unchanged. Tests (`test_sync_pg.py`, +7; two fail without the change): re-arrange across three syncs, dead package still returned, package returns, empty list, order not in the sync, failed tracking, same number on two orders. PostgreSQL 18.4 via Podman. |
| T16.4 | done | 2026-12-06: `ShopeeOrderInfo.live` property and `ShopeeOrderInfoResponse.live` (default true; additive, `info` unfiltered; `client_v1.json` unchanged and its test passes), exports `openapi/v2.json` and `admin.json` regenerated, `schema.d.ts` regenerated. Console: `livePackages()` in `lib/orders.ts` drives `packageCoverage`, `packState`, the card's split line, `PairedBoard` notes and `CloseDialog`; label matching still uses every tracking number. Tests: `test_models.py` (+7 parametrized), `orders.test.ts` (+1: re-arranged order is packed on its live label, real split with a dead extra still needs both, old server without the flag). Backend 996 passed with PostgreSQL; console typecheck, lint, 196 Vitest, build and `check:api` green. **Not done:** the console layouts checked in a browser at both widths (text-only change, but UX.md 1.3 asks); the Android build and the Flutter apps (no source change; the v2 field has a default). |
| T16.5 | done | 2026-12-06: `scripts/reconcile_packages.py` (dry run by default; `--confirm` refetches the orders with more than one `order_info` row through `fetch_chunk_details` and `sync_shopee_orders_to_db`; counts only; exit 1 on failed chunks), `queries.multi_package_order_sns`, `count_superseded_packages`. Tests: `test_reconcile_packages_pg.py` (4: selection, supersede and counts, failed chunk, dry run). Docs: OPERATIONS.md. **To run on the server after deploy; not run against Shopee here.** **2026-12-07 (review follow-up):** the script ran without the server's sync lock (an in-process `asyncio.Lock`), so a run during a sync could hit the unique constraint; `sync_shopee_orders_to_db` now takes the PostgreSQL advisory lock `SYNC_UPSERT_LOCK_KEY` for its transaction. Test: `test_sync_pg.py` (+1, fails without it). |
| T16.6 | done | 2026-12-06: KNOWN_LIMITATIONS #19 (orders stop refreshing once SHIPPED). Step 16 merged (#59); the server steps are in TODO.md §1. |
| T17.1 | done | 2026-12-06: UX brief written as UX.md §3.6 (Finder tray, built-to-match; the head, the states, the phone panel). No prototype (not asked). |
| T17.2 | done | 2026-12-06: `Layout` widened (`grid`, `outlines`, region `cells`, `labelAt`, all optional); `lib/floorMap.ts` (`clusterFor` exact/prefix, `mapPlan`, `cellAt`, `regionAt`, `regionWidth`); `matchLocation` and `itemsAt` in `lib/stock.ts`; the `/meta` switch in `stores/finderTray.ts`. Tests: `floorMap.test.ts` (9), `stock.test.ts` (+2), `finderTray.test.ts` (5). |
| T17.3 | done | 2026-12-06: `components/stock/FloorMap.vue` (SVG, zoom 1–5× by wheel and ＋ − ⟲, drag pan, focusable clusters with `aria-label`, highlighted cluster with fill, thick edge and tag; landmarks tinted lightly), `FinderMap.vue` (head, floor chips, not-on-map lines). Looked at in Firefox with the real layout. **2026-12-07 (review follow-up, delta round 3):** `touch-action` is `pan-y` at 1× (the page scrolls over the map) and `none` once zoomed; two-finger pinch zooms (it was in round 1 and missing); the wheel zooms only when zoomed in or with Ctrl; a live stock frame no longer resets the floor the user picked (`FinderMap` resets the floor only when the highlighted clusters change). Tests: `stockView.test.ts` (+3; each fails without its change). Not checked on a real phone. |
| T17.4 | done | 2026-12-06: `stores/finderTray.ts` (selection, open, manual collapse, `mapEnabled`), `StockView` (left column tables over map, sticky sidebar, bin row, row highlight), `LocationItems.vue`. Tests: `stockView.test.ts` (desktop, fallbacks: flag off, no layout, layout without a drawing). Strings `finder.*` (EN, ID). |
| T17.5 | done | 2026-12-06: phone: head under the toolbar with the map inline, bottom panel (`Perbesar` collapses the map without a manual choice), drawer kept for To record and Changes. Tests in `stockView.test.ts` (2). Checked in Firefox at 390 px and 1280 px, not on a real phone and not against a real backend. **2026-12-07 (delta round 4):** desktop Stock tab fills the window (`lib/useFillHeight.ts`): tabs, toolbar and table header frozen, pagination pinned, only the table body scrolls (`NDataTable` `flex-height`); the open map is 25 vh (`FinderMap`/`FloorMap` `fill`, letterbox-aware zoom and drag via `fitScale`/`boxToDrawing`, label floor at the phone's sizes); phone toolbar sticky. Fixed with it: the page took the bottom panel's `panel` class and became a fixed box over the app bar; the Vite dev proxy lacked `/v2`. Tests: `floorMap.test.ts` (+3), `useFillHeight.test.ts` (2), `stockView.test.ts` (+2). Checked in Firefox (Playwright) at 1280×800 and 390×844 against a local backend with the seed and the real layout: toolbar and header stay on scroll, the map strip 201 px of 800. **2026-12-07 (delta round 5):** a location selection is the location filter: cluster click, bin row (clears the search) and the now multi-select dropdown set both; ✕, the same cluster or the filter's × clear both; an item from the filtered table keeps it (`selectLocations`/`clearLocations` in `StockView`; `StockFilter.locations`, compared like the map). Tests: `stock.test.ts` (+2 cases), `stockView.test.ts` (+3; fail without it). Checked in Firefox at both widths. Map strip 25 vh vs 33 vh: compared; **30 vh** decided (delta round 6). Clearing a selection keeps the floor that was showing (round 6 Q22; `FinderMap` keeps `chosen` when the plan empties; `stockView.test.ts` +1, fails without it). |
| T17.6 | in progress → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | Docs done (UX.md §3.6, TODO.md §5 item updated). **Open:** the maintainer's UX acceptance, then archive the spec and delta, remove the TODO item and the backlog row, SYSTEM_REFERENCE if it lists the page. |
| T18.1 | done | 2026-12-11: migration `8c1f5d3e7a92` (renames, text ids, `shopee_items` dropped; stops on a listing BOM of another marketplace; drops the old schema only if its own role owns it). ORM classes renamed (`MarketplaceOrder`, `MarketplacePackage`, `MarketplaceOrderLine`, `MarketplaceRecipient`, `ListingBOM`, `ListingBOMPart`); response models and routes wait for T18.3. `import_service.to_id` keeps 19 digits. Tests: migration both ways with rows, the refusal, the long id. 1044 pytest, 237 Vitest, gate from the previous tag; also run as the restricted `bh_backend` role. `v2.json` and `client_v1.json` unchanged. Runbook text comes with T18.12. |
| T18.2 | done | 2026-12-11: migration `9d2e6f4a8b13`. Shopee's sync, `reconcile_packages` and the claim lookup ask only for Shopee's orders; the guard in `fetch_chunk_details` drops numbers of 15+ digits rather than requiring 14 characters, so an unusual Shopee number still works. Listing BOMs resolve by the order's source (payload and stock coverage). `platform`, `delivery_option` in the payload and `v2.json` (additive); `client_v1.json` unchanged. 1052 pytest, 237 Vitest, gate, Android unit tests (the app ignores unknown fields). |
| T18.3 | done (build 11 / 3.0.0) | 2026-12-11: `/orders…` (root, `/v2`, `/admin`), `get_orders`, `orders_update`; old names kept by `routers/old_names.py` and `OLD_FRAME_NAMES` (frames sent under both names, built once). Console, Android, nginx and the Vite proxy moved. `client_v1.json` unchanged; `client_v2.json` only grew. Response models keep their names (`ShopeeOrderResponse`): not visible on the wire. Checked end to end: old and new names over HTTP and both sockets; console at 1280 and 390 px; on the MT67 AVD: sign-in, list, claim, pick, live reassign. |
| T18.4 | done | 2026-12-12: `services/tiktok/client.py` (signing, `ALLOWED_CALLS` with the five calls, success only on HTTP 200 + `code` 0, 429/36009002 retried after `Retry-After` up to 3 attempts and 30 s, detail drops id-less stubs and refuses more than 50 or non-digit ids, nothing secret logged, network errors re-raised without their cause) and `tokens.py` (`tiktok:auth` in Redis; refresh under 2 days left, a failed one keeps the pair and waits 10 minutes; `tiktok.authorization.ending` daily from 14 days). `scripts/tiktok_connect.py` (link with `state`, hidden paste, `--dev-shop`, `--shop-id`, `--status`; audit `tiktok.connect`). `.env.example`; `tiktok_app_secret` secret in both compose files. Tests: `test_tiktok_client.py`, `test_tiktok_tokens.py`, `test_tiktok_connect.py` (51; removing the allow-list, the status check, the stub filter, the kept token or the hidden cause each fails them). 1119 pytest. Accept: the backend client against the Development Shop with the sandbox's stored tokens (read only): shops, a refresh, a search page, detail with an unknown id dropped, a refused call. The script's own exchange needs a fresh code from the shop owner: run it at switch-on (T18.12). |
| T18.5 | done | 2026-12-12: `services/tiktok/mapping.py` (pure; P-277 map, `UNPAID`/`ON_HOLD` skipped, unfamiliar status, bundle or an open order without lines → `NEEDS_ATTENTION`, not pickable; no deadline → not stored; lines folded per `sku_id` without cancelled ones; one package row per package id), `sync.py` (`TIKTOK_SYNC` off/shadow/on, `TIKTOK_AUTO_SYNC_SECONDS`; `update_time` window from the last good run minus 10 min, 2 days at first; **a cursor per mode**, so shadow never makes `on` skip; hourly re-read of open orders by id, missing ones a `not_found` issue; the Sync button runs it first, at most every 30 s, never failing the request; first Tokopedia order logged once), `queries/tiktok_orders.py` (Shopee's lock, retention, T16.3 supersede and owner notice; gone-on-arrival not stored; a missing tracking number keeps the stored one; a number another source owns is an issue and untouched). Migration `ae3f7b5c9d24`: `marketplace.order_issues` (unique per source, order, reason; reopened, resolved when read without that reason; logged once at ERROR). `DEAD_LOGISTICS_STATUSES` gains TikTok's `CANCELLED`. Tests: `test_tiktok_mapping.py` (26), `test_tiktok_sync.py` (16), `integration/test_tiktok_store_pg.py` (14); switching off the conflict check, shadow, the per-mode cursor, the cancelled-line rule, the gone skip or the kept tracking each fails them. 1175 pytest, migration gate, down/up of the new revision; contracts unchanged, `admin.json`/`v2.json`/`schema.d.ts` only the `/orders` description. Accept: against the Development Shop into a throwaway database: shadow read 8 and stored nothing; on stored the 4 open or in transit and skipped 4 already cancelled or delivered; a second run found nothing new. |
| T18.6 | done | 2026-12-12: `_claim_after_lookup` dispatches by shape (P-281): 18 digits → `_claim_after_tiktok_lookup` (under `tiktok.sync.lookup_lock()`: claim again, `lookup_order`, claim only an order stored now and active); `ORDER_SN_SHAPE` narrowed to `\d{6}[0-9A-Z]{8}` (14 characters, F35); anything else asks nobody. `tiktok.sync.lookup_order`: only while `TIKTOK_SYNC=on`, never for another shape; stores through `store_tiktok_orders` and the run's follow-up (outbound close, frames); a stub is not found; a failure is `None` and logged. Tests: `test_claim_by_shape.py` (21: 18 digits asks TikTok only, 14 Shopee only, 12/13/15/17/19 digits and a tracking number ask nobody, each unclaimable answer is 404, stored meanwhile, lookup off/shadow/stub/failure/shape), and the whole path on PostgreSQL in `test_tiktok_store_pg.py`; restoring the wide shape, dropping the dispatch, looking up in shadow or claiming an inactive order each fails them. Existing `test_claim_refresh.py` unchanged and green. 1196 pytest; routes, exports and both client contracts unchanged. |
| T18.7 | done → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | 2026-12-12: `import_service`: every sheet row keeps its row number (`ROW`), and the new errors name it. `id_damaged` (a number of 16+ digits, or scientific-notation text) → `id_stored_as_number`, the row is dropped; Shopee's 9-12 digit numbers unchanged. `MarketPlace` column (`to_source`: Shopee/empty → shopee, TikTok/TikTok Shop/Tokopedia → tiktok, else `unknown_marketplace`); a detail's source is its own column, else its header's. Listing BOMs deduplicated, counted and (update mode) replaced per `(source, listing_id)`, not per id. §3 as errors: `sku_spaces`, `sku_case_clash` (in the sheet, and against stored items in update mode), `item_without_name`, `bad_quantity` (all four BOM quantity columns; empty detail quantity still 1), `item_twice`. Console strings EN and ID; `ImportIssue.code` description, `admin.json`, `schema.d.ts`. Tests: `test_import_parse.py` (+24), `integration/test_import_pg.py` (+3: TikTok beside Shopee and update per marketplace, case clash against stored items, a damaged id writes nothing); undoing the per-source delete, the number check, the stored-SKU clash, the per-source dedupe or the zero-quantity rule each fails them. 1223 pytest, 237 Vitest, typecheck/lint/check:api. **Accept open:** a dry run of the real workbook on the server; the new rules may now report rows that the import used to fix or accept silently (spaces, a 0 quantity, an item without a name). Fix those in the workbook, then the counts should match. Console import page not opened in a browser: only its strings changed. |
| T18.8 | done | 2026-12-12: `GET /admin/order-issues` (`require_admin`; `routers/admin_order_issues.py`) → `{issues, unmapped, warnings}`. New dev-only permission `marketplace.alerts`, checked in the handler: devs also get `unknown_platform` issues (`queries/order_issues.DEV_ONLY_REASONS`) and the warnings (`tiktok/alerts.evaluate`, pure: not connected, authorization ≤ 14 days, sync failing after max(3 intervals, 30 min), no Tokopedia order for 2 whole business-time days, counted from the newest Tokopedia create time or the first good run, quiet while off or failing). The sync now keeps `tiktok:sync:last_tokopedia` and `tiktok:sync:since`; mapping reads `create_time`. `order_payload.unmapped_lines` (a listing BOM without parts counts as unmapped). Console: `stores/orderAttention.ts`, `components/orders/OrderAttention.vue` above the Orders tabs; EN and ID. Tests: `test_tiktok_alerts.py` (16), `integration/test_order_issues_pg.py` (6: client 403, admin vs dev, unmapped across marketplaces with string ids, an issue leaving the list when read again, quiet while off, empty listing BOM), sync bookkeeping (+1), `test_permissions.py` updated on purpose, `orderAttention.test.ts` (6); dropping the dev-only filter, the warnings gate, the quiet-while-failing rule, business days or the empty-BOM rule each fails them. 1244 pytest, 243 Vitest; `route_roles.json` +1 route; client contracts unchanged. Accept: throwaway server and data, Firefox at 1280 and 390 px as admin and as dev: banner, 3 (admin) / 4 (dev) problem cards, 4 unmapped cards, the dev's red "not connected" alert, no overflow, no page errors; Indonesian checked on screen, English by tests. |
| T18.9 | done | 2026-12-12: `lib/orders.isInstant` reads `delivery_option`, then the courier name, hyphens and underscores as spaces; `marketplaceName`, `MarketplaceMark.vue` (outlined tag in the marketplace's colour) on `OrderCard` (paired rows and phone cards), History → Orders done and day groups; an *Instant / same day* tag on the card, which also shows the delivery option. Marketplace filter: `ordersBoard.platform`/`platforms` (shown once two marketplaces are among the ongoing orders; cleared by a jump when it hides the order, and by *Clear filters*), and History's own, sent as `platform` to `/admin/history/orders` (`HistoryFilter.platform`, orders only). The Sync button says *Sync orders* / *Sinkronkan pesanan*. Tests: the four Tokopedia options with every courier, plain options regular, 22 Shopee courier names classified exactly as the old rule, the filter, names (`orders.test.ts`), the board filter and jump (`ordersBoard.test.ts`), history by platform over HTTP on PostgreSQL; dropping the hyphen rule or the delivery option each fails them. 277 Vitest, typecheck/lint/check:api. Accept: Firefox at 1280 and 390 px with Shopee, Tokopedia and TikTok Shop orders: marks on every card, the instant tag on the same-day Tokopedia order only, the filter shown, History filtered to Tokopedia; no overflow, no page errors. |
| T18.10 | done (build 11 / 3.0.0) | 2026-12-12: `ops/OrderLogic.marketplaceMark` (name and colour, the console's; unfamiliar platforms as they came in grey; null or blank: none) and `ui/ops/MarketplaceTag.kt` on Picking's order card and Tasks' order row, in a `FlowRow` after the progress line (beside the title it pushed an 18-digit id onto two lines on the MT67). Wording: no user-visible text said "Shopee" for any marketplace; the two Shopee error messages stay, as the TikTok claim path never sends those codes (only `order_not_found`). Scanning unchanged. Tests: `MarketplaceMarkTest` (4: known names, unfamiliar in grey, none, and a list decoded with OpsRepository's settings: an order without `platform` (Shopee), a Tokopedia one with an 18-digit id, `delivery_option` and an unknown field, one with `platform` null); dropping the grey fallback fails them. `./gradlew lint testDebugUnitTest assembleDebug`: 277 tests. Accept: MT67 AVD (480×800, 240 dpi, API 30) against a throwaway server: Picking's List and Tasks with a Shopee, a Tokopedia and a TikTok Shop order, Indonesian; ids on one line, nothing cut. Flutter apps untouched. |
| T18.11 | blocked → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | MQ8: a real Tokopedia label, on the next device day. |
| T18.12 | doing → **still open on 2026-12-12, continued in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md)** | 2026-12-12: runbook section *v3: Tokopedia and TikTok Shop orders* (DEPLOY_RUNBOOK §4): stage 0 (SKUs, workbook dry run, empty secret file, `.env` with `TIKTOK_SYNC=off`), 1 deploy with the sync off (rollback revision `a8c2e4f6b1d3`), 2 connect, 3 shadow for a day (what to compare in `tiktok.sync.done`), 4 tell operators, 5 on (rollback becomes `off`), 6 scanner app once settled. Found while writing it: a rollback after TikTok listing BOMs were imported would have blocked the next deploy (the downgrade wrote `TIKTOK`, which the upgrade refuses). The downgrade now writes `v3:<source>` and the upgrade takes exactly that back, parts included (`test_marketplace_schema_round_trip_keeps_tiktok_listing_boms`, fails without the fix); migration gate passed. Accept: the maintainer's go-ahead at each stage. |
| T18.13 | done | 2026-12-12: SYSTEM_REFERENCE (history `platform`, import `MarketPlace` column and checks, console marketplaces §12.3, new §12.5 Android mark), KNOWN_LIMITATIONS #20 (what the sync leaves out), PROJECT index, TODO.md (one pending list for step 18; the backlog line removed). Archived with banners and a README section: MARKETPLACE_REVIEW, MARKETPLACE_SANDBOX_SPEC and its findings template. MARKETPLACE_DELTA and MARKETPLACE_SANDBOX_FINDINGS stay active until MQ8 and the live observations are settled (TODO.md). Every relative link in `docs/` checked; 12 links broken since earlier archive moves (`V2_UX`, `V2_SERVER_ADDRESS`) fixed on the way. |
| T19.1 | done | 2026-12-12: sidebar menu `flex-shrink: 0` (`AppShell.vue`, sidebar and drawer): it shrank to the space above the version line and clipped its items, so the sidebar never scrolled. TikTok Shop mark `#000` / `#fff` by resolved theme (`MarketplaceMark.vue`). `paired.strayNote`, `close.strays`, `history.scanLeft` reworded and `day.straysNote` removed (EN, ID), two comments. `POST /admin/orders/sync` (`admin_orders.sync_router`, no old name; `tiktok.sync.sync_for_console()` → ok/shadow/recent/running/off/failed, `_run_locked` shared with `sync_now`, `_last_ok`; Shopee with `refresh`, a 502/503 reported as `shopee: failed` + code); `OrderSyncResponse`; console `stores/orders.sync()` posts it and keeps the list when Shopee failed, `lib/orders.syncMessage` (green / amber / red, one part per connection). Backend 1.1.0. Tests: `test_admin_order_sync.py` (12), `smallFixes.test.ts` (6). Ruff, ty, 1256 pytest with PostgreSQL, 301 Vitest, typecheck, lint, `check:api`; `route_roles.json` +1, `admin.json`/`schema.d.ts` grown, `v2.json` and both client contracts unchanged. Checked in Firefox: the sidebar scrolls at 1366×500 (last item from 750–792 px to 409–451 px). Not run against a real server (the TikTok outcomes are unit-tested). |
| T19.4 | done | 2026-12-12: `lib/size.ts` (70/80/90/100 %, default 80, `oc.console.size`, like the theme; delta round 3) and `lib/tokens.ts`: Naive `themeOverrides` built by scaling every pixel-length variable of every component's `self()` (85 components, 628 values; colours and radii untouched, so one set for both themes; text to 0.1 px) plus CSS variables on `<html>` (`--oc-bar-h`, `--oc-side-w`, `--oc-pad`, `--oc-pad-phone`, `--oc-font`, …). *Size* in the account menu. `AppShell`: top bar, sidebar width, content padding and version line on the tokens; on desktop the top bar shows *Order Checker Console / page* and Accounts, Audit and Logs dropped their title rows. Shopee IP banner one line (title, IP, Copy, Details, ✕); the attention banner one line (title leads the summary). `useFillHeight` and the phone sticky offsets (FrozenPage, Stock toolbar) read the padding tokens. Console 0.3.0. Tests: `size.test.ts` (5), `shell.test.ts` (5). 311 Vitest, typecheck, lint, build (+11 kB main chunk). Checked in Firefox at 1600×750: old console at 80 % device scale vs new at 100 %: top bar 38 px both, tab bar 54–88 both, menu items 34 both, text 11.2 px; with the Shopee IP banner and one alert the tab bar starts at 150 px (271 before). Phone 390 px at the tokens. Left for T19.5: the Orders components' own fixed sizes (head 130 px vs 109 px). |
| T19.2 | done | 2026-12-12: `shopee_order_probe --times` and `tiktok_order_probe` built; the maintainer ran both on the server the same evening (one prepaid Shopee order; five TikTok Shop orders awaiting shipment, four COD). Samples and the confirmed ready-time rule in CONSOLE_COMPACT_DELTA round 5. The run found that `--times` dropped the sync's optional fields, so the answer failed validation; fixed with a test. |
