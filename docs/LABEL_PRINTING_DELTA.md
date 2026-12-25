# Item, carton and location labels: decision delta

> Decisions on [LABEL_PRINTING_SPEC.md](LABEL_PRINTING_SPEC.md) (the review) and its starter
> spec [label-printing/item-labels-spec.md](label-printing/item-labels-spec.md). One dated round
> per maintainer reply; earlier rounds are never rewritten, later rounds win.
> Precedence: **delta > plan > review > starter spec**.
>
> Ships in v2.1.0 with printing off (2026-12-22; printing waits for T22.7 and D34). Step number and P-* defaults: the next free ones when the plan is
> written (step 22 / P-304 as of 2026-12-13, after the v1 clean-up's step 21).

## Round 1 (2026-12-13)

The maintainer answered starter Q1–Q8 and review Q9–Q14, with a screenshot of the current
MS Access label form (`PRINTLabel`; reference only, to be rebuilt, not copied). Checked against
`dev` @ `9a59472`.

### What the screenshot shows

The Access form prints both labels from one screen: **PRINT** (item label) and **PRINT LABEL
BESAR** (big label = carton label). Left side, per print: SKU (dropdown), Desc, Qty, UoM, KAT
(read-only), Barcode (read-only, computed), Note ("+Tutup dll"), Qty/Dus, Qty/Pack. Right side:
the item list (IDBrng, NmBrng, DescLBL, Supp) with a search of up to five words, AND / OR.

Matched against the code:

| Form | Order Checker today |
|---|---|
| SKU (`IDBrng`) | `items.sku` |
| Desc, defaults to DescLBL (sample A's `CH41+TUTUP` is A01_009's DescLBL) | `items.desc_label`, imported from `DescLabel` (`ITEM_COLUMNS`); fall back to `item_name` (`NmBrng`) when empty |
| Qty | No column: a per-print value, prefilled from `qty_per_pack` (Q9) |
| UoM | `items.uom` |
| KAT (e.g. `OPP`) | `items.category`, imported from `KatBarang` |
| Barcode `A01_008*25*Pcs***` | Built as `SKU*Qty*UoM***`. `resolve_barcode_to_item` takes the part before the first `*` (SYSTEM_REFERENCE §7.4), so today's codes already resolve in the app and the console |
| Note (+Tutup dll) | Per print. (`items.lid_type`, from `Tutup?`, may be the source of "+TUTUP"; to confirm) |
| Qty/Dus, Qty/Pack | `items.qty_per_box` (text: `20x50`, `1`, `1000`…), `items.qty_per_pack` |
| Supp | `items.manufacturer` (`Produsen` / `Supplier`) |

### Decisions

| # | Question | Decision | Consequence |
|---|---|---|---|
| D1 | Starter Q1: item label size | **Waits for device day 3** (measure, then confirm with `~JC`). | Layout work starts from the 48 x 25 mm, 2-across default; the stock profile takes the measured values. Added to TODO.md §3 device day 3. |
| D2 | Starter Q2: what the QR encodes | The Access form's **Barcode** field: `SKU*Qty*UoM***`, e.g. `A01_008*25*Pcs***`. | The code payload is a **template**, default `{sku}*{qty}*{uom}***`, so labels stay identical to the ones already in the warehouse. No server change: the resolver already reads the SKU before the first `*`. Fields are sanitised so a `*` inside a value can't shift the SKU (a SKU never contains one). |
| D3 | Starter Q3: SKU or name biggest | **Build every option, configurable**; the maintainer picks while testing. | Templates expose text sizes and which element leads; the starter layout is one preset. |
| D4 | Starter Q4: extra carton fields | **All of them, each switchable**: packs per carton, location, Code 128, date / batch, carton n of m. | Every field is a template element with an on/off setting and a position. |
| D5 | Starter Q5: QR or 1D | The scanners read **both**; operations already scan Code 128 and QR. | Code type (QR, Code 128, both) is a per-template setting, no fallback forced. Review R4's "confirm on the MT67" is dropped. |
| D6 | Starter Q6: location label stock | **Both stocks**; the small (item) stock preferred. | Location templates for both stock profiles; the default is the small stock, one location per label, two across. |
| D7 | Starter Q7: who keeps item data | Read-only today; it **should become editable**. The Access menu is a reference, the screen is rebuilt. | A separate topic from printing (see Q16). This feature keeps per-print edits only (Desc, Qty, Note, carton fields typed on the page). |
| D8 | Starter Q8: thermal transfer or direct | **Both**: the small (item) label is thermal transfer, the big (carton) label direct thermal, on separate printers. Three printers in all; **the Epson is not used** for these labels. | Two label printers, each its own stock profile and targets (`^MTT` small, `^MTD` big). Review §6 item 4 and the starter acceptance's "document printing to the Epson" are dropped; PDF download and the PDF-to-Zebra driver path stay. |
| D9 | Review Q9: which fields | Label **Qty** is a per-print value prefilled from `qty_per_pack`, printed with `uom` (review recommendation accepted); the Qty goes into the code (D2). `whole_uom` / `whole_deno` describe the manufacturer's whole pack (carton), not the packs sold. `qty_per_box` holds mixed text (`20x50`, `1`, `1000`). | Carton label prints `qty_per_box` as stored; "packs per carton" is computed only when it is a plain number and `qty_per_pack` is set, else hidden. `whole_uom` / `whole_deno` are available as optional carton fields. These meanings are the maintainer's reading of the data, not a spec of the ERP. |
| D10 | Review Q10: print host | **Same machine** as the Compose server; printers on **USB**. | CUPS on the host; the container reaches it on the bridge only, raw queues never on the LAN (LP2). Two USB Zebras: their CUPS device URIs must name the serial number, so the queues can't swap after a replug or reboot. |
| D11 | Review Q11: `segno` | **Yes**, as a backend runtime dependency. | `uv add segno` in the build task. |
| D12 | Review Q12: who prints | Admins and `dev`, new permission accepted. | `labels.print`, granted like `warehouse.import`. |
| D13 | Review Q13: which locations | **Any stored value**. Locations and their labels are operational housekeeping; editing them in the console is backlog (TODO.md §7 "Label renaming in the console", MQ4). | Location labels list the distinct `warehouse.stocks.location` values, the cluster label as caption when mapped. |
| D14 | Review Q14: print log | **Accepted**. | A log line per job (who, label type, SKUs or locations, count, target, CUPS job id); no table. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| Q1 | Item label size | ❓ | 48 x 25 mm, 2 across, 4 mm gap | Device day 3, before the item layout is fixed |
| Q15 | Models of the two label printers, and which one the proof of concept used (it printed 100 x 150 on "the ZD230")? | ❓ | Small: ZD230t (ribbon); big: a ZD230d (direct), both 203 dpi | Before planning |
| Q16 | Item editing (D7): its own step, or part of this one? The ERP import **overwrites every item column on each run** (`_upsert` over `ITEM_COLUMNS`), so console edits would be lost unless the import stops owning those fields. | ❓ | Its own spec and step after labels; labels only read items | Before planning |
| Q17 | The three trailing `*` in `A01_008*25*Pcs***`: empty placeholders, or fields the Access form fills in some cases (Note, Qty/Dus, Qty/Pack)? Does anything else read these codes beyond our resolver? | ❓ | Always empty; reproduce as printed | Before the code template is fixed |
| Q18 | Is "+TUTUP" in Desc taken from `lid_type` (`Tutup?`) or typed into DescLBL by hand? | ❓ | Typed into DescLBL; Note is free text per print | Before the item layout is fixed |
| Q19 | Search: keep the Access form's five-word AND / OR search, or the console's existing item search (SKU or name contains)? | ❓ | Existing search, words matched AND | Before the console page |
| Q2–Q14 | Starter Q2–Q8, review Q9–Q14 | ✅ | D2–D14 | |

## Round 2 (2026-12-13)

The maintainer answered Q15–Q19. Checked against `dev` @ `9a59472`.

### Decisions

| # | Question | Decision | Consequence |
|---|---|---|---|
| D15 | Q15: printer models | Both are a plain **ZD230**, both can run thermal transfer and direct thermal; no different submodels recalled. | The mode is a **stock profile** setting (`^MTT` small roll with ribbon, `^MTD` big label), not a printer property. Two identical USB printers make the serial-number device URIs (D10) essential, plus a test print per queue in the setup notes. |
| D16 | Q16: item editing | **Part of this step.** It may tie in with receiving stock later. | Item editing joins the scope (§ "Item editing" below). The ERP import overwrites every item column on each run, so the import must learn which fields the console now owns (Q20, Q21). |
| D17 | Q17: the code's trailing fields | Unknown in the Access source; **nothing but our scanner reads these codes**, and operations already strip the extra parts. The maintainer asks whether the extra data is worth keeping for receiving, given that values can change (a manufacturer changes the carton quantity) and stockkeeping isn't complete (under 10 % of items use locations; enforcement is minimal). | Recommendation below; decision Q22. |
| D18 | Q18: Desc | It is **DescLBL** (`desc_label`), checked on the server. Access scaled its text by category to avoid overflow; ours must be **robust**: fit any text. `Tutup?` (`lid_type`) is likely obsolete. | Text fitting is per template element (shrink to a minimum size, then wrap to `max_lines`, then cut with "…" and a warning in the preview), from the text alone, never by category. `lid_type` isn't used. |
| D19 | Q19: search | **Use the console's search.** The Access five-word search was a workaround. | The page reuses the item search (`GET /items/find`: resolver hit, else SKU or name contains). No new search. |

### Recommendation for D17 (the code's payload)

Encode **the SKU only** by default (`{sku}`), and keep the Access format as a preset in the
template (`{sku}*{qty}*{uom}***`) for as long as anyone wants labels identical to the old ones.

- **Size.** Code 128 (subset B) takes 11 modules per character plus 35. `A01_008` is 112
  modules: 28 mm at 2 dots per module, which fits a 48 mm label. `A01_008*25*Pcs***` is 222
  modules: 55.5 mm, **wider than the label**; at 1 dot per module the bars are too thin to scan
  reliably at 203 dpi. A QR also grows from version 1 to version 2. The extra data costs space
  the small label doesn't have.
- **Staleness.** A quantity printed into the code is what was true at print time. After a
  manufacturer changes the carton quantity, the warehouse holds labels that disagree with the
  item master, and a scan can't tell which is right. Reading the master at scan time is always
  current; the printed text on the label still shows the old value to a person.
- **Nobody reads it.** Our resolver already drops everything after the first `*`, and
  operations strip it by hand.
- **Receiving.** No receiving flow exists yet (TODO.md §7 "What makes stock work happen", S12;
  "Stock by UOM", Q82). When one is specced and needs facts about a **specific carton** (batch,
  received date, "carton 3 of 12", the quantity it really held), encode a short **label id**
  that points to a record of that print, not the values themselves: the record can be
  corrected, the label can't. That needs a table and belongs to the receiving spec, not here.
- **Mixed labels during the change-over.** Old labels (`SKU*qty*uom***`) and new ones (`SKU`)
  both resolve, so nothing needs reprinting.

### Item editing (D16)

What the code has: the import (`services/import_service.py`) upserts every `ITEM_COLUMNS` field
on each run (`on_conflict_do_update` over all columns); it has a dry run and writes
`warehouse.import` / `warehouse.import.dry_run` to the audit log. There is no item edit API.

Working design, to confirm with Q20–Q21:

- An admin page to edit an item's label fields, reached from the Labels page (and from Stock).
  Every save is audited with before and after values (`audit_log`).
- Fields saved in the console are **owned by the console** for that item: the import skips them
  and lists, in its dry run and its report, each value it would have changed. An admin can hand
  a field back to the import. Needs one additive column on `warehouse.items` (the owned field
  names) or a small table; a migration, nothing dropped.
- `qty_per_box` stays text (the ERP's mixed values); no normalising in this step (Stock by UOM,
  Q82, is its own topic).
- The operator app and its contract are unchanged.

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| Q1 | Item label size | ❓ | 48 x 25 mm, 2 across, 4 mm gap | Device day 3 |
| Q20 | Which item fields are editable in this step? | ❓ | The ones the labels print: `desc_label`, `item_name`, `uom`, `category`, `qty_per_pack`, `qty_per_box`, `whole_uom`, `whole_deno`. Not `note` (a general ERP field; its content hasn't been checked), prices or dimensions. | Before planning |
| Q21 | Long term, is Order Checker becoming the item master (the import retired), or does the ERP workbook stay the source with console edits on top? | ❓ | Workbook stays the source; console-owned fields per item, handed back on request (above). Revisit with the rebuild. | Before planning |
| Q22 | The code's payload (D17) | ❓ | SKU only by default; Access format as a preset; a label id later, with the receiving spec | Before the code template is fixed |
| Q23 | Can new items be created in the console, or only existing ones edited? | ❓ | Edit only; new SKUs come through the import | Before planning |
| Q15–Q19 | | ✅ | D15–D19 | |

## Round 3 (2026-12-13)

The maintainer answered Q20–Q23. Checked against `dev` @ `c746bc2`.

### Decisions

| # | Question | Decision | Consequence |
|---|---|---|---|
| D20 | Q20: editable fields | **Accepted**: `desc_label`, `item_name`, `uom`, `category`, `qty_per_pack`, `qty_per_box`, `whole_uom`, `whole_deno`. | Not `note` (a general ERP field; its content hasn't been checked), prices or dimensions. |
| D21 | Q21: item master long term | Long term Order Checker **supersedes** the ERP, but that is **out of scope**. For now it runs **alongside** the ERP. | The round 2 design holds: the workbook import stays the source; fields edited in the console are owned by the console per item, skipped by the import and reported in its dry run, and can be handed back. Superseding the ERP goes to the TODO.md backlog. |
| D22 | Q22: code payload | **Accepted**: the SKU only by default; the Access format (`{sku}*{qty}*{uom}***`) as a template preset; a label id pointing to a print record comes later, with a receiving spec. | Code 128 fits the small label at 2 dots per module. Old labels keep resolving. |
| D23 | Q23: creating items | **Edit only.** New SKUs come through the import. | No create route; the edit page opens on an existing SKU. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| Q1 | Item label size | ❓ | 48 x 25 mm, 2 across, 4 mm gap | Device day 3, before the item layout is fixed (not before planning) |
| Q20–Q23 | | ✅ | D20–D23 | |

Every "before planning" question is answered. Next: the plan (step 22, P-304 onward), on the
maintainer's go-ahead.

---

## Round 4 (2026-12-19)

The maintainer's review of the built layouts in the mock console.

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D24 | Layouts per stock (D3, D6) | **Vetoed:** item on the big label, carton on the small roll, location on the big label. | One stock per type: item and location on `small`, carton on `big`. The layouts `item_big`, `carton_small` and `location_big` and their golden files are removed; `item_small` and `item_small_sku` stay as the two item options (D3). Supersedes D6's "both stocks". |
| D25 | Location label | The **name** (cluster label) as large as the location code, room for **2 lines**; the code as **QR on the right**. | `location_small`: code 7.5 mm bold, name 6.5 mm bold on up to 2 lines (shrinks to 3.5 mm before cutting), QR 13 mm on the right; Code 128 kept as an element, off. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| Q1 | Item label size | ❓ | 48 x 25 mm, 2 across, 4 mm gap | Device day 3 |
| Q24 | Caption wording on the carton label (English `UoM`, `Qty per carton`, `Carton n / m`; the Access label said `QTY per DUS`, `CATATAN`) | ❓ | English as built | Before T22.7 closes |

---

## Round 5 (2026-12-19)

The maintainer measured a real item label and chose the caption language. `feat/labels` is
rebased onto `dev` after #87 (the label package now lives in `src/domain/labels/`, its schemas in
`models/api.py`).

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D26 | Q1: item label size | **50 x 20 mm**, 2 across, **3 mm gap** between the columns (measured on the real roll). | `stocks.json` `small`: 50 x 20, gap 3, row 103 mm (`^PW824`, `^LL160`; the ZD230 prints up to 104 mm). `item_small`, `item_small_sku` and `location_small` redrawn for 20 mm: QR 12 mm on the right, text 33 mm wide. The `~JC` calibration and test prints stay in T22.7. |
| D27 | Q24: caption language | **Indonesian by default.** | Carton captions: `Satuan`, `Isi per dus`, `Isi per pack`, `Pack per dus`, `Kemasan utuh`, `Lokasi`, `Catatan:`, `Diterima`, `Batch`, `Dus n / m`. `QTY` on the item label stays (as on the Access label). Captions remain editable per layout. |

### Open questions

None. T22.7 (real prints on both Zebras, scans on the floor) waits for device day 3.

---

## Round 6 (2026-12-19)

The maintainer's review of the 50 x 20 mm layouts and the carton label.

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D28 | Hierarchy and the note | **The item name leads** (larger, bold), **the SKU is smaller** (not bold) on `item_small_sku` and the carton label. **The note is larger and bold** on every label, so a `+tutup` (lid) isn't missed. Carton: **no batch**; the date is the **print date**, `Dicetak 19 Des 2026`; `Catatan` bold; `Lokasi: {name} · {code}` (the middle dot prints on all three outputs). | `templates.json` redrawn; the date is filled by the server (business time), no longer typed on the page; `location_name` / `location_label` fields from the warehouse map. |
| D29 | Location label | **Name large, up to 2 lines; the code below, smaller.** The maintainer asked whether the code can follow the name instead of a fixed place. | Yes: a text element may name another with `below` (and a `gap`); it moves up when that one takes fewer lines and keeps its configured `y` as the lowest place. With no name on the map, `unless` shows the code large instead. Both settings are generic, so any layout can use them. |

### Open questions

None.

---

## Round 7 (2026-12-19)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D30 | `item_small` (name first) | The **SKU smaller** (3 mm, not bold, bottom right); the quantity **bare** (`25 Pcs`, no `QTY`), **larger** (4 mm, bold) and right **under the name** with `below`. | The quantity moves up when the name takes one line. `item_small_sku` keeps `QTY {qty} {uom}` as it was. |

### Open questions

None.

---

## Round 8 (2026-12-19)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D31 | `item_small` quantity | **Not bold** (4 mm, bare `25 Pcs`, below the name). | Supersedes the "bold" in D30. |
| D32 | Layouts | **The latest layouts are accepted** (`item_small`, `item_small_sku`, `carton_big`, `location_small` as in rounds 4–8). | T22.1 accepted and archived (IMPLEMENTATION_PLAN archive 2026-12-19); real prints and scans stay in T22.7. |

### Open questions

None.


---

## Round 9 (2026-12-21)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D33 | The LAN (supersedes D10's "raw queues never on the LAN", review R10, LP2) | **The label printers stay shared on the LAN**: other devices print to them. CUPS on the same host, as D10. | OPERATIONS "Label printers" steps 2–4: the `<Location>` blocks allow `@LOCAL` as well as the host and the container bridge; firewalld opens `ipp` and `mdns` in the LAN zone. Anyone on the LAN can send raw ZPL to `labels_small` / `labels_big` (accepted). |
| D34 | `LABEL_PRINT=cups` | **Waits for the marketplace label check**: first find out whether the marketplace APIs generate the shipping label themselves, in the sandbox only ([SHIPPING_LABELS_SPEC.md](SHIPPING_LABELS_SPEC.md) §4). | TODO.md §3 (beside T22.7). Preview and download (`off`) are unaffected; T22.7 stays open until then. |

### Open questions

None new here; the shipping-label questions are in SHIPPING_LABELS_SPEC §6.

---

## Round 10 (2026-12-25)

The maintainer's new floor plan, and printing set up now.

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D35 | The new layout | The maintainer's new plan (one sheet, terrace and floors 1–4) replaces the old `Layout.xlsx`. **New location codes**, floor digit + letter (`2G`), accepted with their Indonesian names and the A4 page; the old codes (`101`, `203`…) end, the warehouse is cleaned up and starts new. | 33 clusters. E, I, L and O are never used (`3E01` becomes a number in Excel; I and O read as 1 and 0; `3L` as "L3"). Codes, names and the outline live in `tools/warehouse-layout/` (`Layout.xlsx`, `AREAS` in `layout_source.py`); the app's files and the printed map are made from them. The left side of the plan is the front of the building. |
| D36 | The Epson (amends D8) | **The Epson L120 prints the A4 warehouse map**, from the Labels page. **Labels stay on the Zebras.** | Queue `epson` (driver queue, PDF, A4, true size), `GET /admin/labels/map`, `POST /admin/labels/map/print`; two pages: left wall as drawn, right wall with each floor turned 180° and the text upright. The file is `denah-gudang-a4.pdf` in the warehouse volume. |
| D37 | Must names be unique? | Asked whether only the codes have to be. **It was decided: both** (V2_STOCK_DELTA round 9, MQ11c): a typed name stands for its code, in the app and the console. Kept. | A name used on several floors gets its floor in the app and on location labels (*Area Lift Lt. 2*); the printed map shows it without, since the floor is beside it. Relaxing it would need a new app version first: 3.2.0 and older send the first match. |
| D38 | Location labels for empty places (extends D13) | The list also offers the map's locations that hold no stock. | Labels for the new layout can be printed and stuck on before the stock moves in. |
| D39 | `LABEL_PRINT=cups` (supersedes D34) | **Printing is set up now**; the marketplace shipping labels are pushed back and no longer hold it up. | T22.7 is next, with the Epson. SHIPPING_LABELS_SPEC §4 (sandbox check) keeps its place for later. |

### Open questions

None.

---

## Round 11 (2026-12-25)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D40 | Location label (supersedes the order and sizes of D25, D29) | With the new short codes: **the code on top, medium** (larger than before); **the name uses the rest**, its size adjusted. | `location_small`: code 6.5 mm bold (was 4 mm), name below it up to 6 mm (never larger than the code) on 1–2 lines of even length. A text element may have a box height `h`: the largest text that fills it, rather than one line shrunk to fit. QR unchanged. |

### Open questions

The maintainer's look at the new layout ("try").

---

## Round 12 (2026-12-25)

### Correction

The reason given for leaving `warehouse.items.note` alone (Q20, D20, spec §2.1 and R7) was wrong
and is corrected in place at the maintainer's request; the decisions are unchanged. The column is
filled from the items sheet's own `Note` (`ITEM_COLUMNS`); `get_bom_headers()` only reads it beside
each BOM root. A label note is typed per print, as on the Access form.

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D41 | A saved label note (extends D7, D20) | **A new column for the label note: accepted.** | `warehouse.items.label_note` (nullable text, migration `f1c6d8b2a4e7`), edited in the item dialog, audited `item.edit`. It is a **default**: it fills the Note box on the Labels page, where it can be changed or cleared for that print without changing the item. The workbook has no such column, so the import never touches it and it has no console ownership or hand-back. `warehouse.items.note` stays unread and unwritten by labels. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| Q25 | How large should the SKU text be on the item label, with the 13.5 mm QR kept? | ❓ | 3 mm, as accepted (D30) | Before T22.7 closes |

---

## Round 13 (2026-12-25)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D42 | `item_small` texts (Q25; supersedes the SKU size of D30 and the quantity size of D30–D31) | **SKU in the same place, larger and bold. The name wraps as on the location label, at most 2 lines. The quantity is the same size as the name. The note takes the rest of the space** and stays recognizable under a two-line name and the quantity. | SKU 3.3 mm bold (the QR keeps its 13.5 mm). Name with a box height `h` (D40): two larger even lines rather than one shrunk line, up to 4 mm. New text settings: `size_of` (quantity: the size the name was printed at; still not bold) and `left_of` (the note ends 1 mm before the SKU, however long that is). The note follows the quantity down to the label's edge: up to 4 mm on 1–2 lines, 3 mm under three 4 mm lines, at least 2.4 mm, then cut with a warning. `item_small_sku` and the carton label are unchanged. |

### Open questions

None new. Q25 is ✅ decided (D42).

---

## Round 14 (2026-12-25)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D43 | Text handling (supersedes the "shrink, then wrap" order of D18, P-308) | **One handler for every label**, per the code rules. | `fit()` has a single path: the largest size whose even lines fill the box; words are broken, then text is cut, only when nothing else fits. `h` is optional everywhere (default: `max_lines` lines at `size`). It now also serves the names of `item_small_sku` and `carton_big` and the carton's location and note; the carton's note, like the item label's, takes the rest of its space (up to 6 mm, was 4.5). A location's "name · code" never breaks at the dot. `item_small_sku` keeps its quantity and one-line note side by side: with the SKU on top there is no height for them below a two-line name. |

### Open questions

None.
