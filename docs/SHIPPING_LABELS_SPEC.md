# Shipping labels from the marketplace, order views by status, and item images: spec

> **Review / spec** (planning flow step 1). Checked against `dev` @ `afbe94b` (2026-12-21).
> No code changes. Decisions: [SHIPPING_LABELS_DELTA.md](SHIPPING_LABELS_DELTA.md) (round 1,
> 2026-12-21: images in the console only); precedence **delta > plan > spec**.
>
> Revisits the parked "Headless shipping-label printing" ([LABEL_PRINTING_FINDINGS.md](LABEL_PRINTING_FINDINGS.md),
> TODO.md §6). Related: step 22's printer setup (OPERATIONS "Label printers"), MQ8
> (MARKETPLACE_DELTA), the BOM resolution (SYSTEM_REFERENCE §7.3).
>
> **Every marketplace call in this spec goes to a sandbox: the Shopee sandbox host and a
> TikTok Shop Development Shop. Never production** (§4.1).

## 1. What the maintainer asked (2026-12-21), restated

Four ideas that depend on each other:

1. **Shipping labels from the marketplace API.** Before label printing goes to `cups`, check
   whether the marketplaces' own APIs generate the shipping label (the document the seller
   console prints), so it can go straight to the big Zebra. Tested against sandbox accounts
   only. The maintainer has found the endpoints to test.
2. **Two views of an order, by status.**
   - *Ready to ship* (`READY_TO_SHIP`; TikTok `AWAITING_SHIPMENT`): show the order **as the
     seller console shows it**: the listings as sold, with variant, quantity and image.
   - *Processed* (`PROCESSED`, `RETRY_SHIP`; TikTok `AWAITING_COLLECTION`): show it **as we
     resolve it**: the warehouse components from the BOM, as today.
   Because the first view is the marketplace's own data, its image can be loaded straight from
   the marketplace.
3. **Images next to the order lines**, clickable to enlarge. The obvious edge case is the BOM:
   the image belongs to the listing that was sold, not to the components it expands into.
   Shopee's order data already carries an image URL.
4. **The status link to labels.** A label needs a tracking number, and a tracking number exists
   only once the order moves from ready to ship to processed (shipment arranged). True for
   regular orders on both marketplaces; not yet checked for instant / same-day (MQ8). So the
   operators must see at a glance which orders are ready to ship and which are processed, in a
   long list (§5).

## 2. What the code does today (verified)

| Area | Today | Where |
|---|---|---|
| Statuses | Active = `READY_TO_SHIP`, `PROCESSED`, `RETRY_SHIP`. TikTok `AWAITING_SHIPMENT` → `READY_TO_SHIP`, `AWAITING_COLLECTION` → `PROCESSED` | `queries/orders.py:28`, `domain/tiktok_mapping.py:30` |
| Tracking numbers | Shopee: fetched (`get_mass_tracking_number`) only for orders **not** `READY_TO_SHIP`. TikTok: read from the order's lines when present | `shopee_service.py:437`, `tiktok_mapping.py:163` |
| Order lines shown | `item_list` is **always** expanded to warehouse components (listing BOM → standard BOM → the item itself), summed per `(sku, name, location)` across sold lines. No as-sold view exists | SYSTEM_REFERENCE §7.3, `order_payload` |
| Images | **Stored, never served.** `marketplace.order_lines.image_url` is filled from Shopee `image_info.image_url` and TikTok `sku_image`; no response model, no contract field, no client reads it | `orm.py:266`, `queries/orders.py:243`, `tiktok_orders.py:214`; `client_v2.json` has no `image` |
| Picking by status | Picking is allowed in every active status, `READY_TO_SHIP` included; only a non-active order answers `order_picking_closed` | `queries/pick_items.py:124` |
| Status in the clients | Console: grouped *Ready to ship*, then *Processed* (`RETRY_SHIP` counted as processed), each group by ship-by; text group headers only. Android app: doesn't use the status | `admin-web/src/lib/orders.ts:312` |
| Marketplace calls we make | Shopee: auth, `shop/get_shop_info`, `order/get_order_list`, `order/get_order_detail`, `logistics/get_mass_tracking_number`. No write call to any marketplace. TikTok: reads only | `git grep /api/v2/` in `backend/src` |
| Sandbox safety | Backend: outside production, startup refuses a live Shopee host unless `ALLOW_LIVE_SHOPEE_IN_NONPROD=1`. TikTok: **no separate sandbox host** (F16, V1): the Development Shop is told apart only by its token and shop cipher. `tools/marketplace-sandbox/sandbox.py label` exists (never run, path `VERIFY`); `real_shop.py` reads a real shop, read-only | `settings_guard.py`, MARKETPLACE_SANDBOX_FINDINGS V1, F16 |
| Images in the app | No image loader in the Android app (no Coil, Glide) | `frontend/client-android` |

