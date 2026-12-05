# Testing

## Test layers

The backend suite focuses on fast deterministic unit and contract tests:

- Pydantic boundary validation and safe mutable defaults.
- JWT type/claim behavior, login scope, and refresh rotation.
- Domain-service error translation and WebSocket notification side effects.
- Cache and one-use ticket manager behavior, including Redis failure handling.
- Structured logging fields and exception output.
- Generated OpenAPI completeness, security declarations, and regression routes.

PostgreSQL behavior (row locks, `RETURNING`, schema-qualified migrations, unique
indexes) is covered by the **integration layer** in `backend/tests/integration/`.
SQLite is not an integration substitute because the models use multiple PostgreSQL
schemas.

### Client contracts and OpenAPI exports

- **Contract v1** (frozen, root routes): `tests/test_client_contract_v1.py`, snapshot
  `tests/contracts/client_v1.json`, plus `tests/test_ws_contract_v1.py`. Additive changes only;
  never regenerate the snapshot to make a breaking change pass.
- **Contract v2** (`/v2`, not frozen): `tests/test_client_contract_v2.py`, snapshot
  `tests/contracts/client_v2.json`. Changes must be deliberate and coordinated with an app
  release: a non-additive change fails until the snapshot is regenerated, and the snapshot must
  list exactly `CLIENT_V2_OPERATIONS`.
- Both use `tests/contract_harness.py` (`build_contract(app, operations)`, `diff_contract`).
- **OpenAPI exports** `backend/openapi/v2.json` and `backend/openapi/admin.json` are the sources
  for the generated Kotlin and TypeScript types. `tests/test_openapi_exports.py` fails when they
  differ from `app.openapi()`.

Regenerate after a deliberate change (from `backend/`):

```bash
PYTHONPATH=. uv run python tests/test_client_contract_v2.py --write
PYTHONPATH=. uv run python tests/test_openapi_exports.py --write
```

### PostgreSQL integration layer

- Runs only when `TEST_DATABASE_URL` is set. Otherwise those tests are skipped, so the
  fast loop needs no database.
- The URL must point at a **local, disposable** database whose name ends in `_test`;
  anything else fails the run. The URL is passed to Alembic explicitly, so a test run
  never falls back to a secret file or to `DATABASE_URL`.
- The schema is always built from an empty database with `alembic upgrade head`. The
  suite also checks the full downgrade/upgrade round trip, and that the models match the
  migrated schema (no autogenerate drift).
- Each test starts from truncated tables (`pg_session_factory` fixture), and every
  `get_db()` in the app is routed to the test database.

The Docker test stack starts a throwaway `test-postgres` service automatically. For a
host-side loop, any container engine works:

```bash
podman run -d --rm --name oc-test-pg -e POSTGRES_PASSWORD=test \
  -e POSTGRES_DB=bakingholic_test -p 127.0.0.1:55432:5432 docker.io/library/postgres:18.4-alpine
cd backend && TEST_DATABASE_URL=postgresql+psycopg://postgres:test@127.0.0.1:55432/bakingholic_test \
  uv run python -m pytest -m integration
podman stop oc-test-pg
```

A local `backend/.env` is read by the app config during tests and can override what a test
sets (seen: the single-location cases in `tests/test_stock_queries.py` fail). If tests fail only
in your checkout, run them from a clean worktree (`git worktree add <dir> <branch>`, then the
same command from `<dir>/backend`); a fresh worktree has no `.env`.

The release migration smoke test must start with an empty PostgreSQL volume and
run `alembic upgrade head`; testing only an already-upgraded developer database
can hide schema qualification and migration ordering defects.

## Commands

The canonical backend run uses Docker and needs no host Python environment:

```bash
cd backend
docker compose -f compose.yaml -f compose.test.yaml run --build --rm tests
```

For a faster host-side loop (using `uv` or Python 3.14):

```bash
cd backend
uv run python -m pytest
```

When running `pytest` directly on the host, use `python -m pytest` or `uv run python -m pytest` to ensure `PYTHONPATH` includes `backend` so imports from `src` resolve properly.

Coverage is branch-aware and enforces the baseline configured in `pyproject.toml` (minimum 55%). Key test areas include:
- Barcode resolution pipeline (`_first_token`, `_sku_candidate`, `_supplier_barcode`, `resolve_barcode_to_item`).
- Marketplace BOM tree quantity scaling (`qty` parameter).
- Shopee order detail and package tracking list chunking.
- Auth JWT rotation, admin requirements, and domain exception handling.

To inspect HTML coverage:

```bash
uv run python -m pytest --cov-report=html
```

Flutter checks run separately:

```bash
cd frontend/client && flutter analyze && flutter test
cd frontend/admin && flutter analyze && flutter test
```

