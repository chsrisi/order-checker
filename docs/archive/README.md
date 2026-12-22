# Archive

Archived on **2026-11-21** at commit `2081206` (backend 0.4.0, client contract v1).

These files are historical records: reviews, decision logs and a design discussion whose
outcomes are implemented. They are kept unchanged, apart from a dated banner and fixed
relative links, so references from code comments and the implementation plan still make
sense (for example "delta D4.3", "F-M8", "STOCK_MODEL_DISCUSSION §8").

They are **not maintained** and do not describe the current system. For that, read
[SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) and the guides listed in
[PROJECT.md](../PROJECT.md).

| File | What it was | Dated |
|---|---|---|
| [CODE_REVIEW.md](CODE_REVIEW.md) | First hardening review: resolved findings and remaining risks | 2026-07-19, commit `82a9801` |
| [BRANCH_SPLIT_REVIEW.md](BRANCH_SPLIT_REVIEW.md) | Branch-split readiness review: API/flow map, frozen client contract, findings (F-*), split plan | 2026-11-20, commit `187122c` |
| [BRANCH_SPLIT_DELTA.md](BRANCH_SPLIT_DELTA.md) | Decisions taken after that review (A-*, D1–D5, P-*) | 2026-11-20 |
| [STOCK_MODEL_DISCUSSION.md](STOCK_MODEL_DISCUSSION.md) | Pick deduction/restore design and location-mode policy (implemented in T4.3) | 2026-11-20 |
| [legacy/](legacy/ORIGIN.md) | The old machine's helper scripts (`db_helper.py`, `shopee_get_token.py`) and notes, reference for `DEV_SCOPE_SPEC.md` §4; they don't run against today's code | copied 2026-12-02, in git 2026-12-04 |

## Archived 2026-12-05: v2 close-out

v2 closed with [V2_DELTA](V2_DELTA.md) Delta 18, at `dev` commit `de0cc4d` (backend 0.7.0 plus
steps 8 and 10–13, Android 2.5.0 / versionCode 9). These specs, deltas and reviews describe work
that is built. Their open questions and unfinished items are carried in
[TODO.md](../../TODO.md); nothing in them is current behaviour.

| File | What it was |
|---|---|
| [V2_SPEC.md](V2_SPEC.md) | v2 proposal: Kotlin client, Vue console, dual contract, OTA, signing guide (§12) |
| [V2_DELTA.md](V2_DELTA.md) | v2 decision rounds D1–Delta 18 (v2 closed) and the v2 open-questions table |
| [V2_ORDERS_SPEC.md](V2_ORDERS_SPEC.md) | Orders round 4: ongoing list, picking states, History |
| [V2_ORDERS_DELTA.md](V2_ORDERS_DELTA.md) | Its decisions (Q44–Q58, F1–F11) |
| [V2_PICKING_SPEC.md](V2_PICKING_SPEC.md) | Picking straight into orders, no pool |
| [V2_PICKING_DELTA.md](V2_PICKING_DELTA.md) | Its decisions (Q59–Q83), R1.4 v1-retirement clean-up list |
| [V2_LOGIN_REQUEST_SPEC.md](V2_LOGIN_REQUEST_SPEC.md) | Login requests approved from the console |
| [V2_LOGIN_REQUEST_DELTA.md](V2_LOGIN_REQUEST_DELTA.md) | Its decisions (L1–L9) |
| [V2_WORKER_SWITCH_SPEC.md](V2_WORKER_SWITCH_SPEC.md) | Device trust and switching the worker from the console |
| [V2_WORKER_SWITCH_DELTA.md](V2_WORKER_SWITCH_DELTA.md) | Its decisions (W1–W9) |
| [V2_TASKS_SPEC.md](V2_TASKS_SPEC.md) | Count and pick tasks |
| [V2_TASKS_DELTA.md](V2_TASKS_DELTA.md) | Its decisions (T1–T13) |
| [V2_STOCK_SPEC.md](V2_STOCK_SPEC.md) | Stockkeeping, Stock & finder, warehouse map |
| [V2_STOCK_DELTA.md](V2_STOCK_DELTA.md) | Its decisions (S1–S12, rounds 3–9: map rework, coverage, MQ1–MQ18) |
| [WAREHOUSE_MAP_SPEC.md](WAREHOUSE_MAP_SPEC.md) | Warehouse map POC (rooms, bin prefixes), superseded by FINDER_MAP_SPEC |
| [FINDER_MAP_SPEC.md](FINDER_MAP_SPEC.md) | Finder tray and cluster map (plan step 13) |
| [V2_LOCALIZATION_SPEC.md](V2_LOCALIZATION_SPEC.md) | Indonesian by default, per-worker language |
| [V2_LOCALIZATION_DELTA.md](V2_LOCALIZATION_DELTA.md) | Its decisions and glossary (LQ1–LQ20) |
| [V2_DEVICE_CONTROL_SPEC.md](V2_DEVICE_CONTROL_SPEC.md) | Update token, per-device config, device commands, QR enrollment (rest of step 8) |
| [V2_DEVICE_CONTROL_DELTA.md](V2_DEVICE_CONTROL_DELTA.md) | Its decisions (DC1–DC14) |
| [DEV_SCOPE_SPEC.md](DEV_SCOPE_SPEC.md) | Dev account, permissions and maintenance tools (step 11) |
| [DEV_SCOPE_DELTA.md](DEV_SCOPE_DELTA.md) | Its decisions (DQ1–DQ20) |
| [SHOPEE_SYNC_REFRESH_REVIEW.md](SHOPEE_SYNC_REFRESH_REVIEW.md) | "Order not found" after a refresh (RR1–RR5) |
| [SHOPEE_CLAIM_DELTA.md](SHOPEE_CLAIM_DELTA.md) | Order claim decisions (CQ1–CQ9, step 12) |
| [BOM_RESOLUTION_TEST_REVIEW.md](BOM_RESOLUTION_TEST_REVIEW.md) | BOM resolution test coverage, no-SKU lines (Q1–Q9) |

