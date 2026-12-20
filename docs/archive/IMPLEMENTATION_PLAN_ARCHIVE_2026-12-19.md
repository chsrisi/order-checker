# Implementation plan archive: step 22 tasks; step 21 closed

> **Archived 2026-12-19** (IMPLEMENTATION_PLAN archive 3 of the new scheme, on `feat/labels`).
> Step 22 (item, carton and location labels) tasks as the maintainer accepts them; the step's
> intro and planning defaults P-304–P-313 stay in the plan until its last task leaves. Text as it
> stood in the plan; the decisions are in [LABEL_PRINTING_DELTA.md](../LABEL_PRINTING_DELTA.md).
> A historical record, not maintained. Step 21's close-out (from `chore/t21.5-old-names`) follows
> the step 22 part.

## Tracker rows

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T22.1 | done (accepted 2026-12-19) | `backend/src/domain/labels/` (model, config, fitting, payloads, SVG / PDF / ZPL), shipped templates and stocks, `segno`, golden tests; backend 2.1.0; SYSTEM_REFERENCE §7.12. | Accepted 2026-12-19 (layouts of LABEL_PRINTING_DELTA rounds 4–8). |
| T22.5 | done (accepted 2026-12-19) | `views/LabelsView.vue` at `/warehouse/labels` (Warehouse group, `labels.print`), `stores/labels.ts`, `lib/labels.ts`, `components/labels/` (entries, settings); EN and ID; console 0.5.0; both widths checked against a local backend (2026-12-13); UX.md §3.7. | Accepted 2026-12-19: kind tabs, preview and output on top, then Add, the full-width table and the closed *Label settings*. |
| T22.6 | done (accepted 2026-12-19) | `components/labels/ItemEditDialog.vue` (from the Labels page and Stock's item card, `warehouse.import`; the eight fields, *console's* marks, hand back), `lib/itemEdit.ts`. | Accepted 2026-12-19 (UX at both widths). |

## Tasks

**T22.1 Label core**
- Goal: the three label types render to SVG, PDF and ZPL from one layout.
- Refs: spec §2.1, R3, R6–R8; delta D2–D6, D9, D18, D22; P-305–P-308, P-313; starter spec §3–§5;
  PoC `labels.py`.
- Change: `backend/src/domain/labels/` (model, fitting, renderers, `templates.json`, `stocks.json`), QR
  through `segno` (`uv add segno`, D11), Code 128 from the PoC; item label fields (Desc =
  `desc_label`, else `item_name`; Qty prefilled from `qty_per_pack`; `uom`; SKU; optional
  `category` and note), carton fields (all of D4, each switchable; packs per carton only when
  `qty_per_box` is a plain number and `qty_per_pack` is set, D9), location fields (value as
  stored, cluster label as caption). Two across: one ZPL block per row, the right label shifted
  by width + gap; an odd count leaves the last blank or copies it (template setting). Backend
  version per P-304.
- Tests: golden SVG / ZPL for each type on both stocks; text fitting (short, long, very long,
  non-ASCII names); payload presets; a `*` in a value refused; sanitising; packs per carton with
  `20x50`, `1`, `1000`, empty.
- Docs: SYSTEM_REFERENCE (new "Labels" section).
- Accept: definition of done; the maintainer looks at the golden SVGs.

**T22.5 Console Labels page**
- Goal: pick, preview, adjust and print labels in the console.
- Refs: spec R5; delta D3–D6, D19; P-304–P-307; UX.md §1.3.
- Change: `views/LabelsView.vue` at `/warehouse/labels` in the Warehouse group after Import
  (`nav.ts`, permission `labels.print`, so the WMS overview lists it); label type and stock;
  items by search (several SKUs, per-print Desc, Qty, note, carton fields) or locations (list,
  filter by cluster); true-size SVG preview with outlines and the two-across view; settings
  panel on a copy of the template and stock, "Download JSON"; output: print (copies), download
  PDF, show ZPL; queue state. Lists in `FrozenPage`. Strings in EN and ID. Console version per
  P-304.
- Tests: Vitest for the page's state (selection, overrides, payload preview), `check:api`.
- Docs: UX.md (the page at both widths).
- Accept: typecheck, lint, Vitest, build, `check:api` green; both widths checked; the
  maintainer's UX acceptance.

**T22.6 Console item editing**
- Goal: edit an item's label fields where labels are made.
- Refs: T22.4; delta D20, D23.
- Change: an edit dialog from the Labels page and from Stock's item card: the eight fields, the
  ones the console owns marked, "hand back to the import" per field.
- Tests: Vitest (save, owned marks, hand-back).
- Docs: UX.md.
- Accept: as T22.5.

---

## Step 21 closed (the v1 clean-up)

> **Archived 2026-12-19** (on `chore/t21.5-old-names`). Step 21's intro, its planning defaults
> P-298–P-303 and its last task T21.5 (the old v3 "shopee" order names), done once the maintainer
> reported every scanner on 3.0.0 or later and v2.0.0 deployed with app 3.1.0 published
> (2026-12-19). Text as it stood in the plan, with links pointing inside `docs/archive/`; the
> decisions are in [V1_CLEANUP_DELTA.md](V1_CLEANUP_DELTA.md) (round 3 closes it). T21.1–T21.4 are
> in the [2026-12-13 archive](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md). A historical record, not
> maintained.

