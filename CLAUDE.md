<!-- code-review-graph MCP tools -->
## MCP Tools: code-review-graph

**This project has a knowledge graph. Start with the code-review-graph
MCP tools to narrow scope, then read the source.** The graph is cheaper than scanning files and
gives you structural context (callers, dependents, test coverage) that file search cannot.

### When to use graph tools FIRST

- **Exploring code**: `semantic_search_nodes_tool(include_source=True, expand_neighbors=True)`
- **Understanding impact**: `get_impact_radius_tool` instead of manually tracing imports
- **Code review**: `detect_changes_tool` + `get_review_context_tool` instead of reading entire files
- **Finding relationships**: `query_graph_tool` with callers_of/callees_of/imports_of/tests_for
- **Architecture questions**: `get_architecture_overview_tool` + `list_communities_tool`

### Verify in the source

- Answer from `include_source=True, expand_neighbors=True`; read a file only if truncated.
- Do not change code from graph output alone: for any non-trivial change,
  read the implementation and the relevant tests before concluding.
- Verify the exact source when touching behavior, database logic, migrations, retries, fallbacks,
  recovery, or compatibility code.
- When the graph and the source disagree, the source wins. The graph may be stale.
- An empty graph result can mean "not indexed" or "not statically visible", not "does not exist".

### Key Tools

| Tool | Use when |
| ------ | ---------- |
| `detect_changes_tool` | Reviewing code changes — gives risk-scored analysis |
| `get_review_context_tool` | Need source snippets for review — token-efficient |
| `get_impact_radius_tool` | Understanding blast radius of a change |
| `get_affected_flows_tool` | Finding which execution paths are impacted |
| `query_graph_tool` | Tracing callers, callees, imports, tests, dependencies |
| `semantic_search_nodes_tool` | Finding functions/classes by name or keyword |
| `get_architecture_overview_tool` | Understanding high-level codebase structure |
| `refactor_tool` | Planning renames, finding dead code |

### Workflow

1. The graph auto-updates on file changes (via hooks).
2. Use `detect_changes_tool` for code review.
3. Use `get_affected_flows_tool` to understand impact.
4. Use `query_graph_tool` pattern="tests_for" to check coverage.
<!-- /code-review-graph MCP tools -->

## Agent instructions for this repo

This file is tracked and shared by every agent working here. It holds how agents work; what the
project is and its quirks live in the project docs. When you learn a new project quirk, write it
into the docs (usually `KNOWN_LIMITATIONS.md` or `docs/SYSTEM_REFERENCE.md`) and add at most a
one-line pointer here.

### Read first

1. `KNOWN_LIMITATIONS.md`, especially #6 (never read, grep or print active `.env` files; only
   `*.env.example`) and #8 (operator client contract v2: additive changes only).
2. `docs/SYSTEM_REFERENCE.md` for current behaviour, §15 for the change checklist.
3. Task-specific guides via `docs/PROJECT.md`. `docs/archive/` is history, not current state.
4. `docs/CODE_RULES.md` before writing code: backend routers → services → queries/managers
   (`tests/test_layering.py`), one shared component per UI concept in each frontend.

### Current focus (temporary)

**v2 is closed** (2026-12-05, `docs/archive/V2_DELTA.md` Delta 18). Everything not fully done
is in `TODO.md` at the root: open tracker rows, acceptance waits, open questions, parked work
and the backlog. Never treat a TODO item as done unless the maintainer said so. v0.9.0 is
released and deployed; device day 2 ran on 2026-12-06 and is closed. The Shopee package
reconciliation (step 16) went out in v0.10.0 and the console Finder tray (step 17) in v0.11.0;
v0.11.1 (deployed) fixes its nginx `/v2` proxy and the tunnel address; the map defects found
on it are fixed in #74. The tray's UX acceptance is open (TODO.md §5). **v3 = v1.0.0** (step 18,
Tokopedia and TikTok Shop orders) is deployed and switched on (2026-12-13). Steps 19–20 and
**step 21, the v1 clean-up** (accepted 2026-12-13, #84) went out together as **v2.0.0** (deployed,
app 3.1.0 published, 2026-12-19): the root operator routes, the Flutter apps and contract v1 are
gone, the console is at `/`. T21.5 (the old "shopee" order names) closed step 21 for backend
2.1.0. New features are normal features of the current version: no `V2_` prefix.

### Working agreement

- Branches: feature branch off `dev` → PR to `dev`; releases as in `docs/RELEASE.md` (release
  branch → `dev` first, then a `dev` → `master` PR and the tag). Commit locally; push, tag, open
  PRs or change GitHub settings only when the maintainer says so.
- Worktrees are created under `.claude/worktrees/` (for example
  `git worktree add .claude/worktrees/<name> -b <branch> dev`), not beside the checkout.
- Remove the worktree (`git worktree remove`) and its local branch once its PR is merged and the
  work is done. Before removing, check `git status --ignored` in it and ask peer sessions, since
  ignored files (`.env`, `node_modules`, local data) are lost with it.
- Ask before adding a runtime dependency, dropping a table or column, or changing anything the
  operator client calls (`backend/tests/contracts/client_v2.json` must stay unchanged or grow
  additively).
- The console (`frontend/admin-web`) is used on desktop **and** on phones: every console screen
  needs both layouts (below 768 px: cards and stacked controls, not a squeezed table) and is
  checked at both widths before it is done (`docs/UX.md` §1.3). A page or tab with a list freezes
  its header, footer and table header row (`components/FrozenPage.vue`, `docs/UX.md` §1.3).
