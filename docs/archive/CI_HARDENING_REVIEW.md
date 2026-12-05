# Review: CI hardening spec against the code

> **Archived 2026-12-05**: step 14 (CI hardening) is closed ([CI_HARDENING_DELTA](CI_HARDENING_DELTA.md)
> round 2). A historical record, not maintained: what CI does now is in
> [TESTING.md](../TESTING.md) "Continuous integration", and the follow-ups are in
> [TODO.md](../../TODO.md).

Reviews [CI_HARDENING_SPEC.md](CI_HARDENING_SPEC.md) (the maintainer's spec, 2026-12-05),
checked against `dev` at **4ecf0dd** (v0.8.0 release prep). Every claim below was checked in the
code or by running the tool locally on 2026-12-05. Where the spec and the repo differ, the repo
wins (spec §2.1). Precedence once decided: delta > plan > this review > spec.

Status: **reviewed; questions decided** in [CI_HARDENING_DELTA.md](CI_HARDENING_DELTA.md) round 1
(2026-12-05). Implementation later (TODO.md §5). No code changes in this review.

## 0. Maintainer decisions already given (2026-12-05)

| # | Decision | Effect on the spec |
|---|---|---|
| CD1 | The backend type checker is **`ty`**, not pyright. | WS3 uses `ty check`; no `[tool.pyright]`. |
| CD2 | **Flutter CI is out of scope at every stage.** | WS4 Flutter formatting dropped; no `pub` in Dependabot; the `flutter` job is left as it is (see CQ4). The Flutter apps retire with v1 at v3. |

## 1. System map (what CI is today)

`.github/workflows/ci.yml`: on PRs and pushes to `dev`/`master` plus `workflow_dispatch`;
`concurrency: ci-${{ github.ref }}`, `cancel-in-progress: true`; top-level `permissions:
contents: read`. The spec's §1 job table is **correct**. Details the spec doesn't mention:

- `backend` runs **all** PostgreSQL integration tests (`backend/tests/integration/`, marker
  `integration` = "requires PostgreSQL and Redis") because it sets `TEST_DATABASE_URL`. They are
  part of the default `pytest` run, not excluded.
- `android` generates its Kotlin API types from **`backend/openapi/v2.json`**
  (`frontend/client-android/app/build.gradle.kts:22`, openapi-generator), the same way
  `admin-web` uses `admin.json`.
- Header references: `docs/archive/BRANCH_SPLIT_REVIEW.md` §4.1, `IMPLEMENTATION_PLAN` T3.3,
  T6.10, T7.1, and `V2_SPEC §12.7` (now `docs/archive/V2_SPEC.md`).
- 12 `uses:` lines, all on moving major tags (`@v4`, `@v5`, `@v3`, `@v2`), none SHA-pinned. No
  `timeout-minutes` anywhere.
- None of these exist yet: `.github/dependabot.yml`, `.gitleaks.toml`, `.gitleaksignore`,
  `.semgrepignore`, `.git-blame-ignore-revs`, ESLint or Prettier config in `frontend/admin-web`.
- The repository is **public** (`gh repo view`), which matters for WS1.5 and for the secret scan.

## 2. Findings per workstream

### WS7 Pipeline hygiene: valid, with three corrections

- Concurrency, timeouts, SHA pinning, `actionlint`/`zizmor`: as the spec says.
- **Path filter for `android` must include `backend/openapi/**`** (it builds from `v2.json`),
  like `admin-web` does. The spec lists it only for admin-web.
- **`migrations`** filters on `backend/**` (the spec doesn't name its filter).
- **`ci-ok` must also need `changes`.** If `changes` fails, every filtered job is skipped, and
  "skipped counts as a pass" would let `ci-ok` pass. With `changes` in `needs`, its failure
  fails `ci-ok`.
- On `push`/`workflow_dispatch` "every output true" is simplest as
  `if: github.event_name != 'pull_request' || needs.changes.outputs.<x> == 'true'` on each job,
  instead of forcing the filter outputs.
- `flutter`: see CQ4.

### WS1 Security: valid; the dependency audit fails today

Ran locally on 2026-12-05:

- **gitleaks** (v8.30.0, full history, 282 commits, `--redact`): **13 findings, all
  `generic-api-key` in `docs/external/tiktok-shop/*.md`** (copied TikTok Shop API docs:
  `x-tts-access-token`, `access_token`, `refresh_token`, `auth_code`, `next_page_token` in request
  and response examples, e.g. a `TTP_…` token). They look like the vendor's documentation
  examples, not ours. **No finding outside `docs/external/`** (gitleaks' default rules found no
  `.env` value, keystore or Shopee key in the history). Recommendation: allowlist the path `docs/external/` in
  `.gitleaks.toml` (future vendor doc copies match the same way) instead of 13 fingerprints in
  `.gitleaksignore`. The maintainer confirms the examples are TikTok's (CQ2).
- **pip-audit, the command in the spec fails.** `uvx pip-audit -r req.txt` lets pip resolve the
  pinned list on uvx's newest Python (3.15 here), and `psycopg-binary==3.3.4` has no wheel for
  it. The `uv export` list is fully pinned, so run it with **`--disable-pip --no-deps`** (or
  `uvx --python 3.14`). Then it reports **46 advisories in 6 runtime packages, all with fixed
  versions**:

  | Package | Locked | Advisories | Fixed in |
  |---|---|---|---|
  | aiohttp | 3.14.1 | 23 | 3.14.4 |
  | pyjwt | 2.13.0 | 15 | 2.15.0 |
  | anyio | 4.14.1 | 3 | 4.14.2 |
  | brotli | 1.2.0 | 2 | 1.2.1 |
  | cryptography | 49.0.0 | 2 | 50.0.0 (major) |
  | multidict | 6.7.1 | 1 | 6.9.1 |

  v0.8.0 ships these. Under spec rule §2.3 the check can't go in green without an `uv lock
  --upgrade-package …` PR first, separate from WS1 (CQ1). pyjwt signs and checks our access
  tokens; aiohttp is the Shopee client. Which advisories actually reach our code paths was not
  analysed here.
- **npm audit** (`--omit=dev --audit-level=high`, admin-web): **0 vulnerabilities**.
- **Semgrep** `p/default`: not run in this review; its baseline is an implementation-time count.
  `.semgrepignore` candidates: `frontend/admin-web/src/api/schema.d.ts` (generated),
  `backend/openapi/`, `docs/external/`, `node_modules/`, `**/build/`, lockfiles.
- **Dependency review**: the repo is public, so the action works without a paid plan; the
  dependency graph may still have to be switched on (maintainer action, check in Settings).
- **Dependabot**: use the **`uv`** ecosystem for `/backend` (Dependabot reads `uv.lock`
  natively), `npm` for `/frontend/admin-web`, `gradle` for `/frontend/client-android`,
  `github-actions`. **No `pub`** (CD2). Optional: `docker` for the pinned base images in
  `backend/Dockerfile*` and `frontend/admin/Dockerfile`.

### WS2 Model/migration drift: **already enforced, skip**

`backend/tests/integration/test_migrations_pg.py::test_models_match_migrated_schema` migrates an
empty PostgreSQL database to head and asserts that `alembic.autogenerate.compare_metadata`
(with `include_schemas=True`) finds nothing, apart from the `alembic` schema's own table. It
runs in the `backend` job on every PR. A model column without a migration fails **`backend`**,
not `migrations`; the acceptance checklist item should say so. Adding `alembic check` to
`migrations` would repeat the same check. `alembic/env.py` reads the URL from `-x url=` or
`DATABASE_URL` (via `get_config_value`), and Alembic is 1.18.5, so `alembic check` would work if
the maintainer still wants it (CQ3).

### WS3 Backend type checking and formatting: `ty` (CD1); formatting is already clean

- `ty>=0.0.61` is **already a dev dependency** (locked 0.0.61) with `[tool.ty.src] include =
  ["src"]` in `backend/pyproject.toml`. It runs in neither CI nor `docs/TESTING.md`.
- `uv run ty check` today: **55 diagnostics, all errors**, by rule: `invalid-argument-type` 38,
  `unresolved-attribute` 5, `invalid-assignment` 3, `unsupported-operator` 2,
  `invalid-type-form` 2, `invalid-return-type` 2, and one each of `no-matching-overload`,
  `invalid-parameter-default`, `invalid-await`. Mostly mechanical:
  - 9: `responses={…}` dicts inferred as `dict[int, dict[str, str]]` on route decorators
    (`routers/admin.py`, `admin_tasks.py`, `v2/login_requests.py`, `v2/tasks.py`): one shared
    annotated constant.
  - ~15: a plain `str` passed where a Pydantic model field is a `Literal[...]`
    (`device_assignment_service`, `device_command_service`, `task_service`, `routers/admin.py`).
  - ~12: `X | None` not narrowed (`timezone.py`, `order_payload.py`, `queries/tasks.py`,
    `queries/users.py`, `shopee_service.py`, `connection_manager.py`).
  - redis-py stubs (`redis_service.py`: `int` not awaitable, return types) and SQLAlchemy
    `Result.rowcount`: candidates for `# ty: ignore[<rule>]` with a `TODO(ci-hardening)` reason.
  Recommendation: fix them all in one PR (the spec's "under ~50, fix" is about here), without
  behaviour changes; ty has no baseline file like pyright's `--writebaseline`, so the fallback is
  per-line `# ty: ignore[...]`.
- `ty` is pre-1.0: a new version can bring new diagnostics. Keep it exactly locked (it is, via
  `uv.lock`) and give Dependabot its own group for `ty`, so a bump that adds diagnostics is its
  own PR.
- **`ruff format --check src tests alembic scripts` already passes** (205 files). No formatting
  commit and no `.git-blame-ignore-revs` needed; just add the step.
- Ruff's lint selection is narrow (`E9`, `F63`, `F7`, `F82`). Widening it is not in the spec;
  backlog if wanted.

### WS5 OpenAPI drift: **already enforced, skip**

`backend/tests/test_openapi_exports.py::test_exports_match_the_app` renders both `admin.json`
and `v2.json` from `app.openapi()` and fails with the regenerate command
(`PYTHONPATH=. uv run python tests/test_openapi_exports.py --write`). It runs in `backend`.
Together with `check:api` (admin-web) and the Android build's generation from `v2.json`, a route
change without regenerated files already fails CI. The spec allows the skip ("If something
already enforces this…").

### WS4 admin-web lint: valid; Flutter part dropped (CD2)

No ESLint or Prettier in `frontend/admin-web` (scripts: `dev`, `build`, `typecheck`, `test`,
`gen:api`, `check:api`). Adding an ESLint flat config (`@eslint/js`, `typescript-eslint`,
`eslint-plugin-vue`) adds dev dependencies only; ignore `src/api/schema.d.ts` and `dist/`. No
Prettier (not used today). Lint count: an implementation-time number.

### WS6 Manual integration job: valid, with two collisions

- **Marker collision:** `integration` already means the PostgreSQL tests, and they run by
  default. Use a new marker, e.g. `smoke`, registered in `pyproject.toml` and excluded with
  `-m "not smoke"` in the default run.
- **No `/health` endpoint.** Use `GET /meta` (root) or `GET /v2/meta` (ungated in
  `routers/v2/__init__.py`).
- `backend/compose.yaml` needs Docker secret files (database URL, admin credentials, Shopee
  partner keys, tokens…) and builds the console image. Service containers plus `uv run uvicorn`
  are simpler for CI than compose. Make sure the job has no Shopee credentials, so no sync
  reaches Shopee.
- The console at `/console/` is served by **nginx in the admin image** (`frontend/admin/Dockerfile`
  with the `admin-web` build context), not by the backend: the Playwright follow-up targets that
  container.

## 3. Order of PRs (adjusted)

0. **Dependency lock bump** (CQ1): the six packages above; full test run. Also a patch release.
1. WS7 hygiene + `ci-ok` + `actionlint`.
2. WS1 security (gitleaks with the `docs/external/` allowlist, Semgrep, pip-audit with
   `--disable-pip --no-deps`, npm audit, dependency review, Dependabot without `pub`).
3. WS3 `ty` (55 fixes) + `ruff format --check`.
4. WS4 admin-web ESLint.
5. WS6 integration (`smoke` marker).

WS2 and WS5 are skipped as already enforced. Docs in the same PRs: `docs/TESTING.md` (CI job
table, `ty check`, `ruff format`), `docs/RELEASE.md` §2 (CI list; `ci-ok`), and a new
`IMPLEMENTATION_PLAN.md` step (14 or later, after T3.3 and T6.10) once planned.

## 4. Questions

| # | Question | Recommendation | When needed |
|---|---|---|---|
| CQ1 | Bump the six vulnerable packages now, as a patch release (v0.8.1), before the CI work? | **Yes, now**, as its own small PR off `dev`: `uv lock --upgrade-package aiohttp --upgrade-package pyjwt …`, full test run including PostgreSQL. cryptography 49 → 50 is a major bump: read its changelog, or hold it at 49 with an `--ignore-vuln` and a revisit date if it breaks something. | Before the next deploy |
| CQ2 | Are the 13 gitleaks hits in `docs/external/tiktok-shop/` TikTok's own documentation examples? | Yes (they read like it); allowlist `docs/external/` in `.gitleaks.toml`. If any is a token from your own app, rotate it. | WS1 |
| CQ3 | Skip WS2 (the drift test exists) or also add `alembic check` to `migrations`? | Skip; fix the acceptance item to say "fails `backend`". | WS2 |
| CQ4 | Flutter job under WS7: leave it fully as is, or give it a timeout and a path filter, and keep it out of `ci-ok`? | Leave it as is and **keep it out of `ci-ok`**: it keeps running, but no Flutter result blocks a merge. Remove it with v1 at v3. | WS7 |
| CQ5 | Should `ci-ok` become the only required check? | Yes (spec), after WS7 is merged and green on `dev` (maintainer action, repository settings). | After WS7 |
