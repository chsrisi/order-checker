# Implementation plan archive: step 21 closed (the v1 clean-up)

> **Archived 2026-12-19** (on `chore/t21.5-old-names`). Step 21's intro, its planning defaults
> P-298–P-303 and its last task T21.5 (the old v3 "shopee" order names), done once the maintainer
> reported every scanner on 3.0.0 or later and v2.0.0 deployed with app 3.1.0 published
> (2026-12-19). Text as it stood in the plan, with links pointing inside `docs/archive/`; the
> decisions are in [V1_CLEANUP_DELTA.md](V1_CLEANUP_DELTA.md) (round 3 closes it). T21.1–T21.4 are
> in the [2026-12-13 archive](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md). A historical record, not
> maintained.

## Tracker row

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T21.5 | done (2026-12-19) | Wave C: the old v3 names removed (backend 2.1.0, console 0.4.1 types). P-302 checked by the maintainer the same day. | Nothing; ships with the next backend release. |

## The step as it stood in the plan

### Step 21: v1 clean-up

[V1_CLEANUP_SPEC.md](V1_CLEANUP_SPEC.md) and [V1_CLEANUP_DELTA.md](V1_CLEANUP_DELTA.md) round 1,
checked against `dev` at `9a59472` (v1.0.0 deployed, stage 6 done). Removes what v1 left: the v1
operator API and its Flutter client, the Flutter admin (the console moves to `/`), the v1 shape of
the picks table, and the versioning leftovers; the old v3 names wait for every scanner to run
3.0.0 (T21.5). T21.1–T21.4 land on `chore/v1-cleanup` and go to `dev` as one PR and one release,
each task on the maintainer's go-ahead; T21.5 follows in a later release.

Planning defaults:

- **P-298** Versions (spec F7, delta): backend **2.0.0** (routes removed), scanner app **3.1.0** /
  versionCode 12 (T21.4). The console stays **0.4.0**: already raised for steps 19–20 and
  unreleased, and step 21 ships in the same release (the bump rule; corrected 2026-12-13, was
  0.5.0).
- **P-299** What stays at the root (Q3): `/auth/admin`, `/auth/refresh`, `/auth/logout`,
  `/auth/ws-token`, `/meta`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/ws`.
  `/ws` accepts console accounts only (permission `console`); anyone else's ticket is refused at
  the handshake like an invalid one. Everything else at the root that only v1 used goes (spec F2),
  JWKS included (Q9).
- **P-300** The console at `/` (Q4, Q5): Vite `base` `/`, nginx serves the console's `index.html`
  for every non-API path; `/console` and `/console/*` answer 301 to the same path without the
  prefix for this release (bookmarks, the TikTok Redirect URL hint), removed in a later one. The
  image keeps nginx and the console; the Flutter build stage goes. *Classic admin* leaves the
  account menu.
- **P-301 (revised 2026-12-13, built):** `order_sn NOT NULL` can't hold: task picks (T9.1,
  after R1.4) have no order. Instead CHECK exactly one of `order_sn` / `task_line_id` and a
  partial unique index on `(order_sn, sku)`. **No renames** (V1_CLEANUP_DELTA round 2): the
  table holds task picks too, and the scanner app 3.0.0 reads `pick_item_entries_update` on
  `/v2/ws` (contract v2). The renames in the planned text below are void.
- **P-301** (as planned) Picking migration (Q7, Q10, V2_PICKING_DELTA R1.4): rename `pick_item_entries` →
  `order_picks`; `order_sn` NOT NULL (the migration fails, changing nothing, if any row has NULL:
  Q7 counted 0); rows with the same `(order_sn, sku)` merge into the oldest (quantities added,
  stock allocations moved to it) only when owner and task line agree, otherwise the migration
  stops and names them; then unique `(order_sn, sku)`. Downgrade restores the name and drops the
  constraints (merged rows stay merged). The frame becomes `order_picks_update`.
- **P-302** T21.5 starts when the console's Devices page shows every active scanner on
  versionCode 11 or later (delta Q6); until then the old names keep answering.
- **P-303** `api_version` stays in `/meta` and `/v2/meta` as an alias of `server_version` (Q8),
  documented as permanent; `config.API_VERSION` goes and the dev override's environment name
  becomes `SERVER_VERSION` (`API_VERSION` still read, with a warning, for one release).

T21.1–T21.4 are done and accepted (2026-12-13), archived in
[IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md).
The step's intro, defaults, spec and delta stay until T21.5 is done.

**T21.5 Wave C: the old v3 names** (done 2026-12-19: P-302 checked by the maintainer)
- Goal: the old names gone.
- Refs: T18.3, P-283, P-302, delta Q6.
- Change: `routers/old_names.py` and its 10 routes, `OLD_FRAME_NAMES`, the `/ws` command
  `get_shopee_orders`; `client_v2.json` loses the old paths (the one allowed shrink of contract
  v2, recorded in the delta). Backend 2.1.0 or with the release it lands in.
- Tests: the old paths answer 404; no `shopee_orders_update` frame is sent.
- Accept: definition of done; P-302's check by the maintainer.

Dependencies: T21.1 → T21.2 → T21.3 (the Flutter admin reads the old frame); T21.4 independent;
T21.5 after P-302.
