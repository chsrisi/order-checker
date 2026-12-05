# Spec: CI hardening (static analysis, security, drift checks)

> **Archived 2026-12-05**: step 14 (CI hardening) is closed ([CI_HARDENING_DELTA](CI_HARDENING_DELTA.md)
> round 2). A historical record, not maintained: what CI does now is in
> [TESTING.md](../TESTING.md) "Continuous integration", and the follow-ups are in
> [TODO.md](../../TODO.md).

Status: ready for implementation
Scope: `.github/workflows/` and the lint/type-check configs needed for each component. **CI only, no CD.** Do not add any deploy, publish, image push or release steps.

## 1. Context

The current workflow is `.github/workflows/ci.yml`. It runs on PRs and pushes to `dev`/`master`, plus `workflow_dispatch`. It has five jobs:

| Job | What it runs today |
|---|---|
| `backend` | `uv sync --locked`, `ruff check`, `pytest` (PostgreSQL 18 + Redis 8 services) |
| `migrations` | `backend/scripts/ci_migration_gate.sh` (previous release → head) |
| `android` | `gradlew lint testDebugUnitTest assembleDebug assembleRelease` (unsigned) |
| `admin-web` | `npm ci`, `check:api`, `typecheck`, `npm test`, `vite build` |
| `flutter` | matrix `client`/`admin`: `flutter analyze`, `flutter test` |

Gaps this spec closes:
- no secret scanning, SAST or dependency audit
- no check that the SQLAlchemy models match the Alembic migrations
- no type checking for the backend
- no format checks
- no lint for admin-web
- no check that `backend/openapi/admin.json` matches the backend
- no integration job
- several pipeline hygiene problems (listed in WS7)

## 2. Ground rules for the implementer

1. **Inspect before writing.** Each workstream starts with a "Discover" list. Read those files first. Where this spec guesses wrong about the repo, follow the repo and note the difference in the PR description.
2. **One PR per workstream**, in the order of section 4. Each PR must pass CI on its own branch.
3. **A new check goes in green.** If a new tool reports existing violations, do one of these:
   - fix them, if the fix is mechanical and safe (formatting, unused imports, obvious types);
   - otherwise record a baseline or suppressions (see each workstream), with a `TODO(ci-hardening)` comment and a count in the PR description.
   Do not disable a rule globally just to get to green.
4. **Pin versions.** Pin third-party actions to a full commit SHA, with the version in a trailing comment (`uses: foo/bar@<sha> # v4.2.1`). Pin Docker tool images to a version tag, never `latest`. Use the newest stable release available at implementation time.
5. **Don't touch repository settings.** Branch protection and required checks are a maintainer task. Where a change needs a settings update, list it under "Maintainer actions" in the PR description.
6. Every new job has `timeout-minutes` and runs with `permissions: contents: read` unless it needs more, in which case it states why in a comment.
7. Keep the existing header comments and references (`IMPLEMENTATION_PLAN`, `V2_SPEC`) and match their style for new jobs. If `IMPLEMENTATION_PLAN` tracks CI tasks, add entries for these workstreams.

## 3. Workstreams

### WS1: Security job (secrets, SAST, dependency audit)

**Discover:** existing `.gitleaks.toml`, `.semgrepignore` and Dependabot config (`.github/dependabot.yml`); generated code paths (OpenAPI TS types in admin-web, Flutter generated files, Android `build/`).

**Add** a `security` job with four independent steps. Each step must run even if an earlier one fails (`if: always()` on steps after the first, or split them into separate jobs; separate jobs are preferred if it keeps logs clearer).

