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
| [Release runbook](RELEASE.md) | Maintainers | Release PR checklist, maintenance window, rollback, release-specific steps |
| [v2 spec](V2_SPEC.md), [v2 delta](V2_DELTA.md), [server address](V2_SERVER_ADDRESS.md), [Finder tray and cluster map spec](FINDER_MAP_SPEC.md), [device-day checklist](V2_DEVICE_DAY_TODO.md), [UX problems and screen briefs](V2_UX.md), [Orders round 4 spec](V2_ORDERS_SPEC.md) and [its delta](V2_ORDERS_DELTA.md), [picking simplification spec](V2_PICKING_SPEC.md) and [its delta](V2_PICKING_DELTA.md), [login request spec](V2_LOGIN_REQUEST_SPEC.md) and [its delta](V2_LOGIN_REQUEST_DELTA.md), [worker switch spec](V2_WORKER_SWITCH_SPEC.md) and [its delta](V2_WORKER_SWITCH_DELTA.md), [tasks spec](V2_TASKS_SPEC.md) and [its delta](V2_TASKS_DELTA.md), [Stockkeeping, Stock & finder and warehouse map spec](V2_STOCK_SPEC.md) and [its delta](V2_STOCK_DELTA.md), [warehouse map POC](WAREHOUSE_MAP_SPEC.md), [marketplace review (Tokopedia / TikTok Shop, draft, parked)](MARKETPLACE_REVIEW.md) and [its sandbox spec](MARKETPLACE_SANDBOX_SPEC.md) and [findings](MARKETPLACE_SANDBOX_FINDINGS.md) (parked, v3), [localization spec (Indonesian default)](V2_LOCALIZATION_SPEC.md) and [its delta](V2_LOCALIZATION_DELTA.md), [Shopee sync review (Q25, parked, v3)](SHOPEE_SYNC_REVIEW.md), [dev account, permissions and maintenance tools spec](DEV_SCOPE_SPEC.md) and [its delta](DEV_SCOPE_DELTA.md), [device control spec (rest of step 8)](V2_DEVICE_CONTROL_SPEC.md) and [its delta](V2_DEVICE_CONTROL_DELTA.md) | Maintainer / agents | v2 proposal (Kotlin client, Vue admin, dual contract, OTA), code verification, feasibility, signing guide; decision rounds and open questions; LAN vs domain discussion (in planning, not implemented) |
| [Archive](archive/README.md) | Maintainers | Historical reviews and decision logs (archived 2026-11-21, not maintained): code review, branch-split review and delta, stock model discussion |

The live HTTP contract is generated from code at `/docs`, `/redoc`, and
`/openapi.json`. When documentation and behavior disagree, the OpenAPI document
for the deployed version is authoritative.
