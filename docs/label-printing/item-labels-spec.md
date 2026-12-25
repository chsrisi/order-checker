# Item, carton and location labels: starter spec

**For:** Claude Code, working in the Order Checker repos (FastAPI backend; Kotlin operator app if a
scan flow is touched).
**Status:** starter spec, 2026-12-13. Captures the intent, the sample labels and the lessons from
the label-printing proof of concept. **The maintainer will continue the planning in Claude Code:**
treat every layout number here as a first draft, check the repos first (§9), and turn the open
questions (§11) into decisions before building.

Related docs:

| Doc | Why it matters here |
|---|---|
| `LABEL_PRINTING_FINDINGS.md` | Proof of concept for headless printing (CUPS on Fedora, Zebra ZD230 + Epson L120). Findings LP1–LP10 apply. |
| Label server PoC (`label-server.zip`: `server.py`, `labels.py`) | Working reference for "one layout, several renderers" and printing through `lp`. |
| `warehouse-map-spec.md` | Bin codes (`A-01-02`), bin prefix → room, `warehouse-layout.json`. Source for location labels. |
| `MARKETPLACE_SANDBOX_SPEC.md` §5.4 | Barcode rules. New barcodes here must not collide with marketplace label codes. |

---

## 1. What this is

Three label types, generated from data instead of drawn by hand in Word/Excel:

| Label | Stock | Goes on | Main code | Today |
|---|---|---|---|---|
| **Item label** | 100 mm wide roll, **2 labels side by side**, short length (exact size unknown, §11 Q1). Thermal transfer. | Each item / pack | QR (SKU) | Made by hand, see sample A |
| **Carton label** | 100 x 150 mm, thermal transfer | Each carton (*dus*) holding many items | QR (SKU) | Made by hand, see sample B |
| **Location label** | To decide (§11 Q6) | Rack / bin | Bin code, Code 128 and/or QR | Doesn't exist yet |

Plus a **preview page** for testing: pick a label type and data, see the label, adjust settings,
print to the Zebra (ZPL) or as a document (PDF to any CUPS queue, or download).

## 2. Sample labels (current, hand-made)

**Sample A, item label** (two identical labels across the roll):

```
+---------------------------+  +---------------------------+
| CH41+TUTUP          [QR]  |  | CH41+TUTUP          [QR]  |
| QTY:  25  Pcs             |  | QTY:  25  Pcs             |
|                 A01_009   |  |                 A01_009   |
+---------------------------+  +---------------------------+
```

- Item name (largest text), quantity in the pack + unit, SKU code (`A01_009`), QR.
- What the QR encodes is unknown (§11 Q2); assume the SKU.

**Sample B, carton label** (100 x 150 mm):

```
+-------------------------------------+
| SKU : G07_023                [QR]   |
| Paper Box BH1375                    |
|                                     |
| UoM            : Pcs                |
| QTY per DUS    : 1000               |
| QTY per PACK   : 50                 |
| CATATAN        :                    |
|                                     |
|          (~60% of the label empty)  |
+-------------------------------------+
```

- SKU, item name, unit of measure, quantity per carton, quantity per pack, a free note
  (*catatan*), small QR.
- SKU formats seen: `G07_023`, `A01_009` (letter, 2 digits, underscore, 3 digits). The repo's mock
  data uses other SKUs (`MUG-WHT-350`); check what the real item master uses.

## 3. Layout proposals (first drafts, to refine)

Units are mm; origin top-left of one label. All sizes come from a **stock profile** (§5), so these
numbers are defaults, not constants.

### 3.1 Item label (assume 48 x 25 mm per label, 2 across, until measured)

```
+------------------------------------------+
| CH41+TUTUP                      +------+ |
| (name, bold, auto-shrink,       |  QR  | |
|  max 2 lines)                   | SKU  | |
| QTY 25 Pcs                      +------+ |
|                          A01_009 (bold)  |
+------------------------------------------+
```

- **Name:** top-left, up to 2 lines, auto-shrink from ~5 mm down to ~3 mm before wrapping;
  truncate with "…" only as a last resort and log it.
- **QR:** right side, ~12–15 mm square, at least 2 modules quiet zone (4 preferred). A short SKU
  fits QR version 1 (21 modules); at 203 dpi, magnification 4 = 84 dots ≈ 10.5 mm.
  *2026-12-21:* the item layouts use a 13.5 mm box at x 35.5 mm (the text column 32.5 mm wide),
  so a SKU prints at magnification 5 (13.1 mm) and never below 4 dots a module: the phone camera
  (step 23) needed 2–4x the pixels on the smeared 3-dot hand-made labels.
  *2026-12-22:* `location_small` gets the same box (it had stayed at 12 mm, 4 dots a module):
  a short location code prints at 5 dots, text column 32.5 mm.
