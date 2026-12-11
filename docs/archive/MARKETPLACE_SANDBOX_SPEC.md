# Marketplace sandbox spec: TikTok Shop / Tokopedia API probe

> **Archived 2026-12-12**: step 18 (Tokopedia and TikTok Shop orders) is built; this was the sandbox plan and checklist; the harness stays in `tools/marketplace-sandbox/`.
> A historical record, not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md);
> the decisions still open (MQ8, MQ13) are in [MARKETPLACE_DELTA.md](../MARKETPLACE_DELTA.md), what was seen
> in [MARKETPLACE_SANDBOX_FINDINGS.md](../MARKETPLACE_SANDBOX_FINDINGS.md), and pending work in [TODO.md](../../TODO.md).

> **2026-12-05: active again** ([V2_DELTA](V2_DELTA.md) Delta 18). The TikTok Shop
> developer approval came through, so real sandbox calls can be made. The "parked" notes
> below are history; the integration itself stays v3 (Delta 17). Open items: [TODO.md](../../TODO.md) §5.
>
> **2026-12-02: parked, v3 (V2_DELTA Delta 17).** The developer registration is more hassle than
> expected; resume from here in v3. Nothing below is lost: harness, saved pages and findings stay.
>
> **2026-12-02: docs checked, calls waiting.** Every assumption in §4 is settled from the official
> pages except the ones only a call can answer. Real calls wait for the TikTok Shop developer
> registration (the sandbox needs it). Labels are out of scope (§5.4).
>
> **Status: ready for a sandbox session (2026-12-01).** Checked against `dev` @ `b8a6f3c`. Runs
> in parallel with other work (V2_DELTA Delta 16). No backend, client or schema changes: the
> output is findings that feed [MARKETPLACE_REVIEW.md](MARKETPLACE_REVIEW.md) and the barcode
> rules spec. Harness: [`tools/marketplace-sandbox/`](../../tools/marketplace-sandbox/README.md).

## 1. Goal and scope

Find out, with real sandbox calls, whether the TikTok Shop Partner API (202309+, the only
route to Tokopedia since 2024-12-31) can feed the same flow as our Shopee sync, and what its
orders look like next to our tables.

**In scope**

1. **Endpoints:** for each Shopee call the backend makes (§3), the TikTok call that replaces it:
   does it work, what it returns, limits, errors, timings.
2. **Schema compatibility (light):** map sandbox orders onto `shopee.orders`, `order_info`,
   `order_recipient_address` and `order_item_list` with `sandbox.py compat`, and record what
   doesn't fit. Not a migration design.
3. **Label facts for barcode rules:** what the printed label's barcodes and QR encode.

**Out of scope:** backend adapters, migrations, client changes, webhooks implementation, stock
sync with marketplaces (backlog, Delta 16), production shops.

## 2. Rules for the session

- Work in `tools/marketplace-sandbox/` and in this file. Don't touch `backend/`, `frontend/` or
  the contract files.