Android operator app v2 (`frontend/client-android`, needs a JDK 17+ and the Android SDK with
platform 37.2; Android Studio's bundled JBR works as `JAVA_HOME`):

```bash
cd frontend/client-android
./gradlew lint testDebugUnitTest assembleDebug
./gradlew assembleRelease -Poc.unsignedRelease=true   # without a key; signed: see its README
```

Vue admin console (`frontend/admin-web`, Node 24):

```bash
cd frontend/admin-web
npm ci && npm run check:api && npm run typecheck && npm test && npm run build
```

`check:api` compares the committed `src/api/schema.d.ts` with `backend/openapi/admin.json`;
after an admin API change run `npm run gen:api`. Vitest covers the HTTP refresh-once rule, the
session store (token placement, shared refresh, revocation) and the WS client.

The API models are generated from `backend/openapi/v2.json` at build time, so a contract
change shows up as a compile error or a failing model test. Emulator checks use an API 30
image (Android 11, like the MT67). Small_Phone (360×640 dp) is taller than the scanner: check
layouts also on a short AVD, 480×854 at 240 dpi with `hw.mainKeys=no` (320×569 dp with the
3-button bar), which reproduced the device-day cut of the Home menu (V2_DEVICE_DAY_TODO
findings).

## Test conventions

- Name tests after observable behavior, not implementation methods.
- Replace PostgreSQL, Redis, Shopee, and WebSocket boundaries with fakes in unit
  tests; never call live Shopee endpoints.
- Add a regression test with every bug fix.
- Assert status and stable response shape at router boundaries.
- Never place real credentials, order numbers, labels, or customer data in fixtures.

Ruff currently enforces syntax/name correctness and deterministic formatting.
Modern typing/import rules are intentionally not enabled until the inherited
cleanup can be reviewed as a separate mechanical change.

## Release gate

Before release, run Python compilation, Ruff, backend tests with coverage, both
Flutter analyzers/tests, Compose validation, migrations against a disposable
PostgreSQL database, and a manual login/sync/claim/pick/scan/close smoke flow.

## Synthetic data

Tests and local development use invented data only (delta A-10: Shopee ToS and DPP). The
tracked seed `backend/scripts/seed_dev/` (see `docs/OPERATIONS.md`) is covered by
`tests/integration/test_seed_dev_pg.py`, so it stays in step with the schema. Never copy
production rows into fixtures.

## Continuous integration

`.github/workflows/ci.yml` runs on pull requests and pushes to `dev` and `master`, and by hand
(`workflow_dispatch`). On a pull request, `changes` runs only the jobs whose files changed;
pushes and manual runs run every job. Hardened in step 14 (IMPLEMENTATION_PLAN; T14.2–T14.5
add security scans, `ty`, the format check, console lint and a manual integration job).

| Job | What it checks |
|---|---|
| `changes` | Path filter (PRs only): `backend` (`backend/**`, `tools/warehouse-layout/**`), `android` (`frontend/client-android/**`, `backend/openapi/**`), `admin-web` (`frontend/admin-web/**`, `backend/openapi/**`); a change under `.github/workflows/` runs them all |
| `workflow-lint` | `actionlint` on `.github/workflows/` (locally: `podman run --rm -v "$PWD:/repo:ro,Z" -w /repo docker.io/rhysd/actionlint:1.7.12`) |
| `backend` | `uv sync --locked` (fails when `uv.lock` is out of date with `pyproject.toml`), Ruff, the full pytest suite (unit + contract v1 + PostgreSQL integration) |
| `migrations` | `backend/scripts/ci_migration_gate.sh`: empty → head, and previous `v*` tag → head |
| `android (client-android)` | Gradle `lint`, unit tests, debug build, unsigned release build |
| `admin-web (Vue console)` | API types in sync with `admin.json`, `vue-tsc`, Vitest, Vite build |
| `flutter (client/admin)` | `flutter analyze` and `flutter test` (with `.env` copied from `.env.example`). Frozen v1 apps: not path-filtered, **not part of `ci-ok`** (CI_HARDENING_DELTA CQ4) |
| `ci-ok` | Passes when every job above except `flutter` passed or was skipped by the filter, and `changes` itself passed. The one check to require (CQ5) |

Run the migration gate locally against a disposable database:

```bash
TEST_DATABASE_URL=postgresql+psycopg://postgres:test@127.0.0.1:55432/bakingholic_test \
  backend/scripts/ci_migration_gate.sh          # PREV_TAG=<ref> to test another base
```

Making `ci-ok` the required check and protecting `dev`/`master` are GitHub repository settings
(maintainer task; guide: T14.6). Actions are pinned to commit SHAs with the version in a
trailing comment; update both together.
