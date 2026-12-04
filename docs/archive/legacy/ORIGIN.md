# Legacy helper scripts (reference only)

Copied from the maintainer's old development machine (they lived in `backend/temp/` there) and
kept outside the repository on 2026-12-02. They import the old backend layout (`src.config`,
`src.services...`), so they won't run against today's code as is.

- `shopee_get_token.py`: one-off Shopee auth code → token pair (the manual, detached first-token
  step; prints the tokens). Reference for a future TikTok Shop equivalent
  (repo: `docs/MARKETPLACE_SANDBOX_SPEC.md` SQ5).
- `shopee_request.py`, `shopee_order_details.py`: fire one Shopee call through the app pipeline.
- `db_helper.py`: manual database helper (not reviewed).
- `README.md`, `AGENTS.md`: the old machine's notes.

2026-12-04: `db_helper.py` and `shopee_get_token.py` checked by the maintainer (no secrets) and
added to git as the reference for `docs/DEV_SCOPE_SPEC.md` §4. `shopee_request.py`,
`shopee_order_details.py` and `AGENTS.md` were not brought in. Still tied to the old code
layout; the README below is the old machine's and is not maintained.
