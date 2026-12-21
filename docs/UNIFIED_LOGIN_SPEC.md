# Unified login for sister services: review and spec

> **Status: review, step 1 of the planning flow (no code changes).** Checked against `dev` @
> `61ddeaa` (2026-12-21). Source: issue #100 and its comments (the order-checker review, the
> follow-up on transport and revocation, and routers' answer of 2026-12-21). Routers' side is
> in its own repository, `docs/UNIFIED_LOGIN_SPEC.md` (accepted there in `ROUTERS_DELTA.md`
> round 2, the order-checker proposals recorded in its §9, commit `b47cdfd`). Every claim about
> order-checker's current behaviour in §2 was checked in the code.
>
> **Decisions:** [UNIFIED_LOGIN_DELTA.md](UNIFIED_LOGIN_DELTA.md) (round 1, 2026-12-21: U1–U9
> answered; admins get `routers.admin`; round 2: built in parallel with step 23, one release)
> wins over this file. **Planned** as step 24 in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
>
> **Planned as step 24** (step 23 is held by the camera scan work). P-* defaults are the next
> free ones when the plan is written. Not in a release yet (§7).

Related docs:

| Doc | Why it matters here |
|---|---|
| [SYSTEM_REFERENCE.md](SYSTEM_REFERENCE.md) §3 (runtime model), §4.4 (Redis keys), §10 (root routes), the auth tables in §2, the permissions section | What the new endpoints reuse and where they must be listed |
| [OPERATIONS.md](OPERATIONS.md) "Domain access (Cloudflare Tunnel)" | Which hostnames reach which container; finding F1 depends on it |
| `backend/compose.tunnel.yaml` | The tunnel network and its fixed addresses, the model for `compose.sister.yaml` |
| [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md) #6, #8 | Secrets handling; the operator contract v2 must not change (nothing here touches `/v2`) |

## 1. The request

