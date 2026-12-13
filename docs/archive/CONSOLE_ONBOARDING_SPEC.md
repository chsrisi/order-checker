# Console onboarding pages and a new Dashboard: spec

> **Archived 2026-12-13.** Step 20 is built and accepted (IMPLEMENTATION_PLAN archive
> [2026-12-13](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md)); current behaviour is in
> [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md) and [UX.md](../UX.md). A historical record, not
> maintained.


> **Decisions in [CONSOLE_ONBOARDING_DELTA.md](CONSOLE_ONBOARDING_DELTA.md), which wins over this
> file.** Round 1 (2026-12-13): every question answered; the page is *Overview*; planned as
> step 20 (IMPLEMENTATION_PLAN §3).

**For:** Claude Code and the maintainer. **Status:** spec (planning flow step 1): findings, a
proposal and questions. No code changes. Decisions go to `CONSOLE_ONBOARDING_DELTA.md` (created
with the first reply), which then wins over this file.
**Checked against:** branch `feat/console-compact` at `7b5c3a0` (step 19 with T19.7, the title
bar with the app switcher), on 2026-12-13. Nothing of it is merged to `dev` yet.

The maintainer's request (2026-12-13):

1. An **onboarding** page for each category (app), a more specific version of the Dashboard.
2. The **Dashboard** updated to be more helpful, now that the onboarding pages exist.
3. A **category click** (the app tiles in the top bar) opens that category's onboarding page.
4. **Admin:** its onboarding covers the Administration group only; the Dev pages stay pages of
   their own.

Already done on the branch, outside this spec (T19.7): the browser title (*Bakingholic Console*
on the Dashboard, *[page] · [app]* elsewhere, *(dev)* off production); CRM shows only
*Customers* (parked), visible to admins too.

---

## 1. Summary

Each app gets one onboarding page, first in its group: what that app needs from somebody now,
its few numbers, and the way into its pages. The Dashboard stops carrying details (the device
grid moves to Admin) and becomes the cross-app view: what needs action now, then one card per
app linking to its onboarding page. The data is almost all in the console already (live frames
and stores), so the first version needs no new endpoint; two numbers would need one (§4, Q8).
Recommended: four steps (shared page frame and routes; Order Checker and Admin; WMS and CRM; the
new Dashboard).

## 2. What exists today (verified in the code)

- **Apps and groups** (`src/nav.ts`, T19.7): Administration and Dev → Admin; Operations → Order
  Checker; Warehouse → WMS; CRM → CRM. The Dashboard and Server belong to all apps.
- **App tiles** (`AppShell.vue`): a tile is a link to its app's first page the account may open
  (`appHome`): Order Checker → Orders, WMS → Stock & finder, CRM → Customers (parked
  placeholder), Admin → Workers. Request 3 changes the target.
- **Dashboard** (`views/DashboardView.vue`, 77 lines): login requests (`LoginRequests`), a
  *Blocked tasks* alert with *Open*, the **device grid** (online count, one `DeviceCard` each
  with its actions and dialogs), and *Go to* shortcuts (Workers, Devices, Orders, Tasks,
  Warehouse). Its own comment: "Shortcuts only for now (V2_DELTA Q36); dashboard actions are a
  later iteration."
- **Signals the console already has** (stores; live frames keep them current):

  | App | Store / frame | What it gives |
  |---|---|---|
  | Order Checker | `orders` (`orders_update`) | ongoing orders, picks, scans, ticked/packed, `syncing` |
  | Order Checker | `orderAttention` | open sync issues, lines with no item, connection warnings (devs), order count |
  | Order Checker | `tasks` (`tasks_update`) | open and blocked tasks, closed in the last week |
  | Order Checker | order fields (T19.3) | ship-by time, `after_cutoff`, instant / same day |
  | WMS | `stock` (`stocks_update`) | the stock snapshot |
  | WMS | `unrecorded` | parts that sell without a location, and coverage (loaded on demand) |
  | Admin | `loginRequests`, `devices`, `workers` | waiting approvals, devices (online, status), workers |
  | Admin | `shopeeIp` (`shopee_ip_update`) | Shopee refusing the server IP |
  | Admin (Dev) | `shopeeConnection`, `tiktokConnection` | the marketplace connections (dev only) |

- **Permissions:** pages and actions show by permission, never by role name (`stores/account`).
  Admins and devs both reach the Dashboard; Dev pages need dev-only permissions.

## 3. Proposal

### 3.1 The onboarding page (all apps)

- One page per app, **first in its group** in the sidebar, the app's tile opens it, and the
  browser title reads *[label] · [app]*.