- **SKU text:** bottom-right, bold, large: it is what a picker reads. Consider making it the
  largest element (changes the sample's hierarchy; ask, §11 Q3).
- **Qty + unit:** `QTY 25 Pcs` (pack quantity).
- **Two across:** see §6.2. An odd count leaves the last right-hand label blank (or fills it with
  a copy: setting).

### 3.2 Carton label (100 x 150 mm)

The sample wastes most of the label. Use the space for things that are read **from a distance**
and scanned **without handling the carton**:

```
+----------------------------------------------+
| G07_023                       (SKU, ~14 mm)  |
| Paper Box BH1375              (name, ~6 mm)  |
|----------------------------------------------|
|  +-----------+   UoM             Pcs         |
|  |           |   Qty per carton  1000        |
|  |    QR     |   Qty per pack    50          |
|  |  (~35 mm) |   Packs/carton    20  (calc.) |
|  +-----------+                               |
|----------------------------------------------|
|  ||||||||||||||||||||||  Code 128 of SKU     |
|  G07_023                                     |
|----------------------------------------------|
| Location  A-01-02  (201 · Lantai 2)          |
| Note: ..........................             |
| Received 2026-12-13            Carton 3 / 12 |
+----------------------------------------------+
```

- Keep the sample's fields (SKU, name, UoM, qty per carton, qty per pack, note).
- Candidates to add, each a setting and each to confirm (§11 Q4): packs per carton (computed),
  home location, Code 128 next to the QR (for 1D-only scanners), received date or batch,
  "carton n of m".

### 3.3 Location label

```
+----------------------------------------------+
|  A-01-02                    (very large)     |
|  201 · Lantai 2             (from layout)    |
|  ||||||||||||||||||||||||   Code 128         |
+----------------------------------------------+
```

- Content: the bin code exactly as stored (`A-01-02`, trimmed, upper-case), plus room name and
  floor from `warehouse-layout.json` + `room-bins.json` (bin prefix → room, longest match, as in
  `warehouse-map-spec.md` §6).
- Bulk printing: a range or a list (all bins of a room, `A-01-01`…`A-01-12`).
- Size and stock: §11 Q6. If it uses the item stock, it prints two bins per row.

## 4. How the PoC built labels dynamically (and what to keep)

The PoC (`labels.py`) describes a label **once**, as a list of primitives in millimetres:

```python
("text",    x, y, height, text, bold, box_width, align)
("box",     x, y, w, h, line_thickness)
("barcode", x, y, module_mm, height_mm, data)   # Code 128
```

Then **renderers** walk that list:

- **ZPL:** mm × 8 = dots at 203 dpi; text → `^FO..^A0N..^FD..^FS`, boxes → `^GB`,
  barcodes → `^BY..^BC`. Sent to the raw CUPS queue (`lp -o raw`). About 1 KB per label.
- **PDF:** the same list drawn with Helvetica and vector bars (stdlib only, hand-written PDF),
  sent to a CUPS driver queue (`zebra` or `epson`) or returned to the browser for preview.

The web page posts the field values as JSON; the server normalises them (length limits, strips
`^` and `~`, LP6), renders, and either returns the preview or pipes the bytes into `lp`.

**Keep:** one layout description, many renderers; sanitising in one place; printing via `lp` and
returning the CUPS job id (LP5); dry-run mode that writes files instead of printing.

**Change for this feature:**

1. **Layouts as data**, not code: a template per label type (JSON or a Python dataclass), with
   elements bound to fields (`{"type": "text", "bind": "name", "x": 2, "y": 2, "h": 5,
   "max_lines": 2, "shrink_to": 3}`), so the preview page can adjust them.
2. **Add QR** (the PoC had only Code 128). ZPL has it built in (`^BQN,2,<mag>`); for SVG/PDF use a
   small pure-Python encoder (e.g. `segno`) rather than hand-writing one.
3. **Add an SVG renderer** for the preview page: instant, scalable, no PDF plugin needed.
   PDF stays for document printing.
4. **Text fitting** (auto-shrink, wrap) must be decided **once, in the layout step**, using font
   metrics, and every renderer must follow that result. Otherwise the preview and the print
   disagree. See §8 D2 for the font question.

## 5. Configuration

Config lives in versioned files in the backend repo (like `room-bins.json`), editable from the
preview page in dev, and read-only in production until there is an admin UI.

- **Stock profiles:** label width and height, columns, gap between columns, gap between rows,
  left offset, dpi (203), print method (thermal transfer `^MTT`), media tracking (gap `^MNY`),
  darkness, speed.
- **Templates:** per label type; element positions, sizes, which fields are shown, which code
  types (QR, Code 128, both).
- **Targets:** name → CUPS queue + format (`zpl` or `pdf`) + lp options. Defaults from the PoC:
  `zebra_zpl` (raw, ZPL), `zebra` (driver, PDF, `fit-to-page`), `epson` (PDF, A4).

## 6. Printing

### 6.1 Paths (from the findings)

| Path | Use | Notes |
|---|---|---|
| ZPL → raw queue `zebra_zpl` | Normal label printing | Sharpest, smallest, fastest (LP3). Raw queue never shared on the LAN (LP2). |
| PDF → driver queue (`zebra`, `epson`, any CUPS printer) | "Document printing": any printer, A4 sheets of labels, fallback | One PDF page per row of labels (item stock) or per label (carton). |
| PDF / SVG → browser | Preview, download, browser print dialog | `@page` size set to the stock. |

### 6.2 Two labels across (item stock)

- On the Zebra the printer sees **one 100 mm wide format** per row. One ZPL `^XA…^XZ` block draws
  both labels: the right one is the same elements shifted by `label_width + column_gap` (use `^LH`
  or offset every `^FO`).
- `^PW` = full roll width in dots; `^LL` = one label's length.
- Quantity N → ceil(N / 2) rows. Use `^PQ` for identical rows; mixed rows need one block each.
- The calibration (`~JC`) must see the real gaps; record the measured size in the stock profile.

### 6.3 Thermal transfer

The ZD230 must be the ribbon model (ZD230t) with a ribbon loaded. Set `^MTT` in the template
header or once on the printer. Ribbon side (ink in/out) and darkness go in the setup notes.

## 7. The preview page (for testing)

A plain HTML page served by the backend (dev / admin only, behind admin auth):

1. Choose the label type and stock profile.
2. Data: pick from the item master (search SKU or name), pick bins, or type values by hand.
3. Live SVG preview at true size (mm on screen), with a toggle for element outlines and the
   two-across view.
4. Settings panel: edit the template and stock profile values; "save as file" in dev.
5. Output: **Print ZPL** (choose quantity), **Print as document** (choose any configured CUPS
   target), **Download PDF**, **Show ZPL** (to paste into the Labelary viewer).
6. Status: queues and recent jobs (as in the PoC page).

## 8. Decisions to make (proposals)

| # | Proposal | Why / alternative |
|---|---|---|
| D1 | Printing lives **inside Order Checker** (backend module + admin page), not the standalone label server. | Findings Q5: shared auth and the item data are already there. The PoC server stays a test tool. |
| D2 | **Native ZPL elements** (font 0, `^BQ`, `^BC`), with an SVG/PDF preview that is close but not pixel-exact. | Small and crisp. Alternative: rasterise the whole label once (Pillow + one TTF) and send it as `^GFA`; then preview = print exactly and any font works, but jobs are larger and slower. Prototype both on one item label, then decide. |
| D3 | Where CUPS runs vs where the backend runs. If they are different machines, a small **print agent** on the CUPS box receives rendered jobs. | Check the deployment first (§9). |
| D4 | Barcode payloads are the **plain codes** (`A01_009`, `A-01-02`), no prefixes. | Simpler for people and other tools. Only if the operator app can't tell a SKU from a bin by pattern, add a prefix (e.g. `LOC:`). Check against §5.4 barcode rules. |
| D5 | Item label QR = SKU only. | Anything else (qty, batch) would need a parser in the app. |

## 9. Before writing code: look at the repos

- Is there an **item master** (SKU, name, UoM, qty per carton, qty per pack, note, home bin)? Where
  does it come from (Shopee items, another database, a spreadsheet)? Field names and SKU
  format.
- **Deployment:** where the backend runs, where CUPS and the printers are (D3).
- How the operator app **classifies scans** (SKU vs bin vs order label) (D4).
- Existing admin auth and where an admin page goes.
- `warehouse-layout.json` / `room-bins.json` access for location labels.

Report findings and mismatches with this spec before building.

## 10. Acceptance (first build)

- [ ] Item, carton and location templates render to SVG, PDF and ZPL from the same layout.
- [ ] Preview page shows true-size labels, including the two-across item stock.
- [ ] Printing an item label on the Zebra: both columns aligned to the die-cut labels; QR scans
      on the warehouse handheld; SKU readable at arm's length.
- [ ] Carton label QR and Code 128 scan from ~1 m.
- [ ] A location label prints for one bin and for a range.
- [ ] Document printing: the same labels print as PDF to the Epson (A4).
- [ ] Long names shrink/wrap identically in preview and print (or the difference is documented,
      if D2 stays native ZPL).
- [ ] Dry-run mode works without a printer; tests cover rendering and sanitising.

## 11. Open questions (for the maintainer / owner)

| # | Question | Default until answered |
|---|---|---|
| Q1 | Exact item label size: width, length, gap between columns, gap between rows. | 48 x 25 mm, 4 mm column gap (measure with a ruler and confirm with `~JC`). |
| Q2 | What do the current QR codes encode? | The SKU. |
| Q3 | On item labels, should the SKU or the name be the biggest text? | Keep the sample's name-first look; SKU bold. |
| Q4 | Which extra carton fields are wanted (packs per carton, location, Code 128, date/batch, carton n/m)? | Packs per carton and location on; the rest off. |
| Q5 | Do the handheld scanners read QR (2D imager), or only 1D? | Assume 2D; carton label also gets Code 128. |
| Q6 | Location labels: which stock and size, and where do they go (shelf edge, rack upright)? | 100 x 150 stock, one bin per label. |
| Q7 | Where does item data (UoM, qty per carton and pack) come from today, and who keeps it up to date? | Read-only import; no editing in this feature. |
| Q8 | Is it always the ZD230t with ribbon, or also direct thermal stock? | Thermal transfer. |
