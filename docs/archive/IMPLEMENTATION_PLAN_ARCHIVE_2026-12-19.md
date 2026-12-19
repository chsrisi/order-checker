# Implementation plan archive: step 22 tasks

> **Archived 2026-12-19** (IMPLEMENTATION_PLAN archive 3 of the new scheme, on `feat/labels`).
> Step 22 (item, carton and location labels) tasks as the maintainer accepts them; the step's
> intro and planning defaults P-304–P-313 stay in the plan until its last task leaves. Text as it
> stood in the plan; the decisions are in [LABEL_PRINTING_DELTA.md](../LABEL_PRINTING_DELTA.md).
> A historical record, not maintained.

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