Finding and decision IDs used across the code (`F-H3`, `A-10b`, `D4.3`, `P-4`, …) are
defined in these files.

## Archived 2026-12-05: CI hardening (step 14)

Step 14 closed with [CI_HARDENING_DELTA](CI_HARDENING_DELTA.md) round 2, at `dev` after #45. What
CI does now is in [TESTING.md](../TESTING.md) "Continuous integration"; follow-ups are in
[TODO.md](../../TODO.md).

| File | What it was |
|---|---|
| [CI_HARDENING_SPEC.md](CI_HARDENING_SPEC.md) | The maintainer's spec: security scans, drift checks, type checking, lint, pipeline hygiene (WS1–WS7) |
| [CI_HARDENING_REVIEW.md](CI_HARDENING_REVIEW.md) | The spec checked against the code at `4ecf0dd`: WS2 and WS5 already enforced, the audit findings, corrections |
| [CI_HARDENING_DELTA.md](CI_HARDENING_DELTA.md) | Its decisions: `ty`, no Flutter CI, CQ1–CQ5 (round 1); step closed (round 2) |

## Archived 2026-12-06: device day and server address

Device day 2 ran on 2026-12-06 (v0.9.0, Android 2.5.0 / versionCode 9); T6.14 and T6.16 closed. The
MT67's facts and the layout check now live in [TESTING.md](../TESTING.md). Stage 2 of the server
address went live the same day: both scanners use the domain with the LAN as fallback.

| File | What it was |
|---|---|
| [V2_DEVICE_DAY_TODO.md](V2_DEVICE_DAY_TODO.md) | The maintainer's checklist for device days 1 and 2 (install, OTA, scanner, device control, operators' feedback) and the day 1 findings |

## Archived 2026-12-06: console worker colours and order jump (step 15)

Step 15 closed with [CONSOLE_UX_DELTA](CONSOLE_UX_DELTA.md) round 2 (accepted after the v0.9.0
deploy). What is built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) and
[V2_UX.md](V2_UX.md) §2.5, §2.12.

| File | What it was |
|---|---|
| [CONSOLE_UX_SPEC.md](CONSOLE_UX_SPEC.md) | Spec at `d533752`: worker colours in the console and the order jump from Tasks |
| [CONSOLE_UX_DELTA.md](CONSOLE_UX_DELTA.md) | Its decisions: WC1–WC6, OJ1–OJ5 (round 1); UX-A accepted (round 2) |
| [V2_SERVER_ADDRESS.md](V2_SERVER_ADDRESS.md) | How devices reach the server: LAN vs domain (option C), the address-switch rule, the stage 2 runbook. Stage 2 live 2026-12-06; current reference in SYSTEM_REFERENCE §12.4 and OPERATIONS "Domain access" |

## Archived 2026-12-06: v2 UX briefs

The per-screen design loop of v2 (V2_DELTA Delta 5, Q26–Q30) is done: every screen is built and
accepted. What the screens do now and the rules they follow are in [UX.md](../UX.md).

| File | What it was |
|---|---|
| [V2_UX.md](V2_UX.md) | v1 UX problem list (C1–C16, A1–A11), one brief per screen with its rounds (§2.1–§2.12), the Finder proposal and tray (§3), the D7 questions (Q31–Q38) |

## Archived 2026-12-06: Android connection banner

| File | What it was |
|---|---|
| [ANDROID_CONNECTION_BANNER_SPEC.md](ANDROID_CONNECTION_BANNER_SPEC.md) | Spec for T6.15f, the Home connection banner: when it shows (5 s grace), wording, decisions (§8) and the MT67 check (§9) |

