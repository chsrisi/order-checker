# Order Checker documentation

This directory is the maintained technical reference for the project.

| Guide | Audience | Contents |
| --- | --- | --- |
| [System reference](SYSTEM_REFERENCE.md) | Engineers / agents | Current behaviour in detail: data model, rules per flow, WS audiences, client contract v1, frontends, open gaps |
| [Architecture](ARCHITECTURE.md) | Engineers | Components, boundaries, data model, and runtime flows |
| [API](API.md) | API/UI developers | Authentication, endpoints, WebSocket protocol, and errors |
| [Operations](OPERATIONS.md) | Operators | Configuration, deployment, logging, backups, and troubleshooting |
| [Testing](TESTING.md) | Contributors | Test layers, commands, fixtures, and coverage policy |
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Engineers / agents | Open tasks only: how the plan works, the active tracker, the open tasks; done tasks in its dated archives (`archive/IMPLEMENTATION_PLAN_ARCHIVE_*.md`) |
| [Release checklist](RELEASE.md) | Maintainers | From `dev` to production: prepare, release PR, tag, deploy, Android app releases, signing key |
| [Deploy runbook](DEPLOY_RUNBOOK.md) | Maintainers | When to deploy (outside operating hours), the window, rollback, each release's own steps |
| [TODO](../TODO.md) | Maintainer / agents | Everything not fully done: open tracker rows, acceptance waits, open questions, active and parked work, backlog (since v2 closed, 2026-12-05) |
| [UX guide](UX.md) | Maintainer / agents | How the scanner app and the console screens behave now, and the rules every screen follows (MT67 size, both console widths, scanning, language) |
| [Label printing findings](LABEL_PRINTING_FINDINGS.md) | Maintainer | Headless shipping-label printing: feasibility check, ongoing |
| [Marketplace review](archive/MARKETPLACE_REVIEW.md), [delta](MARKETPLACE_DELTA.md), [sandbox spec](archive/MARKETPLACE_SANDBOX_SPEC.md), [findings](MARKETPLACE_SANDBOX_FINDINGS.md), [data form proposal](CATALOG_DATA_DISCUSSION.md) ([template](archive/MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md)) | Maintainer / agents | Tokopedia / TikTok Shop: built in v3 (step 18; SYSTEM_REFERENCE §7.11). The delta and findings stay open for MQ8 and live observations; review, sandbox spec and template are archived |
| [Console compact spec](CONSOLE_COMPACT_SPEC.md), [delta](CONSOLE_COMPACT_DELTA.md) ([shell sandbox](mockups/console-shell.html)) | Maintainer / agents | Compact console at 1600×900, sidebar scroll, TikTok mark, Tokopedia texts, *Sync orders* scope, "our order created" time: findings, questions and decisions (round 1: 80 % scale, phone too) |
| [Shopee sync review](SHOPEE_SYNC_REVIEW.md) | Maintainer / agents | Q25: measure, incremental sync, KNOWN_LIMITATIONS #17; parked for v3 with the marketplace work |
| [Archive](archive/README.md) | Maintainers | Historical reviews and decision logs, not maintained: the branch-split review and delta, the stock model discussion (2026-11-21), and the v2 specs, deltas and reviews (v2 close-out, 2026-12-05), the CI hardening spec, review and delta (step 14, 2026-12-05) |

The live HTTP contract is generated from code at `/docs`, `/redoc`, and
`/openapi.json`. When documentation and behavior disagree, the OpenAPI document
for the deployed version is authoritative.