Routers (the van tracking project, a separate compose project on the same server) wants its
console users to log in through order-checker, and needs a way to learn that such a login has
ended. Agreed with routers so far (issue #100, routers' spec §9), all **proposed** until this
spec's delta round decides them:

1. **Login handoff.** In order-checker's console, "Open routers" asks for a one-time code
   (`POST /auth/handoff`). The browser opens `https://<routers console>/sso#code=<code>` (the
   code in the fragment only). Routers' backend redeems the code with its service key
   (`POST /internal/auth/handoff/redeem`) and gets `{sub, sid, lang, routers_role}`. Routers then
   runs its own session (HS256, its own secret). No order-checker token ever reaches routers.
2. **Revocation.** Routers checks a session with `POST /internal/auth/introspect`
   (`{sid, sub}` in, `{active, routers_role}` out), caching each answer for at most 60 s.
3. **Service keys.** Hashed keys with scopes in a new `auth.service_keys` table, not user
   accounts. Routers' key: `auth.handoff.redeem`, `auth.introspect`, later `routes.read`.
4. **Permissions.** `routers.admin` and `routers.view`, given to order-checker roles (U1).
5. **Transport.** An external Docker network `sister-internal`, created once by hand with
   `--internal`, with only the backend containers on it.
6. **Later, not in this step:** `GET /internal/routes?date=` once order-checker has routes,
   and a service key the other way for the parked tracker tab.

The JWKS endpoint (`/.well-known/jwks.json`, removed in 2.0.0) is **not** needed and stays
removed.

## 2. System map (what the code has today)

### 2.1 Sessions and tokens

- RS256 access (15 min) and refresh (24 h) tokens with `sub`, `sid`, `type`, `aud`, `iss`
  (`services/auth_service.py`). Refresh tokens are single use (`consume_refresh_token` deletes
  and reads in one statement).
- Every authenticated request runs `queries.get_user_for_session(sub, sid)`
  (`services/queries/users.py:232`): the user joined with a live `auth.sessions` row
  (`revoked_at IS NULL`). It also updates `last_seen_at` at most once per `LAST_SEEN_INTERVAL`,
  and the device's app version for gated `/v2` requests.
- Logout, an admin's "log out everywhere", a password reset and deleting a user all revoke
  sessions, and the next request answers 401.

### 2.2 Roles and permissions

- `permissions.py`: fixed roles `client`, `admin` and `dev`, also enforced by the database
  CHECK `ck_users_scope`. Permissions live in code, not in the token. Every guard asks for a
  permission (`require(Perm.X)`).
- `auth.users` has `username`, `password_hash`, `scope` and `language`. There is **no display
  name**, so routers shows `sub`.

### 2.3 One-time values in Redis

- The patterns already exist. `ws_token:<urlsafe32>` (`ticket_manager.py`): JSON
  `{username, sid}`, 30 s, taken with `GETDEL` so it is used once. `device_assign:<device>` and
  `device_enroll:<code>` work the same way. Redis ≥ 6.2 is required.
- `login_throttle.py` counts failures per username and **fails open** when Redis is down.

### 2.4 How requests reach the backend

| Path | Reaches | Protected by |
|---|---|---|
| `ops.<domain>` (tunnel) | `admin-web` (nginx), which proxies `^/(auth\|admin\|outbound\|items\|shopee\|meta\|v2)` and `/ws` to the server | Cloudflare Access, e-mail PIN |
| `api.<domain>` (tunnel) | **`server:8000` directly**, every path | Cloudflare Access service token `order-checker-devices`, which is pushed to every device in its server profile (T8.5) |
| LAN `:8000` | `server:8000` directly, every path | the warehouse network |

The container runs `uvicorn src.main:app --port=8000` with one worker (SYSTEM_REFERENCE §3).
The lifespan starts the background tasks, including key rotation and the marketplace syncs.

### 2.5 Audit and account scripts

- `auth.audit_log` (actor = a username, or `cli`) records maintenance actions.
- Accounts above admin are created only by `scripts.create_account`.

## 3. Findings

**F1. An `/internal/` path prefix doesn't keep the endpoints internal.** nginx never proxies
it, but `api.<domain>` sends **every path** straight to `server:8000`. Its only gate is the
devices' Access service token, which is on every scanner, and the LAN port is open too. The
service key would then be the only protection. Options:

| Option | How | Verdict |
|---|---|---|
| A. A separate internal container | The same image with a different command: `uvicorn src.internal_app:app --port 8001`. A small FastAPI app with only the `/internal/*` routes and **no lifespan tasks** (no key rotation, no syncs). It is attached to `default` (to reach the database and Redis) and `sister-internal`, never to `tunnel`, and publishes no port. The main `server` never joins `sister-internal`. | ✅ Recommended. The internal API is unreachable from the tunnel and the LAN, and routers can't reach the main API at all. Sessions are in PostgreSQL and one-time codes in Redis, so the two processes agree without shared memory. |
| B. A second port in the same process, plus a middleware that allows `/internal/*` only on that port | uvicorn binds one address per server, so this needs a second `uvicorn.Server` in the lifespan | Workable, but more code in the main process, and a middleware mistake exposes the endpoints |
| C. A Cloudflare path rule that blocks `/internal/*` on `api.<domain>` | Dashboard configuration | Not enough alone: it lives outside the repo and doesn't cover the LAN port |

With A, routers' base URL becomes `http://oc-internal:8001`. The paths stay `/internal/...`,
so the shapes agreed with routers don't change.

**F2. Introspection must not count as user activity.** `get_user_for_session` updates
`last_seen_at` and the device version. Routers' checks would keep a session looking active
in the console. Introspection needs a read-only query: the same join, without updates.

**F3. Service keys belong outside `auth.users`.** A user row can log in with a password,
appears in the console's lists, and its role is limited by `ck_users_scope`. A separate table
avoids all three (agreed with routers):

`auth.service_keys`: `id` (short random, public), `name`, `secret_hash` (SHA-256 of a
high-entropy secret; argon2 isn't needed for 256-bit random values), `audience` (for example
`routers.bakingholic:<APP_ENV>`), `scopes` (text array), `created_at`, `last_used_at`,
`revoked_at`. Format `ocs_<id>.<secret>` (like routers' `rt_<id>.<secret>`), sent as
`Authorization: Bearer`. Look up by `id`, compare with `hmac.compare_digest`. Two keys can be
live at once, so rotation can overlap (routers' L5).

**F4. Redeem must re-check everything.** The code stores
`{username, sid, aud, issued_at}` under `sso_code:<sha256(code)>` for 60 s and is taken with
`GETDEL`. At redeem time:
- the key's `audience` must equal the code's `aud`;
- the session must still be live;
- the user must still hold `routers.view` or `routers.admin`.

Any failure answers with the same 400 `invalid_code`, so the answer doesn't reveal which check
failed. Unlike login throttling, service-key failures **fail closed** when Redis is down: the
fallback is routers' own login.

**F5. Handoff on the console side.** `POST /auth/handoff` needs a console session and
`routers.view` or `routers.admin` (otherwise 403 `routers_not_allowed`). If Redis is down it
answers 503 `handoff_unavailable`. The console shows "Open routers" only when the user has
the permission and a `routers_console_url` is configured. It opens the URL in a new tab and
builds `#code=` itself. The URL comes from server config, never from the request, so the
console can't be made to send a code to an arbitrary site.

**F6. Introspect answers.** `{active: false, routers_role: null}` for any of these: an unknown
`sid`, a `sub` that doesn't match, a revoked session, a removed user, or a user without a
routers permission. Otherwise `{active: true, routers_role: "admin" | "view"}`
(`routers.admin` wins). It never answers 404 or 403 for a missing session, so a key can't be
used to probe. Calls are not audited, since they happen every 60 s per session. They update
`service_keys.last_used_at` at most once a minute.

**F7. Nothing here touches contract v2 or the Android app.** `/auth/handoff` is a console root
route: it goes into `CONSOLE_ROOT` in `tests/test_v2_routes.py` and into SYSTEM_REFERENCE §10.
The `/internal/*` routes live only in the internal app. A test checks that the main app has
none of them.

## 4. Questions (each with a recommendation)

| # | Question | Recommendation |
|---|---|---|
| U1 | Which order-checker roles get `routers.admin` and `routers.view`? | `dev` → `routers.admin`, `admin` → `routers.view`, `client` → none. Roles are fixed, so a per-user grant would need a new role or a column. Revisit if an admin has to edit routes in routers. |
| U2 | How is the internal surface kept internal (F1)? | Option A: a separate `oc-internal` container from the same image, only on `default` and `sister-internal`, no published port |
| U3 | How are service keys created and revoked? | CLI only at first: `scripts.create_service_key --name routers --audience … --scope …` prints the key **once**; `--revoke <id>`. Both write `auth.audit_log` (`service_key.create` / `service_key.revoke`, actor `cli`). Console management later, `dev` only, if it's ever needed. |
| U4 | Where does "Open routers" go in the console? | In the account menu in `AppShell.vue`, shown only with a routers permission and a configured `ROUTERS_CONSOLE_URL`, which the console gets from an authenticated endpoint, not from public `/meta`. Desktop and phone layouts as usual (UX §1.3). |
| U5 | How long do codes live? | 60 s, single use, in Redis (F4) |
| U6 | Rate limits | Bad service keys: per source address, 10 a minute, then 429 for 5 min, failing closed. Redeem failures per key: 30 a minute. Handoff: 5 a minute per user. |
| U7 | `GET /internal/routes` now? | No. Order-checker has no routes yet. Reserve the path and the `routes.read` scope; build it with the routes tab. |
| U8 | Who creates `sister-internal`? | The maintainer, once: `docker network create --internal sister-internal`, in both projects' deploy runbooks. Both compose files declare it `external: true`. Order-checker's override is `backend/compose.sister.yaml` (adds `oc-internal`). |
| U9 | Which release? | §7 |

## 5. Proposed endpoint shapes (for the delta round, then sent to routers)

```http
POST /auth/handoff                      console bearer token, routers.view|routers.admin
→ 200 {"code": "<urlsafe43>", "expires_in": 60, "url": "<ROUTERS_CONSOLE_URL>/sso"}
→ 403 routers_not_allowed · 503 handoff_unavailable

POST /internal/auth/handoff/redeem      Bearer ocs_<id>.<secret>, scope auth.handoff.redeem
{"code": "..."}
→ 200 {"sub": "...", "sid": "...", "lang": "id", "routers_role": "admin"|"view"}
→ 400 invalid_code · 401 invalid_service_key · 429

POST /internal/auth/introspect           Bearer ocs_<id>.<secret>, scope auth.introspect
{"sid": "...", "sub": "..."}
→ 200 {"active": true, "routers_role": "admin"|"view"} | {"active": false, "routers_role": null}
→ 401 invalid_service_key · 429
```

## 6. Proposed scope of the first build (for the plan)

1. `routers.admin` and `routers.view` in `permissions.py` (U1).
2. Migration: `auth.service_keys`. The migration gate runs.
3. Service-key auth dependency, scopes, rate limit, `scripts.create_service_key` with audit
   (U3, U6).
4. `POST /auth/handoff` and the `sso_code:*` Redis key (SYSTEM_REFERENCE §4.4).
5. `src/internal_app.py` with redeem and introspect, and the read-only session query (F2).
6. `compose.sister.yaml` with the `oc-internal` service; compose tests like the tunnel ones.
7. Console: "Open routers" (U4), checked at both widths.
8. Docs: SYSTEM_REFERENCE (§2 tables, §3 a second process, §4.4, §10, permissions), API.md,
   OPERATIONS (creating and rotating keys, the network, the deploy step).

Tests:
- each permission and each scope, allowed and refused;
- a code used once and after 60 s;
- redeem after logout or after losing the permission;
- a key with the wrong audience;
- introspect for every `active: false` case, and that it doesn't update `last_seen_at`;
- Redis down (503 and fail-closed);
- the main app has no `/internal/*` routes.

PostgreSQL integration tests. No runtime dependency is added.

## 7. Versions

Backend `2.1.0` is on `dev` and unreleased (labels, step 22). This work is additive (minor):
it ships in 2.1.0 if step 24 lands before 2.1.0 is cut, otherwise in 2.2.0. The console needs
a version bump for "Open routers". The Android app is unchanged.