## Archived 2026-12-12: marketplace review and sandbox (step 18)

Tokopedia and TikTok Shop orders are built (IMPLEMENTATION_PLAN step 18, T18.1–T18.10 and the
T18.12 runbook, branch `feat/marketplace-tables` at the close-out commit). What's built is in
[SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) §7.11. The decision log
[MARKETPLACE_DELTA.md](../MARKETPLACE_DELTA.md) and the findings
[MARKETPLACE_SANDBOX_FINDINGS.md](../MARKETPLACE_SANDBOX_FINDINGS.md) stay active until MQ8 (the
Tokopedia label, device day) and the items still unseen live are settled (TODO.md §5).

| File | What it was |
|---|---|
| [MARKETPLACE_REVIEW.md](MARKETPLACE_REVIEW.md) | First assessment of a Tokopedia / TikTok Shop integration: external facts, where the code assumed Shopee (§3), findings F1–F4, the questions before planning |
| [MARKETPLACE_SANDBOX_SPEC.md](MARKETPLACE_SANDBOX_SPEC.md) | The sandbox plan: calls to try, checklist (§4), findings and answers (§6, §7); harness in `tools/marketplace-sandbox/` |
| [MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md](MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md) | The template the findings file was copied from |

## Archived 2026-12-12: implementation plan, steps 0–18

The plan now keeps only open tasks; done ones move to dated archives (IMPLEMENTATION_PLAN §1.4).

| File | What it was |
|---|---|
| [IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-12.md) | The whole plan as it stood: planning decisions P-1–P-286, steps 0–18, finding coverage, the full tracker. Rows open that day are marked *continued* and carried in the plan |

## Archived 2026-12-13: compact console and overview pages (steps 19 and 20)

Built and accepted on `feat/console-compact` (IMPLEMENTATION_PLAN archive 2026-12-13). What's
built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) §12.3 and [UX.md](../UX.md) §1.3, §3.
The shell sandbox (`docs/mockups/console-shell.html`) and the maintainer's title-bar prototype
(`docs/prototypes/title-bar/`) stay beside the docs.

| File | What it was |
|---|---|
| [CONSOLE_COMPACT_SPEC.md](CONSOLE_COMPACT_SPEC.md) | Compact console at 1600×900, sidebar scroll, TikTok mark, Tokopedia texts, *Sync orders* scope, the "our order created" time: findings, options, questions |
| [CONSOLE_COMPACT_DELTA.md](CONSOLE_COMPACT_DELTA.md) | Decisions, rounds 1–6: 80 % scale on both widths, the size switch, the 17:00 cut-off, the ready-time rule from samples, acceptance |
| [CONSOLE_ONBOARDING_SPEC.md](CONSOLE_ONBOARDING_SPEC.md) | One overview page per app and a cross-app Dashboard: what existed, the proposal, Q1–Q10 |
| [CONSOLE_ONBOARDING_DELTA.md](CONSOLE_ONBOARDING_DELTA.md) | Decisions, rounds 1–2: *Overview* at `/overview/<app>`, CRM's overview alone, two numbers to the backlog, acceptance |
| [IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md) | Steps 19 (T19.3, T19.5–T19.7) and 20 (T20.1–T20.4) with P-287–P-297 and their tracker rows |

## Archived 2026-12-19: step 22 tasks (labels)

Accepted tasks of step 22 on `feat/labels`; the step stays open in the plan until T22.7.

| File | What it was |
|---|---|
| [IMPLEMENTATION_PLAN_ARCHIVE_2026-12-19.md](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-19.md) | T22.1 (label core), T22.5 (Labels page) and T22.6 (item editing) with their tracker rows |

## Archived 2026-12-19: the v1 clean-up (step 21)

Built on `chore/v1-cleanup` (T21.1–T21.4, in v2.0.0) and `chore/t21.5-old-names` (T21.5, the old
v3 names, backend 2.1.0). What's built is in SYSTEM_REFERENCE §10 and §10A.

| File | Holds |
|---|---|
| [V1_CLEANUP_SPEC.md](V1_CLEANUP_SPEC.md) | What v1 left (operator API, Flutter apps, the console's `/console/` path, the old v3 names, the picks table), who called it, five waves, Q1–Q10 |
| [V1_CLEANUP_DELTA.md](V1_CLEANUP_DELTA.md) | Decisions, rounds 1–3: every question answered, the picks renames dropped, wave C run and the step closed |
| [IMPLEMENTATION_PLAN_ARCHIVE_2026-12-19.md](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-19.md) | Also, after the step 22 tasks: step 21's intro, P-298–P-303 and T21.5 with its tracker row (T21.1–T21.4 are in the 2026-12-13 archive) |