## 3. Proposal

### 3.1 Shipping labels from the API (feasibility first)

A finding, not a feature: does each marketplace hand us the label document, in what format and
size, and what must happen to the order first. Expected flows (**unverified**, from public docs;
the endpoints the maintainer found win):

| | Arrange shipment (ready to ship → processed) | Tracking number | Label document |
|---|---|---|---|
| Shopee | `logistics/get_shipping_parameter`, then `logistics/ship_order` (pickup or drop-off) | `logistics/get_tracking_number` (or the mass call we use) | `logistics/create_shipping_document` → `get_shipping_document_result` (poll) → `download_shipping_document` (PDF; normal or thermal air waybill) |
| TikTok Shop / Tokopedia | `fulfillment/202309/packages/{id}/ship` (or the order's package ship call) | On the package after shipping | `fulfillment/202309/packages/{id}/shipping_documents` (`document_type` label, size A6 or similar, answers a document URL) |

Points to record for each marketplace (into LABEL_PRINTING_FINDINGS §2 and §3):

- Which call **arranges the shipment**. This is a write: on a real shop it books the courier.
  Sandbox only.
- Whether a label can be had **before** arranging (expected: no).
- The document's format (PDF, image or ZPL), page size, whether one PDF holds several labels,
  and how long a document URL lives.
- The codes on the label (symbology, what they encode, length): Q2 of the findings, and MQ8 for
  instant / same-day.
- Whether the PDF prints cleanly at 100 × 150 mm through a CUPS driver queue on the ZD230
  (the proof of concept's `zebra` queue path) or needs rasterising first.

If it works, a later step could let the console (or the app) print the label of a processed
order on the big Zebra, and the ready → processed move could be ours too. Both are out of scope
until the findings are in.

### 3.2 Two views by status

- **Ready to ship:** the lines as sold: listing name, variant, the seller SKU, quantity, image.
  No BOM resolution needed to read it. This is what the seller console shows, so whoever
  arranges the shipment and whoever looks at the order see the same thing.
- **Processed:** today's component list (BOM resolution), which is what is picked.

Contract: `item_list` (components) must stay as it is (KNOWN_LIMITATIONS #8, additive only). The
as-sold lines come as a **new additive field** on the order, e.g. `sold_lines`:
`[{listing_id, name, variant, sku, qty, image_url}]`, sent for every status. The clients choose
the view by status; the server doesn't hide anything. This also leaves room for a "show the
other view" toggle on the card.

Workflow change to decide (Q3): today an operator can claim and pick a ready-to-ship order. If
ready to ship only shows the sold lines, picking waits for processed, or the components stay
one tap away.

### 3.3 Images

- **Source:** the stored `order_lines.image_url` (both marketplaces), served in `sold_lines`.
  The client loads it straight from the marketplace's CDN; our server doesn't proxy or store
  images.
- **The BOM edge case:** an image belongs to a **sold line**, never to a component.
  - One listing → several components (a bundle): the image stays on the sold line.
  - Several listings → the same component: `item_list` sums them into one row, so a component
    has no single image. Don't guess one.
  - In the processed view, components can be shown **under their sold line** (the sold line's
    image as its heading, its components below, as `/admin/bom/tree` builds them unflattened),
    instead of the flat summed list. Needs a per-line breakdown in the response (additive), not
    the summed `item_list` (Q5).
  - A component with no sold line of its own (only reached through BOMs): no image, a neutral
    placeholder.
- **Missing or broken image:** a placeholder of the same size, so rows don't jump. No retry
  loop.
- **Enlarge:** tap or click the thumbnail opens it full-size (console: a dialog; app: a
  full-screen view, closed by back or tap). The thumbnail keeps a fixed size (around 48 px in
  the console, 40 dp on the MT67's 480 × 800).
- **Network:** scanners need internet access to the marketplace CDN; on a LAN-only Wi-Fi the
  placeholder shows. The Android app has no image loader: adding one (Coil) is a new runtime
  dependency and needs the maintainer's yes (Q6).
- **Lifetime of the URL:** Shopee's CDN URLs are expected to be stable; TikTok's `sku_image`
  might be signed and expire (**unverified**, check in the sandbox: §4.2).

### 3.4 Telling ready to ship from processed in a long list

See §5.

## 4. Sandbox tests: preparation

### 4.1 Rules

- **Shopee:** only the sandbox host (`openplatform.sandbox.test-stable.shopee.sg`) and its test
  shop. Never set `ALLOW_LIVE_SHOPEE_IN_NONPROD`. Never `partner.shopeemobile.com`.
- **TikTok Shop / Tokopedia:** the API host is the same for real and sandbox (V1), so the
  Development Shop's token and cipher are the only guard. Any write command (arrange shipment)
  must refuse to run unless the shop cipher is the configured Development Shop's. `real_shop.py`
  stays read-only and gets no label or ship command.
- No call from the backend, the console or a mock: the harness in `tools/marketplace-sandbox/`
  only, as for the earlier sandbox work. Saved responses go to its git-ignored `out/`.
- Nothing real in docs: masked ids, no buyer data, no real label images (LABEL_PRINTING_FINDINGS
  banner).

### 4.2 Checklist (per marketplace)

1. Create or find a ready-to-ship order in the sandbox shop.
2. Read it: record `image_url` / `sku_image` (host, whether signed, expiry), and whether a
   label call already answers anything before shipping.
3. Arrange shipment; read the order again: status, tracking number, how long until it appears.
4. Generate and download the label; record format, size, page count, document URL lifetime.
5. Print it once through the `zebra` driver queue (100 × 150 mm); scan its codes on the MT67
   with the Order Checker claim (T18.11 path).
6. Same for an instant / same-day order if the sandbox offers one (MQ8).
7. Record everything in LABEL_PRINTING_FINDINGS (§1 rows 5 and 6, §2, §3) and close its Q1, Q2.

What the harness needs: Shopee has no sandbox harness yet (the backend's client is not used for
this, §4.1); TikTok has `sandbox.py label` with an unverified path and no ship command. Once the
maintainer's endpoint list is in, add the missing commands (Shopee: sign, ship, create /
result / download document; TikTok: ship, and the Development Shop check) with offline tests,
standard library only, as the existing harness is.

## 5. Ready to ship vs processed at a glance

The maintainer's first idea: a different background pattern (diagonal lines) for one status.

**Recommendation:** combine three cues, none of them colour alone:

1. **A status edge on every card:** a 6 px band on the left edge, **diagonal hatching for ready
   to ship** and solid for processed. Hatching only in the band, not the whole background: a
   hatched background under text hurts legibility on the MT67 and in bright light. The band
   reads at a glance while scrolling.
2. **A short status word on the card** (the existing labels: *Perlu diproses* / *Telah diproses*) next to the order number, for
   anyone who doesn't know the pattern yet.
3. **Sticky group headers with counts** (*Ready to ship · 12*, *Processed · 30*) and a filter
   chip per status. The console already groups by status; the headers stay put while the group
   scrolls (`FrozenPage` already freezes the page's header), and the chips cut a long list down
   to one status.

Hatched for ready to ship fits the meaning: not arranged yet, no tracking number, no label;
solid once it's processed. On the app, the processed card could also show the tracking number's
presence (a small label icon), which ties the status to "a label can be printed".

Alternatives considered: whole-card background tint (weaker in sunlight, collides with the
existing packed / done styling), separate tabs (hides the other status entirely; chips do the
same without taking the overview away).

## 6. Questions (each with a recommendation)

| # | Question | Recommendation | Needed |
|---|---|---|---|
| S1 | The endpoints the maintainer found: which, for which marketplace? | Send the list; it replaces the table in §3.1 | Before the harness |
| S2 | Does label printing (step 22's `LABEL_PRINT=cups`) wait for §4's findings? | Yes, as asked: TODO.md §3 (beside T22.7). The item, carton and location labels don't need the marketplace, but the host setup should be done once, for both | Now |
| S3 | Ready to ship shows the sold lines only: may operators still pick before processed? | Show sold lines first, components one tap away; picking stays allowed (no backend change) | Before planning |
| S4 | Which clients get the two views and images: console, app, both? | Both; the console first (no new dependency) | Before planning |
| S5 | Processed view: components flat (today) or grouped under their sold line with its image? | Grouped, flat summed list kept for picking totals | Before planning |
| S6 | An image loader in the Android app (Coil): a new runtime dependency | Yes, Coil (Compose-native, disk cache) | Before the app's task |
| S7 | Ready to ship vs processed: the §5 three cues? | As §5 | Before the UI tasks |
| S8 | Should we ever arrange shipment ourselves (ready → processed from Order Checker)? | Not in this step; decide after §4's findings | After the findings |

## 7. Not in scope

Arranging shipment or printing marketplace labels in production, proxying or caching images on
our server, changing `item_list`, Shopee sync changes beyond what the findings require.
