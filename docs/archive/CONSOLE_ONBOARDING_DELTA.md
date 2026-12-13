# Console onboarding pages and a new Dashboard: decisions

> **Archived 2026-12-13.** Step 20 is built and accepted (IMPLEMENTATION_PLAN archive
> [2026-12-13](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md)); current behaviour is in
> [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) and [UX.md](../UX.md). A historical record, not
> maintained.


Decisions on [CONSOLE_ONBOARDING_SPEC.md](CONSOLE_ONBOARDING_SPEC.md), one round per maintainer
reply. Later rounds win over earlier ones; this file wins over the spec (delta > plan > spec).

## Round 1 (2026-12-13): every question answered

| # | Decision | Status |
|---|---|---|
| Q1 | The page is **Overview** (ID *Ringkasan*), not *Onboarding*; title *Overview · Order Checker* | ✅ |
| Q2 | Paths `/overview/oc`, `/overview/wms`, `/overview/crm`, `/overview/admin` | ✅ |
| Q3 | **First in each group** in the sidebar | ✅ |
| Q4 | The contents per app as in the spec §3.2 | ✅ |
| Q5 | The Dashboard as in §3.3: the device grid (to Admin's overview) and *Go to* leave | ✅ |
| Q6 | CRM: the **overview alone** (the parked note); *Customers* returns with CRM | ✅ |
| Q7 | Dev pages keep lighting the Admin tile; Admin's overview covers Administration only | ✅ |
| Q8 | *Workers logged in* and *changes today* are **not in the first version**: backlog (TODO.md §7) | ✅ |
| Q9 | A *Pages* block with one line per page; Claude drafts EN/ID, the maintainer edits | ✅ |
| Q10 | **Console 0.4.0**, and everything lands on `feat/console-compact` as **one PR** with step 19 | ✅ |

Consequences:

- The plan is step 20 (IMPLEMENTATION_PLAN §3, P-294 to P-297), four tasks, each on the
  maintainer's go-ahead. No backend change: every number comes from a store the console has.
- The console is 0.4.0 already (bumped with the Lora font, 2026-12-13); step 20 keeps it.
- The step 19 PR becomes the step 19 + 20 PR; the acceptance of both can be one round on the
  monitor and a phone.
- The draft page lines (Q9) come with T20.1; the maintainer's edits go into a later round here.

## Round 2 (2026-12-13): accepted, closed

The maintainer accepted step 20 (T20.1–T20.4) together with step 19.

| # | Decision | Status |
|---|---|---|
| R2.1 | Step 20 accepted, the page lines (Q9) as drafted; spec and delta to the archive, step 20 closed | ✅ |
| Q8 | *Workers logged in* and *changes today* stay in the backlog (TODO.md §7) | 📌 |

## Open questions

None.