- When a console change is ready, keep a mock running for the maintainer to check (a local
  backend on a throwaway seeded database, `scripts.seed_dev`, with the console's Vite dev server
  in front of it) and give its URL and login. Stop it only when they are done with it.
- Every Android screen is checked at the MT67's size (480×800 at 240 dpi, an AVD with
  `hw.mainKeys=no`; `docs/TESTING.md`) before it is done; a camera screen also on the phone's
  (`oc_phone`, 720×1612 at 320 dpi).
- An AVD you start for testing stays running when you finish, with the mock it shows (the
  backend or mock data behind it, the app on the screen you checked), so the maintainer can
  check it. Say which AVD it is and what it shows; stop it only when the maintainer says so.
- Every fix comes with a test that fails without it. Stock logic is tested in both
  `STOCK_LOCATION_MODE`s.
- Definition of done: Ruff clean (lint and format), `ty check` clean, full pytest including PostgreSQL integration tests, the
  migration gate when migrations change, the console's and the Android app's checks when
  touched, docs updated in the same change (`docs/TESTING.md` has the commands).
- `TODO.md` holds only pending work (not done, not accepted, or not decided). When a task adds
  or touches an item there: once it is done, ticked and decided, remove it from `TODO.md`
  instead of leaving it ticked, and close it out where it was decided (tracker row, delta
  round; for a spec, plan or review, the close step of the planning flow below). Server
  checks that remain move to `TODO.md` §1 or §3.
- **Bump versions with the change:** the first change to the backend, the console or the
  Android app after its last release bumps its version in the same change (SemVer):
  `backend/pyproject.toml` (then `uv lock`), `frontend/admin-web/package.json` (and
  `package-lock.json`), `frontend/client-android/gradle.properties` (`oc.versionCode` + 1, never
  reused, and `oc.versionName`). Later changes before the next release keep it, unless they make
  it a bigger bump (a breaking change → major). CI's `versions` job
  (`.github/scripts/check_versions.py`) fails when a component changed since the latest `v*` tag
  without a higher version. The `master` tag only marks a stable release: it is the backend
  version, set on the release PR's merge commit (`docs/RELEASE.md` §3).
- `docs/IMPLEMENTATION_PLAN.md` holds **only open tasks**: its §1 (how the plan works), §2 the
  active tracker, §3 the open tasks. Update the task's tracker row in the same change as the
  task, and `TODO.md` when an item there is planned or closed. **When a task is done** (or
  accepted, if it waited for acceptance), move its text and row unchanged into
  `docs/archive/IMPLEMENTATION_PLAN_ARCHIVE_<YYYY-MM-DD>.md` (today's file: create it with a
  banner, a row in `docs/archive/README.md` and in the plan's §4, or append to it); when a
  step's last task leaves, its intro and P-* defaults go too (plan §1.4). Ids are never reused:
  an old "T6.14" or "P-56" is found in the archives. Next step 24, next default P-330.

### Planning flow for a milestone

How v0.4/v0.5 and v2 were planned (see `docs/archive/`, for v2 `V2_SPEC.md` → `V2_DELTA.md`).
Follow it for any multi-step change.

1. **Review / spec** (`docs/<NAME>_REVIEW.md` or `_SPEC.md`): name the commit it was checked
   against. Verify every claim about current behaviour in the code first; the code wins. Then
   give a system map, findings or feasibility, and questions, each with a recommendation. No
   code changes.
2. **Decision delta** (`docs/<NAME>_DELTA.md`): one dated round per maintainer reply, with a
   decisions table, consequences, and one open-questions table (✅ decided, ⚠️ revisit, ❓ open
   with its working default, 📌 kept). Say when each answer is needed. Never rewrite earlier
   rounds; later rounds win. Precedence: **delta > plan > review**.
3. **Side discussions** for a single design topic get their own file (example:
   `archive/STOCK_MODEL_DISCUSSION.md`).
4. **Plan:** a new step in `docs/IMPLEMENTATION_PLAN.md`. Tasks follow the
   Goal/Refs/Change/Tests/Docs/Accept format, with P-* planning defaults the maintainer can
   veto, the dependency graph, and rows in the plan's active tracker (§2). Write it only once
   the "before planning" questions are answered.
5. **Implement** only on an explicit go-ahead, one step or task at a time. Update the tracker
   row in the same change; a done task moves to the dated plan archive (plan §1.4).
6. **Close:** bring `SYSTEM_REFERENCE.md` and the guides up to date, then move the
   review/delta/discussion files to `docs/archive/` with a dated banner and a row in its
   README. Nothing of the finished step stays in `docs/IMPLEMENTATION_PLAN.md`.

### Environment notes for agents

- This machine is for development only. Production and live data are on the server. To diagnose
  a live issue, ask the maintainer for samples or give them the commands to run there. Don't
  treat local logs or the local database as evidence of production behaviour.
- **Production is on this LAN** (`192.168.1.50`, port 8000 and the console on 3000). Never point
  a development build, script, test, mock or request at it: build the app with
  `-Poc.defaultServer=http://10.0.2.2:<mock port>` (debug builds default to `10.0.2.2:8000`).
- The Docker socket may be unavailable; rootless Podman works for the PostgreSQL test
  database (`postgres:18.4-alpine`, any `*_test` database via `TEST_DATABASE_URL`).
- Backend tests that fail only in the main checkout (for example `test_stock_queries.py`'s
  single-location cases) are usually the maintainer's local `.env` leaking in. Re-run them from
  a clean `git worktree` before treating them as real (`docs/TESTING.md`).
- The admin web image (the console at `/`) is built from `frontend/admin/Dockerfile`; check nginx changes with
  `nginx -t` in an `nginx:alpine` container after the template's envsubst step.
