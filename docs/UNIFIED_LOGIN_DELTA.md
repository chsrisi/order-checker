# Unified login for sister services: decision delta

> Decisions on [UNIFIED_LOGIN_SPEC.md](UNIFIED_LOGIN_SPEC.md) (issue #100). One dated round per
> maintainer reply. Earlier rounds are never rewritten; later rounds win.
> Precedence: **delta > plan > spec**.

## Round 1 (2026-12-21)

The maintainer answered U1–U9 of the spec.

### Decisions

| # | Question | Decision |
|---|---|---|
| U1 | Roles for `routers.admin` / `routers.view` | **Admins must edit routes in routers.** `admin` and `dev` both get `routers.admin`. `client` gets nothing. |
| U2 | Keeping the internal surface internal (F1) | ✅ As recommended: a separate `oc-internal` container from the same image (`src/internal_app.py`, port 8001, no lifespan tasks), only on `default` and `sister-internal`, no published port. The main `server` never joins `sister-internal`. |
| U3 | Service-key management | ✅ As recommended: CLI only (`scripts.create_service_key`, `--revoke`). The key is printed once. Both actions are audited (`service_key.create` / `service_key.revoke`, actor `cli`). |
| U4 | "Open routers" in the console | ✅ As recommended: in the account menu in `AppShell.vue`, shown only with a routers permission and a configured `ROUTERS_CONSOLE_URL` (from an authenticated endpoint, not `/meta`). Both layouts. |
| U5 | Code lifetime | ✅ 60 s, single use, Redis (`sso_code:<sha256>`, `GETDEL`) |
| U6 | Rate limits | ✅ As recommended: bad service keys 10 a minute per source address, then 429 for 5 min, failing closed; redeem failures 30 a minute per key; handoff 5 a minute per user |
| U7 | `GET /internal/routes` | ✅ Not now. The path and the `routes.read` scope are reserved; built with the routes tab. |
| U8 | Creating `sister-internal` | ✅ The maintainer, once, with `docker network create --internal sister-internal`, in both deploy runbooks. Both compose files declare it `external: true`. Order-checker's override is `backend/compose.sister.yaml`. |
| U9 | Release | **Waits for step 23 (camera scan) and ships in the same release.** The version is set when that release is cut (an additive, minor change). |

### Consequences

- **`routers.view` has no order-checker role.** U1 gives every console role `routers.admin`,
  so no order-checker user gets `routers_role: "view"` for now. The value stays in the
  agreed answer shapes (`"admin" | "view"`), so routers' `viewer` role works as soon as a role
  carries it. Q-R1 below decides whether the permission is defined now.
- **Release.** Step 24 is planned after step 23 and goes out with it. `docs/RELEASE.md`'s
  release block names both steps when it is written.
- **The spec's shapes (§5) are final**, apart from Q-R1. They are sent to routers after this
  round (routers' T2.4 was waiting for them).
- **Next in the planning flow:** step 24 in `docs/IMPLEMENTATION_PLAN.md`, written from spec §6
  with this round's decisions. Implementation needs a separate go-ahead.

### Open questions

| # | Question | State | Needed by |
|---|---|---|---|
| U1 | Roles | ✅ `admin`, `dev` → `routers.admin` | – |
| U2–U8 | (spec §4) | ✅ as recommended | – |
| U9 | Release | ✅ with step 23, in one release | – |
| Q-R1 | Define `Perm.ROUTERS_VIEW` now, with no role, or only when a role needs it? | ❓ Working default: **define it now, unassigned**. Redeem and introspect already know how to answer `"view"`, and a test pins that no role has it. | When the plan is written |
| Q-R2 | Should a later read-only order-checker role get `routers.view`? | 📌 Kept for later. No such role exists today. | When a read-only role is planned |

## Round 2 (2026-12-21)

### Decisions

| # | Question | Decision |
|---|---|---|
| U9 | Release (round 1: waits for step 23) | **Step 24 may be built in parallel with step 23**; the two ship together in one release. It no longer waits for step 23 to finish. |
| Q-R1 | Define `Perm.ROUTERS_VIEW` now? | ✅ Yes: defined now, given to no role, with a test that pins this |
| Q-R2 | `routers.view` for a later read-only role | 📌 Kept for later |

### Consequences

- Step 24 is written into the plan now (P-330 onwards; step 23 ends at P-329). It is built on
  its own branch off `dev`, beside `feat/camera-scan`. The release block for the combined
  release names both steps.

### Open questions

| # | Question | State | Needed by |
|---|---|---|---|
| U1–U8 | (round 1) | ✅ | – |
| U9 | Release | ✅ built in parallel with step 23, one combined release | – |
| Q-R1 | `routers.view` defined now | ✅ yes, no role | – |
| Q-R2 | `routers.view` for a later read-only role | 📌 kept | When a read-only role is planned |