- The tool's `.env` holds the app secret and tokens. **Agents never read, grep or print it**
  (KNOWN_LIMITATIONS #6); the maintainer fills it. `--write-env` writes tokens without printing.
- `out/` holds buyer data. Never commit it, paste it into a doc, or quote names, phones or
  addresses. Findings quote **shapes** (field names, types, lengths, an id with digits masked).
- Every `VERIFY` in the code that a call confirms or corrects is fixed in the code and ticked in
  §4, in the same change.
- Commit on a feature branch off `dev`; don't push (CLAUDE.md working agreement).

## 3. System map: Shopee calls ↔ TikTok calls

All Shopee calls live in `backend/src/services/shopee_service.py`.

| Shopee path (ours) | Used for | TikTok 202309 (assumed) | `sandbox.py` |
|---|---|---|---|
| `/api/v2/auth/access_token/get` | Refresh the token pair (`refresh_shopee_token`) | `GET auth host /api/v2/token/refresh` | `token-refresh` |
| — (first token set by hand) | Auth code → tokens | `GET auth host /api/v2/token/get` | `token-get` |
| — (shop id in config) | Which shop | `GET /authorization/202309/shops` → `cipher` | `shops` |
| `/api/v2/order/get_order_list` | SNs per status, `create_time` window, cursor (`fetch_sns_for_status`) | `POST /order/202309/orders/search`, `page_token` | `orders-search` |
| `/api/v2/order/get_order_detail` | Details for ≤ 50 SNs (`fetch_chunk_details`) | `GET /order/202309/orders?ids=` | `order-detail` |
| `/api/v2/logistics/get_mass_tracking_number` | Tracking numbers per package | In the order (`tracking_number`, per line `package_id`) or `GET /fulfillment/202309/packages/{id}` | `package` |
| — | The printed label | `GET /fulfillment/202309/packages/{id}/shipping_documents` | `label` |

Request differences to confirm: Shopee signs `partner_id + path + timestamp + access_token +
shop_id`; TikTok signs path + sorted query + body wrapped in the secret, with the token in the
`x-tts-access-token` header and the shop as `shop_cipher` (§4).

Our sync flow, for the mirror test (§5.2): every `SHOPEE_SYNC_WINDOW_DAYS` (2) of
`create_time`, one list per status in `READY_TO_SHIP, PROCESSED, SHIPPED, COMPLETED, CANCELLED`,
then details in chunks of 50, then tracking for packages past `READY_TO_SHIP`; auto-sync every
300 s. Active orders are `READY_TO_SHIP, PROCESSED, RETRY_SHIP`; shipped (auto-close) are
`SHIPPED, TO_CONFIRM_RECEIVE, COMPLETED`.

## 4. Assumptions to verify (tick as the sandbox confirms them)

| # | Assumption (from community SDKs and memory, not official docs) | Where | Result |
|---|---|---|---|
| V1 | API host `open-api.tiktokglobalshop.com`; auth host `auth.tiktok-shops.com`; the sandbox may use others | `tts_client.py` | ✅ (both): same API host for the sandbox app; Development Shops authorize via the console link |
| V2 | Signature: drop `sign`, `access_token`; sort keys; `key+value` joined; path first, body last; wrapped in the secret; HMAC-SHA256 hex | `sign()` | ✅ (doc): the worked example is a test |
| V3 | Token in header `x-tts-access-token`; `app_key`, `timestamp`, `shop_cipher` in the query | `Client.call` | ✅ (doc); `shop_cipher` only where the endpoint asks |
| V4 | Envelope `{code, message, request_id, data}`; success = HTTP 200 and `code` 0 | `_send` | ✅ (doc): `code` 0; errors also carry HTTP 4xx/5xx |
| V5 | Token calls take `app_key` + `app_secret` in the query, no signature; response has `access_token_expire_in`, `refresh_token_expire_in` | `token_*` | ✏️ (both): as assumed, but `*_expire_in` are Unix timestamps; `token_summary` fixed. Refresh rotates both tokens (findings F17) |
| V6 | Search: body `order_status`, `create_time_ge/lt`; query `page_size` (max?), `page_token`; returns full orders, `next_page_token`, `total_count` | `cmd_orders_search` | ✅ (doc): page_size 1–100; `update_time_ge/lt` also possible |
| V7 | Detail: `ids` comma-separated, max 50 | `DETAIL_CHUNK` | ✏️ (both): 1–50 (51 → `98001004`); unknown ids return id-less stubs, not an error (findings F18) |
| V8 | Order fields: `id`, `status`, `rts_sla_time`/`shipping_due_time`, `shipping_provider`, `tracking_number`, `buyer_message`, `packages[].id`, `recipient_address.name`, `district_info[]` | `compat.py` | ✅ (doc) |
| V9 | `line_items` are **one per unit** (no quantity), with `product_id`, `sku_id`, `seller_sku`, `sku_name`, `sku_image`, `package_id`, `tracking_number`, `package_status` | `compat.py` | ✅ (doc): no quantity; virtual bundles carry components |
| V10 | Status set: `UNPAID, ON_HOLD, AWAITING_SHIPMENT, PARTIALLY_SHIPPING, AWAITING_COLLECTION, IN_TRANSIT, DELIVERED, COMPLETED, CANCELLED` | `STATUS_MAP` | ✅ (doc); the webhook says `CANCEL` |
| V11 | Package and shipping-document paths as in §3 | `sandbox.py` | Package ✅ (doc); label ➖ (not used, §5.4) |

## 5. Test checklist

Record results in §6. Each item: the command, what to look at.

### 5.1 Auth

- [x] Create a test account under **Development Shops** (live sellers can't authorize an app in
      development), then ~~`auth-link`~~ the Development Shop console's link → approve → `token-get` within 30 min (the code is single use).
- [x] `token-get`: lifetimes (doc: access 7 days, `expire_in` is a timestamp), `granted_scopes`,
      `user_type` 0.
- [x] `shops`: shop id vs cipher; region `ID`?
- [x] `token-refresh` (expired/revoked refresh token still ❓): does the refresh token rotate (Shopee's does)? Is the old access token
      still valid for a while? What does an expired or reused refresh token return? (Our circuit
      breaker opens on Shopee's dead-token errors: which TikTok codes are the equivalent? The
      doc mapping is in the findings file §2.0; the dead-refresh-token code is still open.)
- [x] A call with a wrong signature and one with an old `timestamp`: the error codes, and the
      allowed clock skew (`sandbox.py --bad-sign shops`, `sandbox.py --ts-offset -600 shops`,
      `--ts-offset 60`; error responses are saved as `<cmd>-error`). Doc: `106001` and
      `36009004` with the timestamp messages; window −5 min / +30 s. Confirm the codes.

### 5.2 Orders (mirror of our sync)

- [x] `orders-search` per status over 2 days, then 7: paging, `page_size` limit, `total_count`.
- [x] (yes, findings F21) Does search already return everything `order-detail` does? If yes, our detail step can go
      (one call fewer per chunk).
- [x] `order-detail` with 50 ids, then 51: the limit and its error.
- [ ] Time a full mirror (all statuses, details, packages) and compare with Shopee's 4–5 s (Q25).
- [ ] Rate limits: the error code and any retry header when hit (`raw` in a loop, gently).
- [ ] Sandbox order lifecycle: can test orders be created and moved through statuses (ship,
      cancel), so every row of `STATUS_MAP` is seen?

### 5.3 Schema compatibility (`compat`)

Run `compat` on every saved detail file. For each finding code, write down whether it's a
blocker for **parallel tables** (F1b), a **generalised key** (F1a), or neither.

- [x] (all 5 match, findings F20) `id_matches_sn_pattern`: order ids are long numbers, so the client's `^\d{6}` rule would
      claim them as Shopee SNs. Expected on every order; confirms barcode rules come first.
- [x] (they fit) `product_id_overflow` / `sku_id_overflow`: do real ids exceed BIGINT? (`item_id` and
      `model_id` are BIGINT today.)
- [ ] Status mapping: fill in the `None` rows of `STATUS_MAP` (`ON_HOLD`, `PARTIALLY_SHIPPING`).
      Which statuses are "active" (pickable) and which "shipped" (auto-close)?
- [ ] `ship_by`: which field is the real deadline?
- [x] (split seen, support deferred, findings F25; combined not seen) Packages and split orders: one package per order, or several? Combined orders (one
      package, several orders)?
- [x] (`AWAITING_COLLECTION`) `no_tracking`: when does the tracking number appear (which status)?
- [x] (`L2`) Recipient: where is the city in Indonesian `district_info`?
- [ ] (bundles: can't be created in the sandbox, unknown, findings F28) `no_seller_sku` and bundles: how do bundles and variants arrive? Does `seller_sku` match
      our catalog SKUs (BOM by SKU) or do we need a `(channel, external_id)` BOM key (review F1)?
- [ ] Unread keys: anything we should keep (e.g. `fulfillment_type`, `warehouse_id`, `is_on_hold_order`)?
- [ ] Retention: what TikTok Shop's data rules require for buyer data (our default: 30 days).

### 5.4 Labels (input for barcode rules)

**2026-12-02:** no label API, as for Shopee: labels are printed by hand from each marketplace's
seller dashboard. Headless printing is a separate feasibility test ([LABEL_PRINTING_FINDINGS.md](../LABEL_PRINTING_FINDINGS.md)). The barcode
facts below come from a **printed label**, not from the API; `sandbox.py label` stays unused.

- [ ] On a real Tokopedia / TikTok Shop label (photo, digits masked), for **each** barcode and
      QR: symbology, what it encodes (order id, tracking number, package id, other), length and
      character set.
- [ ] Which code should an operator scan to **claim** (picking) and to **ship** (outbound)? Can
      both be told apart from a Shopee SN and a Shopee tracking number by shape alone?

## 6. Findings

Fill in during the session. Quote shapes, never buyer data. The maintainer's raw notes go in
[MARKETPLACE_SANDBOX_FINDINGS.md](../MARKETPLACE_SANDBOX_FINDINGS.md) (from the
[template](MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md)); the rows below and the §4 ticks are drawn
from it. Official pages used as sources are saved in `docs/external/tiktok-shop/`.

| Ref | Area | Finding | Consequence for the design |
|---|---|---|---|
| SF1 | Auth | Same flow as Shopee: a one-off code (30 min, single use) → access + refresh pair. | The first exchange stays a manual detached script, as `shopee_get_token.py` was (SQ5). |
| SF2 | Auth | Access 7 days; refresh lasts as long as the seller's authorization; expiry and deauthorization each have a webhook. | Polling can't see them: subscribe, or alarm on `refresh_token_expire_in`. |
| SF4 | Errors | Expiry, rate-limit and IP-allow-list errors map onto what `shopee_request` already handles; `36009004` covers about ten failures. | Same pipeline shape; branch on code **and** message. Table in the findings file §2.0. |
| SF5 | Orders | Search returns full orders with tracking per line, and can filter by `update_time`. | One call per 100 orders instead of three; incremental sync possible (SQ2 → yes). |
| SF6 | Orders | Virtual bundles, split and combined packages all exist on TikTok's side. | BOM and outbound must handle them; see the findings file F10, F11. |
| SF3 | Auth | Apps in development can only be authorized by Development Shops test accounts. | The session needs a test shop; real-label facts wait for app approval. |

## 7. Questions (with recommendations)

| Ref | Question | Recommendation |
|---|---|---|
| SQ1 | Keep the harness after the session? | Yes, in `tools/`, as the reference for the adapter; delete `out/`. |
| SQ2 | If search returns full orders, drop the detail step in the future adapter? | Yes, if V6 holds and the 50-id limit doesn't apply to search pages. |
| SQ3 | Polling or webhooks (MARKETPLACE_REVIEW MQ5)? | Polling first; note here whether the sandbox can deliver webhooks at all. |
| SQ6 | Tracking number: Get Package Detail or Get Logistics Tracking? | Neither, normally: Search Orders already returns `tracking_number` on every line item (and the order). Get Package Detail (one package, `seller.fulfillment.basic`) is the fallback for a package whose number is missing; Get Logistics Tracking (per order, `seller.logistics`, 202604) returns carrier events we don't use. Confirm with a call at which status the number appears. |
| SQ4 | Where do the findings go when done? | Answers into MARKETPLACE_REVIEW §5 (as a delta round when the maintainer replies); label facts into the barcode rules spec. This file then moves to `docs/archive/`. |
| SQ5 | How is the first token pair obtained in the future adapter? | As for Shopee: a detached CLI run by hand (like the old `shopee_get_token.py`) that exchanges the code and stores the pair in Redis, the way the admin console's token form does today; the server only refreshes. |
