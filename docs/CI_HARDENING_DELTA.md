# CI hardening: decision delta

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
