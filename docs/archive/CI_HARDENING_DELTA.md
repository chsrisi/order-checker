# CI hardening: decision delta

> **Archived 2026-12-05**: step 14 (CI hardening) is closed ([CI_HARDENING_DELTA](CI_HARDENING_DELTA.md)
> round 2). A historical record, not maintained: what CI does now is in
> [TESTING.md](../TESTING.md) "Continuous integration", and the follow-ups are in
> [TODO.md](../../TODO.md).

Decisions on [CI_HARDENING_SPEC.md](CI_HARDENING_SPEC.md) and its review
[CI_HARDENING_REVIEW.md](CI_HARDENING_REVIEW.md). One dated round per maintainer reply; later
rounds win. Precedence: delta > plan > review > spec.

## Round 1 (2026-12-05)

| # | Decision |
|---|---|
| CD1 | The backend type checker is `ty` (not pyright). |
| CD2 | Flutter CI is out of scope at every stage. |
| CQ1 | ✅ Bump the six vulnerable runtime packages now, in their own PR off `dev`, then a patch release v0.8.1, before the CI work. |
| CQ2 | ✅ The 13 gitleaks hits in `docs/external/tiktok-shop/` are TikTok's documentation examples: allowlist `docs/external/` in `.gitleaks.toml`; nothing to rotate. |
| CQ3 | ✅ Skip WS2: `test_models_match_migrated_schema` already enforces it. The acceptance item reads "a model column without a migration fails `backend`". |
| CQ4 | ✅ The `flutter` job stays as it is and is **not** in `ci-ok`. It goes with v1 at v3. |
| CQ5 | ✅ `ci-ok` becomes the only required check once WS7 is merged and green on `dev`. The agent writes a step-by-step guide for the repository settings at that point (maintainer action). |

Consequences:

- PR order: CQ1 lock bump (and v0.8.1) → WS7 → WS1 → WS3 → WS4 (admin-web only) → WS6. WS2 and
  WS5 are skipped (review §2).
- Open questions: none. Planning the CI work as an `IMPLEMENTATION_PLAN.md` step waits for the
  maintainer's go-ahead (TODO.md §5).

## Round 2 (2026-12-05): step 14 closed

| # | Outcome |
|---|---|
| CQ1 | Shipped in v0.8.1 (#30): six runtime packages updated, `pip-audit` clean. |
| CQ5 | Applied by the maintainer: the ruleset "Protect dev and master" requires only `ci-ok`; the dependency graph and Dependabot alerts are on. |
| T14.1–T14.6 | Built and merged: #34 (hygiene, path filter, `ci-ok`), #35 (security scans, Dependabot, settings guide), #43 (`ty`, format check), #44 (console ESLint), #45 (manual integration job). Plan §7 rows. |

Consequences:

- Follow-ups go to TODO.md: the Dependabot PRs (their own item), console end-to-end tests
  (Playwright), 3072-bit signing keys, the console image as non-root (the two
  `TODO(ci-hardening)` suppressions), the optional `run-integration` label.
- This file, the spec and the review move to `docs/archive/`.

