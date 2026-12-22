# Shipping labels, order views and item images: decision delta

> Decisions on [SHIPPING_LABELS_SPEC.md](SHIPPING_LABELS_SPEC.md). One dated round per
> maintainer reply; earlier rounds are never rewritten, later rounds win.
> Precedence: **delta > plan > spec**.

## Round 1 (2026-12-21)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D1 | S4, S6: where the images show | **Console only, on ready-to-ship order cards.** The Android app stays as it is. | No image loader in the app (S6 dropped); no Android task. Processed cards show no image, so the BOM edge case (spec §3.3: a part reached from several listings) doesn't come up in this step. The sold lines with their images can be a console-only field (admin order responses); the operator contract stays unchanged. |
| D2 | S1: the endpoints, TikTok | **The TikTok Shop docs are the ones in `docs/external/tiktok-shop/`**; Shopee's are still being collected. | Those pages cover reading orders and packages only. Ship Package and Get Package Shipping Document, the two calls the label check needs (spec §3.1, §4.2), aren't among them yet; Get Package Detail's `package_sub_status` (`RTS_success`: "seller can print label") is the state to look for. The harness waits for those two pages. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| S1 | The TikTok Ship Package and Get Package Shipping Document pages; Shopee's logistics / shipping-document pages | ❓ | Save them to `docs/external/` like the others | Before the harness |
| S3 | Ready-to-ship cards show the sold lines (with images): do the components stay one tap away, and is picking still allowed? | ❓ | Yes to both; no backend rule change | Before planning |
| S5 | Processed cards: components grouped under their sold line, or flat as today? | ⚠️ | Flat as today (no images there after D1) | Before planning |
| S7 | Ready to ship vs processed at a glance (spec §5): hatched edge band, status word, group headers with counts and filter chips; in the console only, after D1? | ❓ | As spec §5, console only | Before the UI task |
| S8 | Arrange shipment from Order Checker | 📌 | Not in this step; after the findings | After the findings |

---

## Round 2 (2026-12-21)

### How the work runs today (the maintainer's context)

- **Shopee:** instant and same-day orders are worked on while *ready to ship*, and their labels
  are normally printed then. *Processed* means the operations admin has requested the pickup
  (regular orders).
- **TikTok Shop / Tokopedia:** at *ready to ship* only **instant** labels can be printed;
  same-day and regular need *processed* (shipment arranged) first.
- Neither marketplace's console nor API shows clearly whether a label was **printed** (it can
  be found, but checking it is awkward).

### What the saved TikTok pages say

`docs/external/tiktok-shop/batch-ship-packages.md`, `get-package-shipping-document.md` (saved
2026-12-21):

- Ship: `POST /fulfillment/202309/packages/ship`, a list of packages, each with `handover_method`
  `PICKUP` or `DROP_OFF` (optional pickup slot). A `code` 0 answer can still carry per-package
  failures in `data.errors`.