1. **gitleaks, secret scanning**
   - Run it via the `zricethezav/gitleaks:<pinned>` Docker image, not `gitleaks-action` (that action needs a license for organization-owned repos).
   - Checkout with `fetch-depth: 0`.
   - On `pull_request`, scan only the PR's commits: `--log-opts="origin/${{ github.base_ref }}..HEAD"`. On `push`/`workflow_dispatch`, scan the full history.
   - Use `--redact` so secrets never appear in logs.
   - One-time task in this PR: run a full-history scan locally. For each finding, either (a) list it in the PR description as **"needs rotation"** (maintainer action; don't rotate it yourself), or (b) if it's a false positive (test fixture, `.env.example` placeholder), add its fingerprint to `.gitleaksignore` with a comment.
2. **Semgrep, SAST**
   - Image `semgrep/semgrep:<pinned>`, command `semgrep scan --config p/default --error --metrics=off`.
   - Add a `.semgrepignore` for generated code, build output, `node_modules`, lockfiles and test fixtures.
   - Existing findings: fix the real ones. Suppress false positives inline (`# nosemgrep: <rule-id>` plus a reason). Don't drop whole rulesets.
3. **pip-audit, backend dependencies**
   ```sh
   uv export --locked --no-dev --no-hashes --no-emit-project --format requirements-txt -o /tmp/req.txt
   uvx pip-audit -r /tmp/req.txt
   ```
   - If a vulnerability has no fixed version, add an `--ignore-vuln <ID>` with a comment saying why and when to revisit.
4. **npm audit, admin-web**
   - `npm audit --omit=dev --audit-level=high` in `frontend/admin-web`.
5. **Dependency review on PRs**
   - Add `actions/dependency-review-action` in a separate job, `if: github.event_name == 'pull_request'`, with `fail-on-severity: high`. It covers Gradle, pub and npm changes in a PR.
   - If the action reports that the repo doesn't support it (dependency graph off, or a private repo without the needed plan), make the step `continue-on-error: true` and list "enable dependency graph" under Maintainer actions.
6. **Dependabot**
   - Add or extend `.github/dependabot.yml`: `github-actions` (weekly), `pip`/`uv` for `/backend`, `npm` for `/frontend/admin-web`, `gradle` for `/frontend/client-android`, `pub` for `/frontend/client` and `/frontend/admin`.
   - Group minor and patch updates to limit PR noise.

**Done when:** the four scans run on every PR and push; the PR description lists any secrets that need rotation; there are no unexplained suppressions.

### WS2: Model/migration drift check (`ddl-in-sync`)

**Discover:** `backend/alembic/env.py` (which env var it reads for the DB URL, and whether `target_metadata` is set), `alembic.ini`, `ci_migration_gate.sh`, and the Alembic version in `uv.lock` (`alembic check` needs 1.9+).

**Add** to the `migrations` job, after the gate script:
```sh
uv run alembic upgrade head
uv run alembic check
```
Run these with the env var that `env.py` actually reads, pointed at the job's PostgreSQL. Run them from `backend/`.

- If `alembic check` finds drift today, **don't** autogenerate a migration in this PR. Stop and report the diff in the PR description, because schema changes need a human decision.
- If autogenerate produces false positives (server defaults, type variants, naming conventions), fix them in `env.py` (`compare_type`, `compare_server_default`, `include_object`) instead of skipping the check.

**Done when:** adding a column to a model without a migration makes the `migrations` job fail. Prove this with a throwaway commit on the branch and revert it before merge.

### WS3: Backend type checking and formatting

**Discover:** `pyproject.toml` (existing ruff/mypy/pyright config, dev dependency groups) and whether any type checker is already in use.

- Add **pyright** as a dev dependency. Prefer it over mypy unless mypy is already configured.
- Config in `pyproject.toml` under `[tool.pyright]`:
  - `include = ["src"]`
  - `pythonVersion = "3.14"`
  - start at `typeCheckingMode = "standard"`
- Existing errors:
  - If there are under ~50, fix them.
  - If there are more, generate a baseline (`pyright --writebaseline`, available in recent pyright versions; otherwise per-file `# pyright: basic` with TODOs). Commit the baseline. New code must be clean.
- CI step in `backend`, after `ruff check`: `uv run pyright`.
- Add a `uv run ruff format --check src tests alembic scripts` step. If it fails, run `ruff format` in a **separate, formatting-only commit** so the review diff stays readable. Add that commit's SHA to `.git-blame-ignore-revs`.

**Done when:** `backend` runs ruff check, ruff format --check, pyright and pytest, and all of them pass.

### WS4: admin-web lint and Flutter formatting

**Discover:** admin-web `package.json` scripts and whether ESLint or Prettier is configured; Flutter `analysis_options.yaml` in both apps.

- **admin-web:**
  - If ESLint isn't set up, add a flat config (`eslint.config.js`) with `@eslint/js`, `typescript-eslint` and `eslint-plugin-vue` (recommended configs).
  - Ignore the generated API types and `dist/`.
  - Add `"lint": "eslint ."` and run `npm run lint` in CI after `npm ci`.
  - Same baseline rule as WS3: fix mechanical issues; suppress the rest per line with TODOs.
  - If Prettier is configured, also add `prettier --check .`. Don't introduce Prettier if it isn't already used.
- **Flutter (both matrix apps):**
  - Add `dart format --output=none --set-exit-if-changed .` before `flutter analyze`. Exclude generated files (`*.g.dart`, `*.freezed.dart`) if they're committed.
  - If formatting is needed, do it in a formatting-only commit, added to `.git-blame-ignore-revs`.

### WS5: OpenAPI spec drift (backend ↔ `admin.json`)

**Discover:**
- How `backend/openapi/admin.json` is produced today (script in `backend/scripts/`? a Makefile target?).
- Whether the contract tests already compare it to the live app.

**If something already enforces this, document where in the PR description and skip this workstream.**

**Otherwise:**
- Add (or reuse) a script that writes the admin OpenAPI schema from the FastAPI app to `backend/openapi/admin.json`, with stable formatting (sorted keys, 2-space indent, trailing newline).
- In CI (`backend` job): run the script, then `git diff --exit-code -- backend/openapi/`.
- The failure message must say how to regenerate the file.
- Together with the existing `check:api`, this means a backend change that alters the API fails CI until both `admin.json` and the TS types are updated.

### WS6: Manual integration job

**Discover:** existing `docker-compose*.yml`, any smoke or e2e tests, and how the backend serves `/console/`.

- Add an `integration` job that runs only when:
  `github.event_name == 'workflow_dispatch' || contains(github.event.pull_request.labels.*.name, 'run-integration')`
  Add `labeled` to the `pull_request` event types so that adding the label triggers a run.
- Bring up backend, PostgreSQL and Redis (compose if one exists, otherwise service containers plus `uv run` of the app). Wait for a health endpoint.
- Minimum test set: an API smoke test (health check, auth, one read endpoint per main resource) as a pytest module marked `integration` and excluded from the default `pytest` run.
- Optional, as a follow-up and not in this PR: Playwright against `/console/`.
- This job is **not** part of `ci-ok` (WS7) and is not a required check.

### WS7: Pipeline hygiene

1. **Concurrency:** change to `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` so that `dev` and `master` push runs always finish.
2. **`timeout-minutes` on every job.** Starting values:
   - backend: 20
   - migrations: 15
   - android: 45
   - admin-web: 15
   - flutter: 25
   - security: 20
   - integration: 30
3. **Path filters:**
   - Add a `changes` job using `dorny/paths-filter` (pinned), with one output per component:
     - `backend/**`
     - `frontend/client-android/**`
     - `frontend/admin-web/**` **plus** `backend/openapi/**`
     - `frontend/client/**`
     - `frontend/admin/**`
   - **Every** filter also includes `.github/workflows/**`.
   - Component jobs use `needs: changes` and `if: needs.changes.outputs.<x> == 'true'`.
   - On `push` and `workflow_dispatch`, every output must be `true`; only PRs are filtered.
   - The `security` job is never filtered.
4. **Aggregator:** a `ci-ok` job with `if: always()` that `needs:` every CI job except `integration`. It fails if any needed job's result is `failure` or `cancelled`; `skipped` counts as a pass.
   - Maintainer action: make `ci-ok` the only required status check.
5. **Workflow linting:** a `workflow-lint` job that runs `actionlint` (pinned) on `.github/workflows/`. Optionally add `zizmor` for workflow security issues, fixing or justifying its findings. Include this job in `ci-ok`.
6. **Pin every `uses:` to a commit SHA** with a version comment (Dependabot from WS1 keeps them updated).

## 4. Order of PRs

1. WS7 (hygiene and `ci-ok` first, so later jobs plug into it)
2. WS1 (security)
3. WS2 (Alembic drift)
4. WS3 (backend pyright and format)
5. WS5 (OpenAPI drift)
6. WS4 (admin-web lint, Flutter format)
7. WS6 (integration)

## 5. Out of scope

- Any deployment, image publishing, release signing or environment promotion (CD).
- Changing branch protection or repository settings (list them as maintainer actions).
- Rotating secrets (report them only).
- Coverage thresholds, mutation testing and performance tests (possible later follow-ups).

## 6. Final acceptance checklist

- [ ] A PR that touches only `frontend/admin-web` runs `changes`, `admin-web`, `security`, `workflow-lint` and `ci-ok`, and skips the rest. `ci-ok` passes.
- [ ] A push to `dev` runs every job except `integration`.
- [ ] Committing a fake AWS key (on a scratch branch) fails gitleaks without printing the key.
- [ ] A model column without a migration fails `migrations`.
- [ ] A backend route change without regenerating `admin.json` fails `backend`.
- [ ] An unformatted Python, Dart or TS file fails the matching job.
- [ ] A Python type error in `src/` fails `backend`.
- [ ] Every job has a timeout; every `uses:` is SHA-pinned; `actionlint` is clean.
- [ ] Each PR description lists its maintainer actions, baselines and suppressions with counts.
