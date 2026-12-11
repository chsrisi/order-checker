# Order Checker documentation

This directory is the maintained technical reference for the project.

| Guide | Audience | Contents |
| --- | --- | --- |
| [System reference](SYSTEM_REFERENCE.md) | Engineers / agents | Current behaviour in detail: data model, rules per flow, WS audiences, client contract v1, frontends, open gaps |
| [Architecture](ARCHITECTURE.md) | Engineers | Components, boundaries, data model, and runtime flows |
| [API](API.md) | API/UI developers | Authentication, endpoints, WebSocket protocol, and errors |
| [Operations](OPERATIONS.md) | Operators | Configuration, deployment, logging, backups, and troubleshooting |
| [Testing](TESTING.md) | Contributors | Test layers, commands, fixtures, and coverage policy |
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Engineers / agents | Task breakdown, guardrails, definition of done, progress tracker |
| [Release checklist](RELEASE.md) | Maintainers | From `dev` to production: prepare, release PR, tag, deploy, Android app releases, signing key |
| [Deploy runbook](DEPLOY_RUNBOOK.md) | Maintainers | When to deploy (outside operating hours), the window, rollback, each release's own steps |
| [TODO](../TODO.md) | Maintainer / agents | Everything not fully done: open tracker rows, acceptance waits, open questions, active and parked work, backlog (since v2 closed, 2026-12-05) |
| [UX guide](UX.md) | Maintainer / agents | How the scanner app and the console screens behave now, and the rules every screen follows (MT67 size, both console widths, scanning, language) |
| [Console search edge cases](CONSOLE_SEARCH_EDGE_CASES.md) | Maintainer / agents | Edge cases of looser item search and the field-dropdown comparison; the small fix that was built is noted at its top |
| [Label printing findings](LABEL_PRINTING_FINDINGS.md) | Maintainer | Headless shipping-label printing: feasibility check, ongoing |
| [Marketplace review](MARKETPLACE_REVIEW.md), [sandbox spec](MARKETPLACE_SANDBOX_SPEC.md), [findings](MARKETPLACE_SANDBOX_FINDINGS.md) ([template](MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md)) | Maintainer / agents | Tokopedia / TikTok Shop: active again (V2_DELTA Delta 18); the integration itself is v3 |
| [Shopee sync review](SHOPEE_SYNC_REVIEW.md) | Maintainer / agents | Q25: measure, incremental sync, KNOWN_LIMITATIONS #17; parked for v3 with the marketplace work |
| [Archive](archive/README.md) | Maintainers | Historical reviews and decision logs, not maintained: the branch-split review and delta, the stock model discussion (2026-11-21), and the v2 specs, deltas and reviews (v2 close-out, 2026-12-05), the CI hardening spec, review and delta (step 14, 2026-12-05) |

The live HTTP contract is generated from code at `/docs`, `/redoc`, and
`/openapi.json`. When documentation and behavior disagree, the OpenAPI document
for the deployed version is authoritative.
