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

- **Contract v2** (`/v2`, the operator app; only grows, KNOWN_LIMITATIONS #8):
  `tests/test_client_contract_v2.py`, snapshot `tests/contracts/client_v2.json`, plus
  `tests/test_ws_contract_v2.py`. A non-additive change fails until the snapshot is regenerated,
  and the snapshot must list exactly `CLIENT_V2_OPERATIONS`; never regenerate it to make a
  breaking change pass without an app plan. It uses `tests/contract_harness.py`.
- **Root routes** (the console, P-299): `tests/test_v2_routes.py` pins them and checks that the
  removed contract v1 routes answer 404; `tests/test_ws_console.py` guards `/ws`. (Contract v1
  and its tests were removed in 2.0.0, T21.1.)
- **OpenAPI exports** `backend/openapi/v2.json` and `backend/openapi/admin.json` are the sources
  for the generated Kotlin and TypeScript types. `tests/test_openapi_exports.py` fails when they
  differ from `app.openapi()`.

Regenerate after a deliberate change (from `backend/`):

```bash
PYTHONPATH=. uv run python tests/test_client_contract_v2.py --write
PYTHONPATH=. uv run python tests/test_openapi_exports.py --write
```

### Labels

`tests/test_labels.py` covers the label core (T22.1): configuration checks, values and code
payloads, text fitting, rows, and the three renderers. Golden SVG and ZPL files per shipped
layout are in `tests/labels_golden/`; after a deliberate layout or renderer change regenerate
them and **look at the SVGs** before committing:

```bash
PYTHONPATH=. uv run python tests/test_labels.py --write
```

`tests/test_label_print.py` covers the print path with `lp` faked. To try printing without a
printer, run the server with `LABEL_PRINT=dry_run`: each job lands in `LABEL_DRY_RUN_DIR`.

### Sister services (unified login, step 24)

- `tests/test_service_keys.py`: key format, hashing, the one-401 rule, the per-address lockout,
  Redis down (fails closed), the CLI. `tests/integration/test_service_keys_pg.py`: the table,
  `last_used_at` throttling, audit rows.
- `tests/test_handoff.py`: `GET`/`POST /auth/handoff` (roles, URL check, 60 s codes stored by
  hash, rate limit, Redis down).
- `tests/test_internal_app.py`: redeem and introspect through the internal app, every
  `invalid_code` and `active: false` case, the main app without `/internal/*`, and a subprocess
  check that importing the internal app builds no singleton and its lifespan starts no task.
  `tests/integration/test_handoff_pg.py`: the read-only session check (no `last_seen_at` write,
  expired and revoked sessions, removed users).
- `tests/test_compose_overrides.py`: `oc-internal` only on `default` and `sister-internal`, no
  port, only the `database_url` and `redis_url` secrets; `server` never on `sister-internal`.

To try the internal app by hand: run it beside a test database and a Redis with a password
(`uvicorn src.internal_app:app --port 8001` with `APP_ENV=production`, `DATABASE_URL`,
`REDIS_URL`), create a key with `scripts.create_service_key`, issue a code with
`handoff_service.issue`, and call `/internal/auth/handoff/redeem` and `/internal/auth/introspect`.
Inside a container, a `localhost` database or Redis address is rewritten to `DB_HOST` /
`REDIS_HOST` (`config.get_config_value`); set both when the container uses the host network.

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
- Operational scripts that write are tested here against a faked Shopee: for example
  `test_reconcile_packages_pg.py` (`scripts.reconcile_packages`: selection, dry run, failed
  chunk, supersede and counts) and `test_sync_pg.py` (the package reconcile and the advisory
  lock that makes concurrent writers take turns).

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
uv run ruff check src tests alembic scripts
uv run ruff format --check src tests alembic scripts
uv run ty check                 # type check of src/ (T14.3)
uv run python -m pytest
```

The smoke tests (`tests/smoke/`, marker `smoke`) are deselected by default. They need a running
backend: `alembic upgrade head` (it creates the schemas), start
Uvicorn with `SHOPEE_AUTO_SYNC_SECONDS=0` and `ADMIN_USERNAME`/`ADMIN_PASSWORD`, then:

```bash
SMOKE_BASE_URL=http://127.0.0.1:8000 SMOKE_ADMIN_USERNAME=<admin> SMOKE_ADMIN_PASSWORD=<password> \
  uv run python -m pytest -m smoke --no-cov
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

Android operator app v2 (`frontend/client-android`, needs a JDK 17+ and the Android SDK with
platform 37.2; Android Studio's bundled JBR works as `JAVA_HOME`):

```bash
cd frontend/client-android
./gradlew lint testDebugUnitTest assembleDebug
./gradlew assembleRelease -Poc.unsignedRelease=true   # without a key; signed: see its README
```

**Compose UI tests** run with the unit tests (`testDebugUnitTest`) on Robolectric, so they need
no emulator: `createAndroidComposeRule<ComponentActivity>()`, `@RunWith(RobolectricTestRunner)`
and `@Config(sdk = [30], application = android.app.Application::class)` (API 30 like the MT67;
a plain `Application`, because the app's own starts the updater through WorkManager). Example:
`ui/ops/TrayPanelTest.kt`. A screen still gets its check on the MT67 AVD.

The camera decoder (zxing-cpp) is native, so its image test is an **instrumented** test
(step 23, T23.2): `DecoderImagesTest` reads every image in `app/src/androidTest/assets/labels`
and expects exactly the codes listed in its `expected.tsv`. The set is synthetic for now
(made-up values, `app/src/androidTest/make_labels.py`). It stays that way: photos of real labels
are checked locally and never committed (CAMERA_SCAN_DELTA round 5).
Run it on **your own** emulator only: `connectedDebugAndroidTest` installs on, and uninstalls
from, every connected device, so name one:

```bash
ANDROID_SERIAL=emulator-5560 ./gradlew connectedDebugAndroidTest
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
image (Android 11, like the MT67).

**Target device: the Newland MT67** (recorded on device day 2, 2026-12-06):

| Property | Value |
|---|---|
| Model (`ro.product.model`) | `NLS-MT67` |
| Build (`ro.build.display.id`) | `MT67-GL_V3.02.013_111012` |
| Android | 11 (API 30), Play services present |
| Screen (`wm size`, `wm density`) | 480×800 px at 240 dpi (hdpi) = 320×533 dp, before the status bar and the 3-button bar |
| Input | hardware scanner as a keyboard wedge; no soft keyboard while scanning |

Every Android screen is checked at this size before it is done: an AVD with 480×800 at 240 dpi
and `hw.mainKeys=no`, on the API 30 image. Small_Phone (360×640 dp) and the older 480×854
short AVD are both taller than the scanner, so a screen that fits there can still be cut on the
MT67 (device day 1 finding 3, archive/V2_DEVICE_DAY_TODO). Record new device facts here when the
fleet changes.

**Operations phone: the itel A6611L** (Android 15; camera scanning, step 23). The
**`oc_phone`** AVD has its screen (CAMERA_SCAN_DELTA round 4): 720×1612 at 320 dpi (360×806 dp), `hw.mainKeys=no`, no hardware
keyboard, the back camera as the emulator's virtual scene (`hw.camera.back=virtualscene`), on
the API 30 image (the phone runs Android 15: its device day covers what the API level changes).
Start it with labels on the virtual scene's posters, for example
`emulator -avd oc_phone -port 5560 -virtualscene-poster wall=<label.png> -virtualscene-poster table=<label.png>`
(the synthetic labels are in `app/src/androidTest/assets/labels`). **The AVD shows the camera but
can't test reading:** its virtual camera stamps every frame with the same timestamp, and CameraX's
keep-only-latest analysis drops a frame that isn't newer, so the decoder gets only the first
frame (`dumpsys media.camera` shows frames produced, all with one timestamp). The strip, the
sheet, the permission flow, the idle pause and the keyboard fold can be checked there; reading
codes is checked on the phone. Switch the debug app to the camera in its hidden settings,
*Scanner* → *Input: Kamera*, or from the console's device settings. The API 30 image resizes
the window for the keyboard; Android 15's edge-to-edge window doesn't, and
`CameraScreensTest` covers that with an IME inset (the app frame keeps a bottom button above it).
For the scanning screens, run a local backend on a throwaway seeded database (`seed_dev`, plus
`--scenario picking`; tasks from `POST /admin/tasks/pick` and `/count`) and build the debug app
with `-Poc.defaultServer=http://10.0.2.2:8000`. Check every camera screen on both AVDs, the MT67
one on the scanner input.

## Test conventions

- Name tests after observable behavior, not implementation methods.
- Replace PostgreSQL, Redis, Shopee, and WebSocket boundaries with fakes in unit
  tests; never call live Shopee endpoints.
- Add a regression test with every bug fix.
- Assert status and stable response shape at router boundaries.
- Never place real credentials, order numbers, labels, or customer data in fixtures.
- Patch a name where the code under test looks it up (the module that calls it), not a
  package re-export (`docs/CODE_RULES.md` §1).
- `tests/test_layering.py` reads the source and fails on an import against the backend's
  layers (`docs/CODE_RULES.md` §1); `tests/test_event_loop.py` fails on blocking work in
  `async def`.

Ruff currently enforces syntax/name correctness and deterministic formatting.
Modern typing/import rules are intentionally not enabled until the inherited
cleanup can be reviewed as a separate mechanical change.

`ty` ([CI_HARDENING_DELTA](archive/CI_HARDENING_DELTA.md) CD1; `[tool.ty.src] include = ["src"]`) type-checks `src/`. Fix a
finding where the fix is type-only or clearly behaviour-neutral. Where ty can't see an
invariant (a CHECK constraint behind a `Literal`, a query that excludes NULLs, redis-py's
stubs), suppress that one line with `# ty: ignore[<rule>]` followed by the reason. mypy-style
`# type: ignore[...]` codes are not honoured by ty. `ty` 1.x (from 1.2.0, 2026-12-19) still adds
diagnostics in new releases, which is why Dependabot proposes it in a PR of its own.

## Release gate

Before release, run Python compilation, Ruff, backend tests with coverage, the console and
Android checks, Compose validation, migrations against a disposable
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
| `versions` | `.github/scripts/check_versions.py` (standard library; run it locally the same way): the backend, console or Android app whose shipped files changed since the highest `v*` tag needs a higher version than at that tag (Android: versionCode + 1 and a new versionName). Compares trees, since the tags sit on `master`. Not path-filtered |
| `backend` | `uv sync --locked` (fails when `uv.lock` is out of date with `pyproject.toml`), Ruff lint and `ruff format --check`, `ty check`, the full pytest suite (unit + contract v1 + PostgreSQL integration) |
| `migrations` | `backend/scripts/ci_migration_gate.sh`: empty → head, and previous `v*` tag → head |
| `android (client-android)` | Gradle `lint`, unit tests, debug build, unsigned release build |
| `admin-web (Vue console)` | ESLint (`npm run lint`), API types in sync with `admin.json`, `vue-tsc`, Vitest, Vite build |
| `security (gitleaks)` | Secret scan, redacted: a PR's own commits; pushes and manual runs the full history. Config `.gitleaks.toml` (default rules; `docs/external/` allowlisted: vendor doc examples) |
| `security (semgrep)` | SAST, `p/default`. Ignored paths in `.semgrepignore` (generated code, tests, archive, vendor docs). A false positive gets an inline `nosemgrep: <rule-id>` comment with the reason; in HTML/XML/Vue templates the comment must start with `nosemgrep`. Markdown in `docs/` is scanned too: a literal WebSocket URL scheme without TLS (`ws` followed by `://`) fails `detect-insecure-websocket`, so write it as "`http` → `ws`" |
| `security (pip-audit)` | Backend runtime dependencies from `uv.lock` (`uv export`, then `pip-audit --disable-pip --no-deps`) |
| `security (npm audit)` | Console runtime dependencies, fails on high or critical |
| `security (dependency review)` | PRs only: dependencies the PR adds or changes, fails on high (needs the dependency graph, on since 2026-12-05) |
| `integration (API smoke)` | **Manual only:** *Run workflow* on the Actions tab, or the label `run-integration` on a PR. PostgreSQL + Redis services, migrations, Uvicorn from the checkout (random admin password per run, auto-sync off, no Shopee credentials), then `pytest -m smoke` (`backend/tests/smoke/`): `/meta`, `/v2/meta`, 401 without a token and with a wrong password, one admin read per console area. Not part of `ci-ok` |
| `ci-ok` | Passes when every job above except `integration` passed or was skipped (path filter, or dependency review outside PRs), and `changes` itself passed. The one check to require (CQ5) |

Run the migration gate locally against a disposable database:

```bash
TEST_DATABASE_URL=postgresql+psycopg://postgres:test@127.0.0.1:55432/bakingholic_test \
  backend/scripts/ci_migration_gate.sh          # PREV_TAG=<ref> to test another base
```

The security jobs are never path-filtered, so a newly published advisory in a locked package
fails every PR until the package is updated (Dependabot, `.github/dependabot.yml`, opens weekly
update PRs to `dev`: Actions, uv, npm, Gradle; no pub). The scans locally:

```bash
podman run --rm -v "$PWD/.git:/repo/.git:ro,Z" -v "$PWD/.gitleaks.toml:/cfg/g.toml:ro,Z" \
  docker.io/zricethezav/gitleaks:v8.30.1 git /repo --config /cfg/g.toml --redact --log-opts=--all
podman run --rm -v "$PWD:/src:Z" -w /src docker.io/semgrep/semgrep:1.188.0 \
  semgrep scan --config p/default --error --metrics=off
(cd backend && uv export --locked --no-dev --no-hashes --no-emit-project \
  --format requirements-txt -o /tmp/req.txt && uvx pip-audit@2.10.1 -r /tmp/req.txt --disable-pip --no-deps)
```

(From the main checkout: in a `git worktree`, `.git` is a file and gitleaks needs the main
checkout's `.git` directory.) If the Semgrep run stops with "failed to change selinux label" (a
file under `backend/data/` owned by another user), scan a copy of the changed files instead:
copy them into an empty directory and mount that. Actions are pinned to commit SHAs with the version in a trailing
comment; update both together (Dependabot does).

### Repository settings (maintainer; T14.6)

GitHub settings are the maintainer's (CQ5). **Applied 2026-12-05:** the ruleset **"Protect dev
and master"** (targets `dev` and `master`: no deletion, no force push, PR required) requires
only `ci-ok`; the dependency graph and Dependabot alerts are on. The steps below are kept for
the record, and for redoing them. Before, the ruleset required four checks:
`backend (lint, unit, contract, PostgreSQL)`, `migration gate (previous release -> head)`,
`flutter (admin)`, `flutter (client)`. Replacing them with `ci-ok` alone:

1. GitHub → the repository → **Settings** → **Rules** → **Rulesets** → **Protect dev and
   master**.
2. Under **Require status checks to pass**, click **Add checks**, type `ci-ok` and pick the
   one from **GitHub Actions** (it appears once it has run, as it has since T14.1).
3. Remove the four old checks with their **×**: `backend (…)`, `migration gate (…)`,
   `flutter (admin)`, `flutter (client)`. Leave **Require branches to be up to date** off, as
   today.
4. **Save changes**.
5. Check: open any PR (or the next one). Its checks list shows `ci-ok` as **Required**, and no
   other check is marked required.

The same from the command line (does steps 1–4; needs `jq`):

```bash
gh api repos/chsrisi/order-checker/rulesets/27740283 \
  | jq '{name, target, enforcement, conditions, bypass_actors,
         rules: [.rules[] | if .type == "required_status_checks"
           then .parameters.required_status_checks = [{"context": "ci-ok", "integration_id": 15368}]
           else . end]}' > /tmp/ruleset.json
gh api -X PUT repos/chsrisi/order-checker/rulesets/27740283 --input /tmp/ruleset.json
```

(`15368` is the GitHub Actions app, as on the current checks.) Why only `ci-ok`: with the path
filter, a job a PR doesn't need is skipped. `ci-ok` knows which skips are fine, and a new job
only has to be added to its `needs` instead of to the ruleset. (The Flutter jobs, which never
blocked merges (CQ4), were removed with the Flutter apps in 2.0.0.)

For the security jobs (T14.2), **Settings** → **Advanced Security** (or **Code security**):

1. Turn on the **Dependency graph**. Without it the API answers 404 and `security (dependency
   review)` gets 403 (it ran with `continue-on-error` until then; removed in T14.3).
2. Turn on **Dependabot alerts** (they need the dependency graph).
3. **Dependabot security updates** may stay off: the weekly version updates and the
   `pip-audit`/`npm audit` jobs cover it.

Secret scanning and push protection are already on.
