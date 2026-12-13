# Item, carton and location labels: decision delta

> Decisions on [LABEL_PRINTING_SPEC.md](LABEL_PRINTING_SPEC.md) (the review) and its starter
> spec [label-printing/item-labels-spec.md](label-printing/item-labels-spec.md). One dated round
> per maintainer reply; earlier rounds are never rewritten, later rounds win.
> Precedence: **delta > plan > review > starter spec**.
>
> Not in the next release. Step number and P-* defaults: the next free ones when the plan is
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
