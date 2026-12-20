# Items, BOMs and listings: proposed data form

Side discussion of [MARKETPLACE_DELTA.md](MARKETPLACE_DELTA.md) (MQ2, MQ9). **Proposal
(2026-12-11), not decided, no code changed. [Revision 2](#6-revision-2-2026-12-11) wins over
§2–§5.** Code checked on `docs/marketplace-sandbox-session`.

## 1. The problem

Picking has to turn what a marketplace sold into items on our shelves. That knowledge sits in
four places that don't agree on a key, and 37% of TikTok Shop / Tokopedia lines have no SKU
(findings F30).

| Today | Problem |
|---|---|
| `warehouse.items` (about 60 ERP columns) | The code reads four. Nothing stops two SKUs that differ only by case or a space |
| `bom_headers`, `bom_details` (assembled items) | Fine. `quantity_standard` and `factor_f5` on the header are never used |
| `bom_*_marketplace` (Shopee listing → items) | Keyed by a Shopee number; the `marketplace` column is never read. A variant doesn't fall back to its listing's BOM |
| `shopee_items` (listing → SKU) | Nothing reads it |
| The Excel workbook | The real master: an import writes over whatever was cleaned in the database |

**The import would damage TikTok's ids.** They have 19 digits. Excel keeps 15, and
`import_service.to_int` goes through a float, so `1729582718312380457` is stored as
`1729582718312380416` even when the cell is text. Two variants could silently become one.

## 2. The proposed form

Three questions, one table each:

| Question | Table | One row is |
|---|---|---|
| What is on our shelves? | `warehouse.items` (kept) | one SKU |
| What is an assembled item made of? | `warehouse.bom_headers`, `bom_details` (kept) | one part of it |
| What did the marketplace sell? | `warehouse.listings` + `listing_parts` (**new**) | one sellable variant; one item in it |

**`listings`**: `id`; `marketplace` (`shopee` or `tiktok`, which includes Tokopedia);
`item_id` and `variant_id`, **both text**; `name`, `variant_name`, `seller_sku` (as the
marketplace has them); `last_sold_at`. Unique on `(marketplace, item_id, variant_id)`. **The sync adds
a row the first time a variant is sold**, so the list of what still needs mapping builds itself.

**`listing_parts`**: `listing_id`, `sku` (must be one of our items), `qty` (above 0). Unique on
`(listing_id, sku)`. The old header multiplier is multiplied into `qty`.

**How an order line finds its items**, in this order:

1. The listing has parts → those.
2. Otherwise its seller SKU is exactly one of ours → that item.
3. Otherwise it is **unmapped**: shown by its name, can't be picked, and listed for mapping.

Assembled items are then expanded, as today. Never guess from a similar name or SKU. What the
apps receive doesn't change, so the frozen client contract isn't touched.

So a single item needs only the right SKU in Seller Center. Only sets and multiples need parts.

## 3. The sheet to fill in

One `Listings` sheet, a row per item in the listing (made-up examples):

| Marketplace | Item ID | Variant ID | Name | SKU | Qty | Meaning |
|---|---|---|---|---|---|---|
| shopee | 1001 | 2001 | Jar 500 ml, box of 12 | JAR-500 | 12 | a multiple |
| tiktok | 1729…457 | 1729…460 | Baking starter set | JAR-500 | 2 | a set: two rows, |
| tiktok | 1729…457 | 1729…460 | Baking starter set | LID-500 | 2 | same ids |

ID columns must be formatted as **text**; the import refuses a number there.

Rules the import checks: SKUs have no spaces around them and are unique ignoring case; every item
has a name; every SKU used is an item; quantities are whole and above 0; no listing names an item
twice.

## 4. The order of work

1. **Measure**: `scripts/shopee_format_report.py` counts each kind of problem on the server.
2. **Clean at the source**: SKUs in Seller Center, items and BOMs in the workbook. No code needed.
3. **Add** the two tables and the sheet; copy the Shopee BOMs over; compare old and new results
   on real orders before switching.
4. **Switch** order expansion to them, with TikTok's orders.
5. **Drop** the old tables in a later release, with the maintainer's approval then.

## 5. Questions

| Ref | Question | Recommendation (working default) | Status |
|---|---|---|---|
| CD1 | Does the Excel workbook stay the master for items and BOMs? | Yes for now: otherwise an import undoes the clean-up | ❓ |
| CD2 | Is the form in §2 right? | Yes | ❓ |
| CD3 | Who sees the unmapped list? | Admins too, unlike the other loud warnings (LQ1): it stops orders being picked, and they know the products | ❓ |
| CD4 | Drop `shopee_items`, which nothing reads? | Yes, in step 5 | ❓ |

## 6. Revision 2 (2026-12-11)

The report (findings F35–F39) shows less to fix than §1 assumed: no duplicate SKUs, no broken
BOMs, and 6 Shopee listings to repair. New tables aren't worth a migration, so **keep the tables
we have and add these rules**:

| What was sold | Where it is defined |
|---|---|
| A single item | Its SKU, in Seller Center (TikTok Shop / Tokopedia) or Shopee's console |
| A set of several items | A listing BOM in the workbook, as for Shopee's 443 today, under TikTok's `sku_id` |
| Anything else | Unmapped: shown by name, not pickable, listed for fixing |

TikTok's 19-digit ids fit the existing key and can't clash with Shopee's 9 to 12 digits. The
column is still called `shopee_id`; renaming it can wait for MQ2.

The only code this needs, besides the unmapped list: **fix the import so it keeps 19-digit ids**
(read them as text, refuse a number over 15 digits). The checks of §3 become import errors.

A set sold on both marketplaces is entered twice, once per listing. If that turns out to be many,
give sets their own SKU with a standard BOM instead, which both marketplaces can share.

Order of work: fix the 6 Shopee listings; count TikTok's (`real_shop.py`); fix the import; fill
in SKUs and sets. Questions: CD1 and CD3 stand, CD2 is now "is this revision right?", and CD4 can
wait.