- Top to bottom, one frame for all four (like the marketplace cards): **Needs you now** (alerts
  with a button to the place that fixes them; nothing when all is well), **Numbers** (three to
  six figures, each a link to the filtered page), **Pages** (the group's pages with one line on
  what each is for: the "onboarding" part for a new admin).
- Live like the pages it summarises (the same stores); phone: the same blocks stacked.

### 3.2 Per app

- **Order Checker** (Operations): needs you: blocked tasks, orders needing attention
  (`orderAttention`), late orders (past ship-by), the sync stopped (Shopee token or IP). Numbers:
  ongoing orders, due today, instant / same day, after the cutoff, being picked, packed and not
  closed. Pages: Orders, Tasks.
- **WMS** (Warehouse): needs you: parts selling without a location (top few). Numbers: coverage
  (recorded share), items in stock, changes today. Pages: Stock & finder, Import.
- **CRM:** the parked note (no release planned) and the Customers placeholder; no numbers.
- **Admin** (Administration only, request 4): needs you: login requests (approve here), devices
  waiting for approval, Shopee refusing the IP. Numbers: devices online of total, workers,
  workers logged in. The **device grid moves here** from the Dashboard. Pages: Workers, Devices,
  Settings. The Dev group keeps its pages and gets no onboarding.

### 3.3 The new Dashboard

- **Needs you now** across apps, most urgent first (login requests, blocked tasks, the sync
  stopped, orders needing attention, late orders), each with its button; one line when nothing
  does.
- **One card per app**: its tile and name, its two or three main numbers, and *Open* to its
  onboarding page (CRM's card says parked). Cards follow the account's permissions.
- The device grid and the *Go to* shortcuts leave (Admin onboarding and the app cards replace
  them).

## 4. Findings

- **F1** The tile target is one line in `nav.ts` (`appHome`): it becomes the app's onboarding
  page. A tile for an app whose onboarding the account may not open falls back to today's rule.
- **F2** Dev pages light the Admin tile, but Admin's onboarding leaves them out (request 4). A
  dev on *Logs* who clicks *Admin* lands on Administration's onboarding.
- **F3** The Dashboard's device actions and dialogs (`useDeviceActions`) move with the grid; the
  Devices page already has the same actions.
- **F4** Late and due-today counts come from the ship-by time already on each order (T19.3).
- **F5** Two numbers have no source in the console yet: *workers logged in* (the workers list
  has no session state) and *changes today* in WMS (the Changes tab loads its own list). Either
  a small endpoint each, or leave them out of the first version (Q8).
- **F6** CRM has no data; its onboarding is the parked note. With only *Customers* (also a
  placeholder), the group would have two placeholders (Q6).

## 5. Questions

Each has a recommendation; the plan is written once the "before planning" ones are answered.

| # | Question | Recommendation | Needed |
|---|---|---|---|
| Q1 | The page's name in the sidebar and title: *Onboarding*, *Overview*, or the app's name? | *Overview* (ID *Ringkasan*): "onboarding" reads as first-time setup; the page is used daily. Title *Overview · Order Checker*. | before planning |
| Q2 | Paths? | `/overview/oc`, `/overview/wms`, `/overview/crm`, `/overview/admin` (no clash with today's `/warehouse` for Stock). | before planning |
| Q3 | First in its group, or above the groups (one *Overview* entry that follows the app)? | First in each group: the sidebar stays a plain list. | before planning |
| Q4 | The contents per app (§3.2): right numbers and alerts? | As in §3.2; the maintainer adds or drops. | before planning |
| Q5 | The Dashboard (§3.3): device grid and *Go to* leave? | Yes; the grid moves to Admin's overview. | before planning |
| Q6 | CRM: an overview page plus the Customers placeholder, or the overview alone? | The overview alone (the parked note); *Customers* returns with CRM. | before planning |
| Q7 | Dev pages: keep lighting the Admin tile? | Yes (they are admin tooling); only the overview leaves them out. | before planning |
| Q8 | *Workers logged in* and *changes today*: new endpoints, or not in the first version? | Not in the first version; add later if missed. | before planning |
| Q9 | A *Pages* block with one line per page (the onboarding text): wanted, and who writes the lines? | Yes; Claude drafts EN/ID, the maintainer edits in the delta. | before step 2 |
| Q10 | Version: a console minor (0.4.0) on its own branch after step 19 merges, or on this branch? | Its own branch after step 19's PR, console 0.4.0. | before step 1 |

## 6. Steps (once answered)

1. The overview frame (`OverviewPage` with the three blocks), the four routes and nav entries,
   tile targets, browser titles; empty blocks.
2. Order Checker and Admin overviews (the device grid moves).
3. WMS and CRM overviews.
4. The new Dashboard; docs (UX.md §3, SYSTEM_REFERENCE §12.3); every page at 1600×750 and 390 px.
