# Marketplace sandbox findings: <session name>

> **Archived 2026-12-12**: step 18 (Tokopedia and TikTok Shop orders) is built; this was the template the findings were written from.
> A historical record, not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md);
> the decisions still open (MQ8, MQ13) are in [MARKETPLACE_DELTA.md](../MARKETPLACE_DELTA.md), what was seen
> in [MARKETPLACE_SANDBOX_FINDINGS.md](../MARKETPLACE_SANDBOX_FINDINGS.md), and pending work in [TODO.md](../../TODO.md).

> Copy this file to `docs/MARKETPLACE_SANDBOX_FINDINGS.md` (or `..._FINDINGS_<date>.md` for a
> second session) and fill it in. Feeds [MARKETPLACE_SANDBOX_SPEC.md](MARKETPLACE_SANDBOX_SPEC.md)
> §4 (ticks), §6 (findings) and §7 (answers).
>
> **Never paste buyer data.** No names, phones, addresses, tokens or `out/` contents. Quote
> shapes: field names, types, lengths, an id with digits masked (`5770••••••••••123`, 18 digits).

- **Date:** YYYY-MM-DD
- **Who:** <maintainer>
- **Sources:** docs only / sandbox calls / both
- **Partner Center docs viewed:** <date viewed; API version shown, e.g. 202309 / 202407>
- **Sandbox app / shop:** <region, sandbox or test shop; no keys>
- **Harness commit:** <git short hash of tools/marketplace-sandbox/>

## 1. Assumptions (spec §4)

One row per V-number. **Status:** ✅ confirmed · ✏️ corrected (write the real value) · ❓ still
unknown · ➖ not applicable. **How:** `doc` (official page), `call` (sandbox, give the `out/`
file stem or `request_id`), or `both`.

| # | Status | Real value / correction | How | Source (doc page + section, or call) |
|---|---|---|---|---|
| V1 hosts | | | | |
| V2 signature | | | | |
| V3 token header, query params | | | | |
| V4 envelope, success rule | | | | |
| V5 token calls, expiry fields | | | | |
| V6 search body, paging, page_size max | | | | |
| V7 detail ids, max per call | | | | |
| V8 order fields | | | | |
| V9 line_items per unit | | | | |
| V10 status set | | | | |
| V11 package + shipping-document paths | | | | |

## 2. Endpoints

One block per endpoint you checked. Copy the block as often as needed. Leave a line empty
rather than guessing; write "doc says X, call shows Y" when they disagree.

### <METHOD> <path> — mirrors <Shopee call / sandbox.py command>

- **Doc page:** <URL or Partner Center menu path + section>
- **Version:** <202309 / later; deprecated?>
- **Required scopes / permissions:** <e.g. "Order Information"; needs approval?>
- **Request:** query params (name, type, required?), body fields (name, type, required?)
- **Limits:** page size max, ids per call, rate limit (per second/minute, per app or per shop)
- **Response:** top-level keys under `data`; anything paged; anything we'd need that is missing
- **Errors seen or documented:** `code` → meaning (and what we'd do: retry / re-auth / give up)
- **Timing (calls only):** ms per call, ms for a full mirror run
- **Differs from our assumption:** <what `tts_client.py` / `sandbox.py` / `compat.py` gets wrong>

## 3. Statuses (spec §5.3)

| TikTok status | Doc meaning | Our working map (`STATUS_MAP`) | Correct map | Pickable? | Auto-close? |
|---|---|---|---|---|---|
| UNPAID | | UNPAID | | | |
| ON_HOLD | | — | | | |
| AWAITING_SHIPMENT | | READY_TO_SHIP | | | |
| PARTIALLY_SHIPPING | | — | | | |
| AWAITING_COLLECTION | | PROCESSED | | | |
| IN_TRANSIT | | SHIPPED | | | |
| DELIVERED | | TO_CONFIRM_RECEIVE | | | |
| COMPLETED | | COMPLETED | | | |
| CANCELLED | | CANCELLED | | | |
| <any extra> | | | | | |

## 4. Order shape (spec §5.3)

| Question | Answer | How |
|---|---|---|
| Real ship-by deadline field | | |
| Order id: type, length, starts with digits? | | |
| `product_id` / `sku_id`: type, max length (BIGINT?) | | |
| Line items one per unit, or with quantity? | | |
| Bundles and variants: how they arrive | | |
| `seller_sku` = our catalog SKU? | | |
| Packages: one per order, split, combined? | | |
| Tracking number appears at status | | |
| City in Indonesian `district_info` (which level name) | | |
| Unread keys worth keeping | | |
| Buyer-data retention rule | | |
| `compat` finding codes seen (code × count) | | |

## 5. Labels (spec §5.4)

One row per barcode/QR on the label. Masked values only.

| Position on label | Symbology | Encodes | Length / charset | Example (masked) |
|---|---|---|---|---|
| | | | | |

- **Scan to claim (picking):**
- **Scan to ship (outbound):**
- **Distinguishable from a Shopee SN / Shopee tracking number by shape alone?**

## 6. Findings

Anything with a design consequence. These become spec §6 rows (SF numbers).

| Ref | Area | Finding | Consequence for the design | How |
|---|---|---|---|---|
| F1 | auth / orders / schema / labels / limits | | | doc / call |

## 7. Spec questions (§7) and new questions

| Ref | Answer or new question | My preference |
|---|---|---|
| SQ3 webhooks in sandbox? | | |
| | | |

## 8. Harness fixes needed

Code that the findings prove wrong (the agent fixes these and ticks §4 in the same change).

| File | What | Correct value |
|---|---|---|
| | | |
