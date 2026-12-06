# Console UX follow-ups: decision delta

> **Archived 2026-12-06**: step 15 closed (CONSOLE_UX_DELTA round 2), released in v0.9.0. A
> historical record, not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md)
> and [V2_UX.md](../V2_UX.md) §2.5, §2.12.

Decisions on `docs/CONSOLE_UX_SPEC.md` (checked against `dev` at `d533752`). Precedence:
**this delta > IMPLEMENTATION_PLAN step 15 > the spec**. Later rounds win; earlier rounds are
never rewritten.

## Round 1 (2026-12-05)

The maintainer accepted every recommendation (WC1–WC6, OJ1–OJ5) and pinned the UX acceptance
of the built result for later (TODO.md).

### Decisions

| Ref | Decision |
|---|---|
| WC1 | Colour from a username hash, with a deterministic tie-break over the sorted worker list: no clashes up to 12 workers, nothing stored; a colour may change when a worker is added or deleted |
| WC2 | 12 colours, each with a light and a dark variant; 3:1 against the card background; clear of the status colours |
| WC3 | Order card: 4 px left line plus a dot by the name. Dot by the name on Tasks section headers, Outbound scan rows, Workers. History: dot only |
| WC4 | Unclaimed cards: no line, the grey background stays |
| WC5 | Android app: no change |
| WC6 | An owner not in the worker list (deleted worker, old History rows): plain hash, no tie-break |
| OJ1 | An order hidden by filters: the filters that hide it are cleared, with a toast |
| OJ2 | Highlight: primary-colour outline fading over ~2 s; none of the motion with `prefers-reduced-motion` |
| OJ3 | Not on Ongoing: History with that search, plus a message |
| OJ4 | Dashboard and Changes-tab order links stay on History |
| OJ5 | Mobile Tasks cards: the whole card is the link |

### Consequences

- Frontend only (`frontend/admin-web`): no backend, API, migration or operator-contract change.
- Planned as step 15 (T15.1 worker colours, T15.2 order jump), independent of each other.
- A new deep link `/orders?sn=<order_sn>` next to `?find=`; documented in SYSTEM_REFERENCE.

### Open questions

| Ref | State | Question | Working default | Needed by |
|---|---|---|---|---|
| WC1–WC6 | ✅ | see above | — | — |
| OJ1–OJ5 | ✅ | see above | — | — |
| UX-A | 📌 | UX acceptance of the built step 15 | pinned for later (TODO.md §2.4) | after T15.1/T15.2 are built |

## Round 2 (2026-12-06, after the v0.9.0 deploy)

### Decisions

| Ref | Decision |
|---|---|
| UX-A | Step 15 accepted: worker colours (T15.1) and the order jump (T15.2), after the v0.9.0 deploy and its smoke test. |

### Consequences

- Step 15 is done; this spec and delta moved to `docs/archive/` (2026-12-06).

### Open questions

| Ref | State | Question | Working default | Needed by |
|---|---|---|---|---|
| UX-A | ✅ | accepted 2026-12-06 | — | — |