- Label: `GET /fulfillment/202309/packages/{package_id}/shipping_documents`,
  `document_type=SHIPPING_LABEL` (PDF; `SHIPPING_LABEL_PICTURE` is a PNG), `document_size` A6
  (default) or A5. **ZPL only for Brazil and Mexico**, so our labels come as PDF or PNG: they
  print through a **driver** queue (the proof of concept's `zebra`), not step 22's raw ZPL
  queues. The answer is a `doc_url`, **valid 24 hours**, plus the tracking number.
- "First call Ship Package, then retrieve the document **before the package is picked up**";
  error 21023035 "arrange shipment before retrieving the shipping document", 21042102 "couldn't
  be printed after the package has been picked up". That doesn't match "instant labels print
  at ready to ship" above unless instant shipments are arranged automatically: **check in the
  sandbox**.
- Get Package Detail's `package_sub_status` `RTS_success`: "seller can print label".

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D3 | S1, TikTok | The two pages are saved (renamed to the folder's kebab-case). | `tools/marketplace-sandbox`: `ship` and `label --size --download`, refused unless the shop is the Development Shop (`TTS_DEV_SHOP_CIPHER`, set by hand; also every non-GET `raw`). Offline tests. |
| D4 | S1, Shopee | The endpoints to cover: `get_(mass_)shipping_parameter`, `(mass_)ship_order`, `get_(mass_)tracking_number`, `create_shipping_document`, `get_shipping_document_result`, `download_shipping_document`. **Shopee's docs are not saved in the repo.** | A temporary fill-in sheet, `SHOPEE_LABEL_ENDPOINTS.local.md`, untracked in the `shipping-labels-spec` worktree (excluded from git). What we learn goes into LABEL_PRINTING_FINDINGS in our own words. |
| D5 | S3 | **Yes:** ready-to-ship cards show the sold lines; the components stay one tap away; picking stays allowed. | No backend rule change. |
| D6 | S5 | Processed cards **as today** (flat components). | — |
| D7 | S7 | **Only the edge band and the sticky group headers** (with counts); no status word on the card. | The band shares the card's edge with the worker strip: placement S10. |
| D8 | Purpose of the ready-to-ship view | The marketplace's lines and images let the **operations admin decide from Order Checker whether to arrange shipment** for an order, without opening the marketplace console. | Arranging shipment from Order Checker becomes the likely next feature: S8 moves from 📌 to ⚠️. |
| D9 | **The goal: a label-printed state in Order Checker** | Order Checker keeps whether an order's label is printed, shown like a claim: **not printed, unclaimed** → the normal card; **claimed** → the worker colour strip (a claim guarantees the label is printed); **printed, unclaimed** → a **grey** strip carrying the text *printed; unclaimed* rotated 90°, so this strip is wider than the plain one (expected). | Stored by us (an additive column or table); how it is set is S9. The console's strip today is a 4 px `inset` shadow (`lib/workerColor.ts` `cardLineStyle`). |
| D10 | Printed instant / same-day orders | A ready-to-ship order whose label is printed **falls back to the flat component rows** (the processed view) for order checking. | The view rule: ready to ship and not printed → sold lines with images; printed, or processed → components. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| S1 | Shopee endpoint details | ❓ | The fill-in sheet (D4) | Before the Shopee harness |
| S7 | — | ✅ | D7 | — |
| S8 | Arranging shipment from Order Checker (the admin's action after D8): in this step, or the next one? | ⚠️ | Next one, after the sandbox findings; this step shows the state and the lines | After the findings |
| S9 | How does "printed" get set? Order Checker prints the label itself (marketplace document → CUPS), a worker claims it (implies printed), an admin marks it by hand, or reprints? A label printed from the seller console is invisible to us. | ❓ | Set when Order Checker prints it or a worker claims it; an admin can mark or unmark it by hand; a reprint keeps it | Before planning |
| S10 | Where does the status band (D7) go when the left edge already carries the worker or grey strip (D9)? | ❓ | **Right edge** for the status (hatched = ready to ship, plain = processed); left edge stays "who / printed" | Before the UI task |
| S11 | Printed per **order** or per **package**? Labels are per package, and Shopee orders can split or have superseded packages (`live`, T16.4). | ❓ | Per package; the card shows printed when every live package is | Before planning |
| S12 | Printing marketplace labels needs a PDF driver queue on the big Zebra (D3's finding), beside step 22's raw `labels_big`. Same printer, two queues? | ❓ | Yes, as the proof of concept did (`zebra` driver + raw queue on one USB device) | Before T22.7's host setup |

---

## Round 3 (2026-12-21)

### Correction to round 2 ("What the saved TikTok pages say")

It isn't a contradiction to explain away. It is **why the sandbox test is needed**: both
marketplaces' **seller consoles print** the label straight from *ready to ship* for instant and
same-day orders (on TikTok Shop / Tokopedia for instant only, same-day excepted), while the API
docs, read alone, suggest a label needs *processed* (shipment arranged) first. Only real calls
in the sandbox tell which is true for the API. The checklist (spec §4.2) asks it per marketplace
and per delivery type: label at ready to ship without arranging, yes or no.

### Shopee packages: the edge cases for S11 (checked in the code and docs)

- **A real split:** several live packages, each with its own number, tracking number and
  label (SYSTEM_REFERENCE glossary "Package"). `split_up` is not a split signal (Shopee sets it
  on a re-arranged shipment too).
- **A re-arranged shipment:** the old package goes dead (`INVALID` / `REQUEST_CANCELED`) or
  stops being returned (`superseded_at`, T16.2–T16.4), and a new package with a new number and
  tracking number appears beside it. **A label printed for the old package is void**, but it may
  already be on the parcel.
- **Tracking numbers of ready-to-ship orders aren't fetched** (`shopee_service.py:437`): an
  instant / same-day label printed at ready to ship can't be matched by its tracking number
  until the order is processed; its order number works.
- A package whose tracking lookup failed keeps its old values; orders stored as `SHIPPED` and
  older than the window aren't refreshed (KNOWN_LIMITATIONS #19). Neither matters for printing,
  which happens before pickup.

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D11 | S8 | Arranging shipment from Order Checker is **the next step**, not this one. | This step: the views, the images, the label-printed state, the sandbox findings. |
| D12 | S9 | **Accepted:** set when Order Checker prints the label or a worker claims the order; an admin can mark or unmark it by hand; a reprint keeps it. | A label printed from the seller console stays invisible until claimed or marked. |
| D13 | S10 | **The status band on the right edge** (hatched = ready to ship, plain = processed); the left edge stays the worker / printed strip. Accepted once built. | UX acceptance in the console at both widths. |
| D14 | S12 | **Yes:** a PDF driver queue for marketplace labels on the big Zebra, beside the raw `labels_big`. | OPERATIONS "Label printers" gains the driver queue with T22.7's host setup. |
| D15 | S11 | **Printed per package**; the card counts **live** packages only (not superseded, not `INVALID` / `REQUEST_CANCELED`, as `info[].live`). The card shows printed when every live package is. | An additive per-package column (or table). A re-arranged shipment makes the order unprinted again (the new package has no label yet): S13. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| S1 | Shopee endpoint details | ❓ | The fill-in sheet | Before the Shopee harness |
| S13 | A **printed package goes dead** (re-arranged shipment) and a new unprinted one takes its place: the parcel may carry a void label. Just back to "not printed", or a visible "reprint" warning? | ❓ | A "reprint" warning on the card until the new package is printed or claimed | Before planning |
| S14 | A claim marks the order printed (D9). In a **split** order, does it mark every live package, or only the one whose label was scanned (a claim by tracking number names it; one by order number doesn't)? | ❓ | Claim by tracking number: that package; by order number: every live package | Before planning |
| S15 | The label-printed state of an instant / same-day Shopee order at ready to ship can't use the tracking number (not fetched until processed). Fetch tracking numbers for ready-to-ship orders too? | ❓ | Not before the sandbox shows whether one exists at ready to ship | After the findings |
