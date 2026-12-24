# Order Checker documentation

This directory is the maintained technical reference for the project.

| Guide | Audience | Contents |
| --- | --- | --- |
| [System reference](SYSTEM_REFERENCE.md) | Engineers / agents | Current behaviour in detail: data model, rules per flow, WS audiences, root routes and contract v2, frontends, open gaps |
| [Architecture](ARCHITECTURE.md) | Engineers | Components, boundaries, data model, and runtime flows |
| [Code rules](CODE_RULES.md) | Contributors | Where code goes (backend layers, shared frontend components), style, recommended architecture changes |
| [API](API.md) | API/UI developers | Authentication, endpoints, WebSocket protocol, and errors |
| [Operations](OPERATIONS.md) | Operators | Configuration, deployment, logging, backups, and troubleshooting |
| [Testing](TESTING.md) | Contributors | Test layers, commands, fixtures, and coverage policy |
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Engineers / agents | Open tasks only: how the plan works, the active tracker, the open tasks; done tasks in its dated archives (`archive/IMPLEMENTATION_PLAN_ARCHIVE_*.md`) |
| [Release checklist](RELEASE.md) | Maintainers | From `dev` to production: prepare, release PR, tag, deploy, Android app releases, signing key |
| [Deploy runbook](DEPLOY_RUNBOOK.md) | Maintainers | When to deploy (outside operating hours), the window, rollback, each release's own steps |
| [TODO](../TODO.md) | Maintainer / agents | Everything not fully done: open tracker rows, acceptance waits, open questions, active and parked work, backlog (since v2 closed, 2026-12-05) |
| [UX guide](UX.md) | Maintainer / agents | How the scanner app and the console screens behave now, and the rules every screen follows (MT67 size, both console widths, scanning, language) |
| [Camera scanning spec](CAMERA_SCAN_SPEC.md) | Maintainer / agents | Camera scanning and the phone layout for operations phones: spec |
| [Camera scanning delta](CAMERA_SCAN_DELTA.md) | Maintainer / agents | Decisions on the camera scanning spec (wins over it) |
| [Console search edge cases](CONSOLE_SEARCH_EDGE_CASES.md) | Maintainer / agents | Edge cases of looser item search and the field-dropdown comparison; the small fix that was built is noted at its top |
| [Label printing findings](LABEL_PRINTING_FINDINGS.md) | Maintainer | Headless shipping-label printing: feasibility check, ongoing |
| [Shipping labels, order views and images: spec](SHIPPING_LABELS_SPEC.md), [delta](SHIPPING_LABELS_DELTA.md) | Maintainer / agents | Shipping labels from the marketplace API (sandbox tests first), ready-to-ship vs processed views, item images on order lines; review and delta rounds 1–3 (2026-12-21): images in the console only, a label-printed state per package; arranging shipment is the next step; S1, S13–S15 open; draft plan step 25 (2026-12-24) |
| [Item, carton and location labels: spec](LABEL_PRINTING_SPEC.md), [delta](LABEL_PRINTING_DELTA.md) ([starter spec and PoC](label-printing/)) | Maintainer / agents | Labels generated from item and location data, printed as ZPL or PDF: review and delta rounds 1–3 (2026-12-13), planned as step 22; ships in v2.1.0 with printing off (T22.7 and the marketplace label check open) |
| [Marketplace review](archive/MARKETPLACE_REVIEW.md), [delta](MARKETPLACE_DELTA.md), [sandbox spec](archive/MARKETPLACE_SANDBOX_SPEC.md), [findings](MARKETPLACE_SANDBOX_FINDINGS.md), [data form proposal](CATALOG_DATA_DISCUSSION.md) ([template](archive/MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md)) | Maintainer / agents | Tokopedia / TikTok Shop: built in v3 (step 18; SYSTEM_REFERENCE §7.11). The delta and findings stay open for MQ8 and live observations; review, sandbox spec and template are archived |
| [Unified login for sister services: spec](UNIFIED_LOGIN_SPEC.md), [delta](UNIFIED_LOGIN_DELTA.md) | Maintainer / agents | Issue #100: login handoff to routers, introspection, service keys, the `sister-internal` network; review and delta rounds 1–2 (2026-12-21), planned as step 24, built beside step 23 and released with it |
| [Shopee sync review](SHOPEE_SYNC_REVIEW.md) | Maintainer / agents | Q25: measure, incremental sync, KNOWN_LIMITATIONS #17; parked for v3 with the marketplace work |
| [Archive](archive/README.md) | Maintainers | Historical reviews and decision logs, not maintained: the branch-split review and delta, the stock model discussion (2026-11-21), and the v2 specs, deltas and reviews (v2 close-out, 2026-12-05), the CI hardening spec, review and delta (step 14, 2026-12-05) |

The live HTTP contract is generated from code at `/docs`, `/redoc`, and
`/openapi.json`. When documentation and behavior disagree, the OpenAPI document
for the deployed version is authoritative.
