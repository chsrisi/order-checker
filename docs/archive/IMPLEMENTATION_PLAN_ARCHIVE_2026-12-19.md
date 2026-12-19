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