### Tracker row

| Task | Status | Built so far | What is left |
|---|---|---|---|
| T21.5 | done (2026-12-19) | Wave C: the old v3 names removed (backend 2.1.0, console 0.4.1 types). P-302 checked by the maintainer the same day. | Nothing; ships with the next backend release. |

### The step as it stood in the plan

### Step 21: v1 clean-up

[V1_CLEANUP_SPEC.md](V1_CLEANUP_SPEC.md) and [V1_CLEANUP_DELTA.md](V1_CLEANUP_DELTA.md) round 1,
checked against `dev` at `9a59472` (v1.0.0 deployed, stage 6 done). Removes what v1 left: the v1
operator API and its Flutter client, the Flutter admin (the console moves to `/`), the v1 shape of
the picks table, and the versioning leftovers; the old v3 names wait for every scanner to run
3.0.0 (T21.5). T21.1–T21.4 land on `chore/v1-cleanup` and go to `dev` as one PR and one release,
each task on the maintainer's go-ahead; T21.5 follows in a later release.

Planning defaults:

- **P-298** Versions (spec F7, delta): backend **2.0.0** (routes removed), scanner app **3.1.0** /
  versionCode 12 (T21.4). The console stays **0.4.0**: already raised for steps 19–20 and
  unreleased, and step 21 ships in the same release (the bump rule; corrected 2026-12-13, was
  0.5.0).
- **P-299** What stays at the root (Q3): `/auth/admin`, `/auth/refresh`, `/auth/logout`,
  `/auth/ws-token`, `/meta`, `/items/find`, `/outbound/close`, `/shopee/reset-cache-state`, `/ws`.
  `/ws` accepts console accounts only (permission `console`); anyone else's ticket is refused at
  the handshake like an invalid one. Everything else at the root that only v1 used goes (spec F2),
  JWKS included (Q9).
- **P-300** The console at `/` (Q4, Q5): Vite `base` `/`, nginx serves the console's `index.html`
  for every non-API path; `/console` and `/console/*` answer 301 to the same path without the
  prefix for this release (bookmarks, the TikTok Redirect URL hint), removed in a later one. The
  image keeps nginx and the console; the Flutter build stage goes. *Classic admin* leaves the
  account menu.
- **P-301 (revised 2026-12-13, built):** `order_sn NOT NULL` can't hold: task picks (T9.1,
  after R1.4) have no order. Instead CHECK exactly one of `order_sn` / `task_line_id` and a
  partial unique index on `(order_sn, sku)`. **No renames** (V1_CLEANUP_DELTA round 2): the
  table holds task picks too, and the scanner app 3.0.0 reads `pick_item_entries_update` on
  `/v2/ws` (contract v2). The renames in the planned text below are void.
- **P-301** (as planned) Picking migration (Q7, Q10, V2_PICKING_DELTA R1.4): rename `pick_item_entries` →
  `order_picks`; `order_sn` NOT NULL (the migration fails, changing nothing, if any row has NULL:
  Q7 counted 0); rows with the same `(order_sn, sku)` merge into the oldest (quantities added,
  stock allocations moved to it) only when owner and task line agree, otherwise the migration
  stops and names them; then unique `(order_sn, sku)`. Downgrade restores the name and drops the
  constraints (merged rows stay merged). The frame becomes `order_picks_update`.
- **P-302** T21.5 starts when the console's Devices page shows every active scanner on
  versionCode 11 or later (delta Q6); until then the old names keep answering.
- **P-303** `api_version` stays in `/meta` and `/v2/meta` as an alias of `server_version` (Q8),
  documented as permanent; `config.API_VERSION` goes and the dev override's environment name
  becomes `SERVER_VERSION` (`API_VERSION` still read, with a warning, for one release).

T21.1–T21.4 are done and accepted (2026-12-13), archived in
[IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md](IMPLEMENTATION_PLAN_ARCHIVE_2026-12-13.md).
The step's intro, defaults, spec and delta stay until T21.5 is done.

**T21.5 Wave C: the old v3 names** (done 2026-12-19: P-302 checked by the maintainer)
- Goal: the old names gone.
- Refs: T18.3, P-283, P-302, delta Q6.
- Change: `routers/old_names.py` and its 10 routes, `OLD_FRAME_NAMES`, the `/ws` command
  `get_shopee_orders`; `client_v2.json` loses the old paths (the one allowed shrink of contract
  v2, recorded in the delta). Backend 2.1.0 or with the release it lands in.
- Tests: the old paths answer 404; no `shopee_orders_update` frame is sent.
- Accept: definition of done; P-302's check by the maintainer.

Dependencies: T21.1 → T21.2 → T21.3 (the Flutter admin reads the old frame); T21.4 independent;
T21.5 after P-302.
