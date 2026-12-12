# Marketplace sandbox findings: session 1

> **2026-12-05: active again** ([V2_DELTA](archive/V2_DELTA.md) Delta 18). The TikTok Shop
> developer approval came through, so real sandbox calls can be made. The "parked" notes
> below are history; the integration itself stays v3 (Delta 17). Open items: [TODO.md](../TODO.md) §5.
>
> Working copy of [the template](archive/MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md). Feeds [MARKETPLACE_SANDBOX_SPEC.md](archive/MARKETPLACE_SANDBOX_SPEC.md)
> §4 (ticks), §6 (findings) and §7 (answers).
>
> **Never paste buyer data.** No names, phones, addresses, tokens or `out/` contents. Quote
> shapes: field names, types, lengths, an id with digits masked (`5770••••••••••123`, 18 digits).

- **Date:** 2026-12-01 (started)
- **Who:** <maintainer>
- **Sources:** docs (2026-12-01/02); sandbox calls from 2026-12-05 (auth, errors, limits) and 2026-12-11 (5, later 7 test orders; seen: `AWAITING_SHIPMENT` (one split), `AWAITING_COLLECTION`, `IN_TRANSIT`, `DELIVERED`, `CANCELLED`; an 8th in `ON_HOLD`)
- **Partner Center docs viewed:** 2026-12-01 and 12-02, saved as Markdown in `docs/external/tiktok-shop/`
  ([Authorization overview](external/tiktok-shop/authorization-overview.md), [Seller authorization guide](external/tiktok-shop/seller-authorization-guide.md),
  [Methods and endpoints](external/tiktok-shop/methods-and-endpoints.md), [Common parameters](external/tiktok-shop/common-parameters.md), [Sign your API request](external/tiktok-shop/sign-your-api-request.md), [Common errors](external/tiktok-shop/common-errors.md),
  [Get Authorized Shops](external/tiktok-shop/get-authorized-shops.md), [Get Order List](external/tiktok-shop/get-order-list.md), [Get Order Detail](external/tiktok-shop/get-order-detail.md), [Get Package Detail](external/tiktok-shop/get-package-detail.md), [Get Logistics Tracking](external/tiktok-shop/get-logistics-tracking.md), [Rate limits](external/tiktok-shop/rate-limits.md), [API versioning](external/tiktok-shop/api-versioning.md), webhooks 1/4/6/7)
- **Sandbox app / shop:** Development Shop test account, `seller_base_region` `ID`, `seller_type` per `shops`; authorized from the Development Shop console link (F16)
- **Harness commit:** branch `docs/marketplace-sandbox-session` (off `dev` 306826e)

## 1. Assumptions (spec §4)

One row per V-number. **Status:** ✅ confirmed · ✏️ corrected (write the real value) · ❓ still
unknown · ➖ not applicable. **How:** `doc` (official page), `call` (sandbox, give the `out/`
file stem or `request_id`), or `both`.

| # | Status | Real value / correction | How | Source (doc page + section, or call) |
|---|---|---|---|---|
| V1 hosts | ✅ | API host `open-api.tiktokglobalshop.com`, also for the sandbox app (no separate sandbox host). Auth host `auth.tiktok-shops.com`. Seller authorization link (ROW, so Indonesia): `services.tiktokshop.com/open/authorize?service_id=…` is for real shops; a Development Shop is authorized from the link the Development Shop console generates (F16) | both (calls 2026-12-05) | [Methods and endpoints](external/tiktok-shop/methods-and-endpoints.md) "Domains and environments"; [Authorization overview](external/tiktok-shop/authorization-overview.md) |
| V2 signature | ✅ | As assumed. `sign()` reproduces the doc's worked example (`b596b73e…`), now a test. Sign the body bytes exactly as sent | doc | [Sign your API request](external/tiktok-shop/sign-your-api-request.md) "Step-by-step breakdown" |
| V3 token header, query params | ✅ | `x-tts-access-token` header (not signed); `app_key`, `timestamp` (10-digit seconds), `sign` in the query. `shop_cipher` only where the endpoint asks for it: sending it to an endpoint that doesn't want it is an error | doc | [Common parameters](external/tiktok-shop/common-parameters.md); [Common errors](external/tiktok-shop/common-errors.md) "Parameter errors" |
| V4 envelope, success rule | ✅ | `code` 0 = success. Errors also come with HTTP 401/403/404/408/429/5xx | doc | [Common errors](external/tiktok-shop/common-errors.md) |
| V5 token calls, expiry fields | ✏️ | GET, `app_key` + `app_secret` in the query, no signature, `grant_type=authorized_code` (get) / `refresh_token` (refresh), as assumed. **Correction:** `*_expire_in` are Unix timestamps, not durations. Access token 7 days by default; refresh token lasts as long as the seller's authorization. Response also has `user_type` (0 = seller) and `granted_scopes`. **Call:** access 7.0 days; refresh ~90 days, a fixed date that refreshing doesn't move; refresh rotates both tokens, the old ones keep working (F17) | both | [Authorization overview](external/tiktok-shop/authorization-overview.md) "Get Access Token API", "Get Refresh Token API" |
| V6 search body, paging, page_size max | ✅ | `POST`; body `order_status`, `create_time_ge/lt` **or** `update_time_ge/lt`; query `page_size` **1–100** (required), `page_token`, `sort_field` (`create_time`/`update_time`), `sort_order`. Returns `orders`, `next_page_token`, `total_count` | doc | [Get Order List](external/tiktok-shop/get-order-list.md) |
| V7 detail ids, max per call | ✅ | `ids` 1–50, comma-separated. **One bad or foreign id fails the whole call** (no partial list) | doc | [Get Order Detail](external/tiktok-shop/get-order-detail.md) |
| V8 order fields | ✅ | All assumed fields exist. `packages[]` holds only `id`. `recipient_address.name` is masked for platform logistics | doc | [Get Order Detail](external/tiktok-shop/get-order-detail.md) |
| V9 line_items per unit | ✅ | No quantity field on `line_items`. Virtual bundles: `combined_listing_skus[]` (`seller_sku`, `sku_count`) and `sub_item_info[]` (one per unit) | doc | [Get Order Detail](external/tiktok-shop/get-order-detail.md) |
| V10 status set | ✅ | As assumed (9 values). The order-status webhook lists `CANCEL` instead of `CANCELLED` and no `PARTIALLY_SHIPPING` | doc | [Get Order List](external/tiktok-shop/get-order-list.md); [Order status change](external/tiktok-shop/webhook-1-order-status-change.md) |
| V11 package + shipping-document paths | ✅ package / ➖ label | `GET /fulfillment/202309/packages/{package_id}`. Label API not used: labels are printed from the seller dashboard (2026-12-02) | doc | [Get Package Detail](external/tiktok-shop/get-package-detail.md) |

## 2. Endpoints

### 2.0 Rules for every call (from the general pages)

- **URL:** `https://open-api.tiktokglobalshop.com/{category}/{version}/{resource}`. The version
  is per endpoint, not global: copy method and path from each reference page. Wrong method →
  `36009010`, wrong path → `36009009`. ([Methods and endpoints](external/tiktok-shop/methods-and-endpoints.md))
- **Timestamp window:** now − 5 min to now + 30 s, 10-digit seconds. ([Common parameters](external/tiktok-shop/common-parameters.md))
  Confirmed by call: −301 s and −600 s fail ("must not be earlier than 5 minutes"), +600 s fails
  ("must not exceed the current time by more than 30 seconds"), both `36009004` / HTTP 400.
- **Error codes vs our Shopee handling** (`shopee_service.shopee_request`). `36009004` is reused
  for several failures: branch on the message as well, never on the code alone. ([Common errors](external/tiktok-shop/common-errors.md))

| Situation | Shopee (what we handle today) | TikTok | Our reaction |
|---|---|---|---|
| Access token expired | `invalid_access_token`, `error_access_token` | `105002` | Refresh once, retry |
| Token invalid / wrong shop | same as above | `36009004` + "x-tts-access-token header is invalid"; `101000`. **Call:** a garbage token gives HTTP 401 `36009005` "The 'access_token' header is invalid" | Refresh once; if it fails, circuit opens |
| Refresh token dead | refresh returns no token → circuit opens | **Call:** a garbage refresh token gives HTTP **200** with `36004005` "can not find related auth record". A reused (already rotated) refresh token still works (F17). ❓ an expired or revoked one | Circuit opens, manual re-auth. Check `code`, not the HTTP status |
| Auth code used or expired | — | `36004004` | Get a new code (manual script) |
| Rate limit | HTTP 429, `request_limit_exceeded`, `frequency_limited` | HTTP 429 / `36009002`, may send `Retry-After` | Back off, honour `Retry-After` |
| IP not allowed | `source_ip_undeclared` (we store the IP) | `36009033` | Same: record the IP, admin adds it in Partner Center |
| Missing scope | — | `105005` (HTTP 401; seen by call) | Config problem: re-authorize with the scope. Also seen for ~20 min after a scope was added, with the scope already in `granted_scopes` (F16) |
| Bad signature | — | `106001` (HTTP 401; confirmed by call) | Bug: no retry |
| Missing / unwanted `shop_cipher` | — | `106013` (HTTP 400; missing one confirmed by call) / `36009004` + "not required" | Bug: no retry |
| Invalid parameter | — | **Call:** `page_size` 101 → HTTP 400 `36009004` "PageSize is invalid"; 51 detail ids → HTTP **200** `98001004` "cannot exceed 50" | Bug: no retry |
| Timeout | — | `36009007` | Retry, or smaller requests |

### 2.1 Per endpoint

To gather (spec §3), each saved to `docs/external/tiktok-shop/` with its **Errorcode** section:

- [x] Get Authorized Shops (`shops`)
- [x] Search Orders (`orders-search`): mirrors `get_order_list`
- [x] Get Order Detail (`order-detail`): mirrors `get_order_detail`
- [x] Get Package Detail (`package`): tracking, mirrors `get_mass_tracking_number`
- [x] ~~Get Package Shipping Document (`label`)~~: not used, labels are printed from the seller dashboard
- [x] Rate limits page, and API versioning page
- [x] Webhooks: order status change, package update, authorization expiring, deauthorization
- [x] Extra: Get Logistics Tracking (not needed for our flow)

One block per endpoint you checked. Copy the block as often as needed. Leave a line empty
rather than guessing; write "doc says X, call shows Y" when they disagree.

### GET /authorization/202309/shops — `shops`

- **Doc page:** [Get Authorized Shops](external/tiktok-shop/get-authorized-shops.md)
- **Scopes:** `seller.authorization.info`, `seller.fs.order&fufillment.management`
- **Request:** no `shop_cipher` (the call that hands it out)
- **Call (2026-12-05):** 100–350 ms. `seller.authorization.info` alone is enough; the token never
  listed `seller.fs.order&fufillment.management`. `GET /seller/202309/shops` gave the same `105005`
  while the scope was still settling
- **Response:** `shops[]`: `id`, `name`, `region`, `seller_type` (`LOCAL`/`CROSS_BORDER`), `cipher`, `code`
- **Errors:** `36009003` internal → retry

### POST /order/202309/orders/search — `orders-search`, mirrors `get_order_list`

- **Doc page:** [Get Order List](external/tiktok-shop/get-order-list.md)
- **Scopes:** `seller.order.info`, `seller.fs.order&fufillment.management`
- **Request:** query `page_size` (1–100, required), `page_token`, `sort_field`, `sort_order`,
  `shop_cipher`. Body (all optional): `order_status` (one), `create_time_ge/lt`,
  `update_time_ge/lt`, `shipping_type`, `buyer_user_id`, `is_buyer_request_cancel`, `warehouse_ids`
- **Response:** `orders[]` (full orders), `next_page_token`, `total_count`
- **Errors:** `36009003` internal → retry
- **Differs from Shopee:** returns full orders, not just SNs (see F8); can filter by
  `update_time` (F9); 100 per page instead of Shopee's 100 SNs then 50 details
- **Call (2026-12-05):** 150–190 ms; `total_count` 0 for 2, 7, 90 and 1000 days, by create and by
  update time (no orders yet). `page_size` 101 → `36009004`
- **Call (2026-12-11):** 5 orders, 290–690 ms; `page_token` paging works (`page_size` 2 → 3 pages)

### GET /order/202309/orders — `order-detail`, mirrors `get_order_detail`

- **Doc page:** [Get Order Detail](external/tiktok-shop/get-order-detail.md)
- **Scopes:** as search
- **Request:** `ids` 1–50, comma-separated; `shop_cipher`
- **Response:** same order object as search, plus four payment fields we don't use
- **Errors:** `21008111` order not in this shop; `10002014/10002015/10037002-4/10006402/36009003`
  → retry, then give up. One bad id fails all 50
- **Call (2026-12-05):** differs from the doc. 50 unknown ids → `code` 0 with 50 stubs
  (`has_updated_recipient_address`, `packages: []`, **no `id`**), not `21008111` (F18). One real + one unknown id → the real order plus one stub. 51 ids →
  HTTP 200 `98001004` "the number of order_id cannot exceed 50"

### GET /fulfillment/202309/packages/{package_id} — `package`, mirrors `get_mass_tracking_number`

- **Doc page:** [Get Package Detail](external/tiktok-shop/get-package-detail.md)
- **Scopes:** `seller.fulfillment.basic`, `seller.fs.order&fufillment.management`
- **Response:** `package_status`, `package_sub_status`, `tracking_number`, `orders[]` (several when
  combined), `split_and_combine_tag` (`DEFAULT`/`COMBINE`/`SPLIT`), `order_line_item_ids`,
  `shipping_provider_name`, `handover_method` (`PICKUP`/`DROP_OFF`), `pickup_slot`, addresses, weight
- **Errors:** `10006402`, `36009003` internal → retry
- **Differs from Shopee:** one package per call, no batch. Usually not needed: the order already
  carries `tracking_number` per line (F8)

### GET /logistics/202604/orders/{order_id}/tracking — not mirrored

- **Doc page:** [Get Logistics Tracking](external/tiktok-shop/get-logistics-tracking.md); scope `seller.logistics`; version **202604**
- Carrier events per parcel (`newest_tracking_no`, `track_list[]`). Not needed: we don't show
  carrier progress. Errors `11007009` (unsupported order), `11007010` (busy, retry)

### Template for further endpoints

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
| UNPAID | Placed, not paid | UNPAID | | suggest no | |
| ON_HOLD | Paid, buyer can still cancel freely | — | | suggest no | |
| AWAITING_SHIPMENT | Ready to ship, nothing shipped | READY_TO_SHIP | | suggest yes | |
| PARTIALLY_SHIPPING | Some items shipped, not all | — | | suggest yes (the rest) | |
| AWAITING_COLLECTION | Shipping arranged, waiting for the carrier | PROCESSED | | suggest yes | |
| IN_TRANSIT | Collected, on the way | SHIPPED | | | suggest yes |
| DELIVERED | Delivered | TO_CONFIRM_RECEIVE | | | suggest yes |
| COMPLETED | Done, no returns | COMPLETED | | | suggest yes |
| CANCELLED | Cancelled (webhook spells it `CANCEL`) | CANCELLED | | | |

Your call: "Correct map", and whether the suggestions hold. Per line there is also
`package_status` (`TO_FULFILL`, `PROCESSING`, `FULFILLING`, `COMPLETED`, `CANCELLED`).

## 4. Order shape (spec §5.3)

| Question | Answer | How |
|---|---|---|
| Real ship-by deadline field | `rts_sla_time` = latest ship time. `shipping_due_time` = auto-cancel if not `AWAITING_COLLECTION` by then; `collection_due_time` = auto-cancel if not `IN_TRANSIT`. `fast_rts_sla_time` (SEA) for fast fulfilment | doc |
| Order id: type, length, starts with digits? | String of 18 digits (`5875••••••••••8325`), so it starts with digits | both |
| `product_id` / `sku_id`: type, max length (BIGINT?) | Strings; samples are 19 digits starting with `17`/`27`, real ones are 19 digits starting with `17`. Both fit BIGINT (max 9223372036854775807): the real ones use about 19% of the range | both (test products) |
| Line items one per unit, or with quantity? | One per unit: no quantity field | doc |
| Bundles and variants: how they arrive | Variant = `sku_id` + `sku_name`. Virtual bundle = one line with `combined_listing_skus[]` (`seller_sku`, `sku_count`) and `sub_item_info[]` (each component unit, own `package_id`, `tracking_number`, `warehouse_id`) | doc |
| `seller_sku` = our catalog SKU? | | |
| Packages: one per order, split, combined? | All three: `split_or_combine_tag` on the order, `split_and_combine_tag` on the package, a package lists several `orders[]`; webhook 4 reports combine/split changes | doc |
| Tracking number appears at status | `AWAITING_COLLECTION` (package `PROCESSING`/`RTS`, `rts_time` set): number on the order, every line and the package. Absent at `AWAITING_SHIPMENT`; ❓ whether a number survives cancellation (the cancelled test orders had none, and no `rts_time`) | both |
| City in Indonesian `district_info` (which level name) | Levels L0–L4 with `address_level_name`. **City = `L2`, level name `city`** (L1 `province`, L3 `Sub-district`, L4 `Urban Community`; L3/L4 values masked). Names come in English ("South Jakarta"). Empty for `CANCELLED` | both |
| Unread keys worth keeping | `update_time` (incremental sync), `split_or_combine_tag`, `is_on_hold_order`, `shipping_type`, `delivery_type`, `fulfillment_type`, `warehouse_id`, `is_gift` (line), `cancel_reason`, `seller_note` | doc |
| Buyer-data retention rule | | |
| `compat` finding codes seen (code × count) | `id_matches_sn_pattern` × 5 (blocker), `lines_per_unit` × 3, `no_city_expected` × 3, `tracking_matches_sn_pattern` × 1 | call |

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
| F1 | auth | Same shape as Shopee: a one-off code from the authorization redirect, exchanged for an access + refresh pair. The code expires in **30 min** and works **once** | The first token exchange stays a manual, detached script like `shopee_get_token.py` (run by hand, tokens into Redis), not part of the server | doc ([Authorization overview](external/tiktok-shop/authorization-overview.md)) |
| F2 | auth | Access token 7 days; refresh token = authorization length; renewal is the seller re-authorizing. An "Upcoming authorization expiration" webhook fires 30 days before; deauthorization has its own webhook | Polling can't see these: either subscribe to the two webhooks or alarm on `refresh_token_expire_in` ourselves (Shopee: we only learn from dead-token errors) | doc ([Seller authorization guide](external/tiktok-shop/seller-authorization-guide.md)) |
| F3 | auth | During development, live sellers can't authorize the app; testing uses a Seller Center test account from **Development Shops** in Partner Center | The sandbox session needs a development shop first; real-shop facts (label, real ids) wait for app approval | doc ([Seller authorization guide](external/tiktok-shop/seller-authorization-guide.md)) |
| F4 | auth | Scopes are enabled per app before authorization, and the token reports `granted_scopes` | Record the exact scopes we need (orders, fulfillment, labels); a missing scope is an auth-time problem, not a call-time one | doc ([Authorization overview](external/tiktok-shop/authorization-overview.md) "Enable API Scope") |
| F5 | errors | The error model maps one-to-one onto what `shopee_request` already handles (§2.0 table): expiry → refresh → circuit, rate limit → backoff, IP allow list → record the IP | The adapter can reuse the request pipeline's shape; only the code → reaction table differs per marketplace | doc ([Common errors](external/tiktok-shop/common-errors.md)) |
| F6 | errors | `36009004` covers about ten different failures (signature missing, bad token, bad app key, timestamp, unwanted cipher…) | Error handling must look at the message too, unlike Shopee's distinct `error` strings | doc ([Common errors](external/tiktok-shop/common-errors.md)) |
| F7 | limits | Timestamp window is 5 min back, 30 s ahead | Server clock must be NTP-synced; a fast clock fails sooner than a slow one | doc ([Common parameters](external/tiktok-shop/common-parameters.md)) |
| F8 | orders | Search returns full orders (the same fields as Get Order Detail minus four payment fields), and each line carries `package_id` and `tracking_number` | The future adapter needs **one** call per page of ≤100 orders, against three for Shopee (list, details per 50, tracking). Answers SQ2: drop the detail step; Get Order Detail stays for single re-fetches | doc ([Get Order List](external/tiktok-shop/get-order-list.md), [Get Order Detail](external/tiktok-shop/get-order-detail.md)) |
| F9 | orders | Search can filter and sort by `update_time` | Incremental sync ("changed since last run") instead of our per-status `create_time` windows: fewer calls, and late status changes on old orders aren't missed | doc ([Get Order List](external/tiktok-shop/get-order-list.md)) |
| F10 | orders | Virtual bundles are TikTok-side: one line with its components and counts | BOM question: resolve by the bundle's `seller_sku` (our BOM) or trust TikTok's components? Clash if both define the bundle | doc ([Get Order Detail](external/tiktok-shop/get-order-detail.md)) |
| F11 | orders | One package can hold several orders (combine) and one order several packages (split); webhook 4 announces changes | Outbound matching per package, not per order; `split_up` alone doesn't cover combine | doc ([Get Package Detail](external/tiktok-shop/get-package-detail.md), [Package update](external/tiktok-shop/webhook-4-package-update.md)) |
| F12 | limits | No fixed quota: dynamic per app × shop; baseline 3–10 req/s for read/sync APIs; 429 or `36009002`, `Retry-After` in seconds **or an HTTP date**; 503 is not a rate limit | Our Shopee backoff fits; parse both `Retry-After` forms; treat 503 separately | doc ([Rate limits](external/tiktok-shop/rate-limits.md)) |
| F13 | versions | Versions are per endpoint (Get Logistics Tracking is 202604); an old version stays at least 2 months after a new one, retirement announced 2 months ahead | Pin each path's version in the adapter; watch the changelog | doc ([API versioning](external/tiktok-shop/api-versioning.md)) |
| F14 | webhooks | Webhooks: 1 order status, 4 package update, 6 deauthorization, 7 expiring authorization (daily from 30 days before) | Webhooks would need a public HTTPS endpoint (we have the tunnel). Polling covers 1 and 4; 6 and 7 are the only way to learn about auth ending early | doc (webhooks 1/4/6/7) |
| F15 | tracking | We only need the carrier's tracking number, as with Shopee. Search Orders returns it per line and per order | No tracking call in the normal flow (Shopee needs `get_mass_tracking_number`). Get Package Detail only as a fallback when a shipped package has no number (spec SQ6) | doc |
| F16 | auth | A Development Shop is authorized through the link the Development Shop console generates (`sandbox.py auth-link` builds the real-shop link). A scope added to the app was in the new token's `granted_scopes` at once, yet calls needing it got `105005` for about 20 minutes | Allow for delay after a scope change: re-authorize, then wait before treating `105005` as a real config problem | call (2026-12-05) |
| F17 | auth | Refresh rotates **both** tokens; the old access token and the old refresh token keep working (the old refresh token minted yet another pair). `refresh_token_expire_in` is fixed at authorization (~90 days) and refreshing doesn't extend it | Unlike Shopee, a lost refresh write isn't fatal. The 90-day end is hard: only the seller re-authorizing renews it, so alarm well before (F2, webhook 7) | call (2026-12-05) |
| F18 | orders | Get Order Detail with unknown ids succeeds (`code` 0) and returns id-less stubs, one per id, instead of failing with `21008111` | The adapter must check each returned order has an `id` and match by id, never by position; treat a stub as "not found" | call (2026-12-05) |
| F19 | errors | Some errors arrive with HTTP 200 (`36004005` bad refresh token, `98001004` too many ids); others with 400/401 | Decide success on `code` == 0 only, never on HTTP status (V4) | call (2026-12-05) |
| F20 | barcodes | All 5 order ids (18 digits) match the client's `^\d{6}` Shopee-SN rule, and so does the one tracking number seen (15 digits, from a virtual test carrier) | A scan of one passes the client's check, costs a Shopee sync and ends in "not found"; it can't claim a wrong order ([MARKETPLACE_DELTA.md](MARKETPLACE_DELTA.md) Round 1). What the real label encodes decides the barcode rules | call (2026-12-11) |
| F21 | orders | Search and detail return the same orders: detail adds `payment_method_code`, and `sku_image` differs. Everything else is equal | Confirms F8 / SQ2: no detail step. Don't treat a changed `sku_image` as an order change | call (2026-12-11) |
| F22 | orders | The three cancelled orders were cancelled by `SYSTEM` 0.7–4.2 h after `cancel_order_sla_time`, before `collection_due_time`, with no `rts_time`, though the reason says "collection time out". On the shipped order `cancel_order_sla_time` equals `collection_due_time`, on the unshipped one `shipping_due_time` | `cancel_order_sla_time` looks like the one live auto-cancel deadline (3 orders, sandbox). Don't branch on the reason text | call (2026-12-11) |
| F23 | orders | `recommended_shipping_time` is in **milliseconds**; every other `*_time` is in seconds | Don't convert `*_time` fields uniformly | call (2026-12-11) |
| F24 | orders | `commerce_platform` is on every order (`TIKTOK_SHOP` on all 5) | The doc lists `TOKOPEDIA` and `TIKTOK_SHOP_APP` too (SEA only), so this tells them apart; not yet seen on a real Tokopedia order (F28) | call (2026-12-11) |
| F25 | packages | Splitting a test order by hand: the order's tag became `split` (**lowercase**; the doc says `SPLIT`), both packages say `SPLIT`, each line carries its new `package_id`. The old package id is **gone**: no longer on the order, and Get Package Detail gives `21011005` "non-existent" | **Split support deferred** (maintainer, 2026-12-11: operations never split, on either seller console). Unlike Shopee's `split_up`, the tag followed a real split; compare it case-insensitively. Still reuse T16.3 (#59): supersede stored packages the order no longer lists. Log a warning if the tag ever appears. Splits TikTok makes itself: not ruled out, webhook 4 names `ADDRESS_UPDATE_SPLIT`, `PARTLY_CANCEL_SPLIT`, `SPLIT_BY_SKU_CANCEL` | call (2026-12-11) + doc |
| F26 | orders | Status pairs (order / package): `AWAITING_SHIPMENT`/`TO_FULFILL`, `AWAITING_COLLECTION`/`PROCESSING`, `IN_TRANSIT`/`FULFILLING`, `DELIVERED`/`COMPLETED`, `CANCELLED`/`CANCELLED`. The tracking number stays from `AWAITING_COLLECTION` on | A package is `COMPLETED` while its order is only `DELIVERED`: map from the order status, not the package status | call (2026-12-11) |
| F27 | orders | An `ON_HOLD` order is paid but has no packages, no carrier, an empty address and **no deadline** (no `rts_sla_time`, no `shipping_due_time`). `is_on_hold_order` was **false** on it; line `display_status` was `UNKNOWN` | Our `ship_by` column is NOT NULL, so such an order can't be stored as is. Recommended: skip `ON_HOLD` in the sync until it becomes `AWAITING_SHIPMENT`. Use `status`, never `is_on_hold_order` | call (2026-12-11, one order) |
| F28 | sandbox | The test console can't create unpaid orders, bundles or Tokopedia orders. For region ID it does show a Tokopedia / TikTok Shop banner | **Skipped, treated as unknown** (maintainer, 2026-12-11): check on real orders. Never skip them silently: Tokopedia is the main focus, so report them loudly ([MARKETPLACE_DELTA.md](MARKETPLACE_DELTA.md) Round 1) | maintainer (console) |
| F29 | orders | **Real shop, 30 days** (`real_shop.py`, masked; volumes left out). One `LOCAL` ID shop serves both platforms; about three quarters of its orders are `TOKOPEDIA`. The fields, id formats (order 18 digits, package 19) and statuses are the same; only incidental ones differ (e.g. `postal_code` and `payment.shipping_insurance_fee` only on Tokopedia). Every order mapped without failing | One connection, one adapter; `commerce_platform` is only a label. Settles the Tokopedia part of F28 | real run, maintainer (2026-12-11) |
| F30 | orders | **37% of order lines have no `seller_sku`**: 18% of Tokopedia orders and 31% of TikTok Shop's have at least one. Cancelled orders are counted too | Such a line has only its listing name, so stock can't follow it. Fill the SKUs in Seller Center, or map `sku_id` as the marketplace BOM does for Shopee. Not checked: whether the SKUs that are there match ours | real run |
| F31 | orders | **70% of Tokopedia orders are same-day or instant** (6% on TikTok Shop), cancelled ones included. Couriers on Tokopedia: Anteraja, Gojek, J&T Express, J&T Cargo, Grab, Paxel | Sync delay matters far more than on regular delivery. Weigh it in MQ5 | real run |
| F32 | barcodes | Tracking formats (A letter, 9 digit): 2A+10 digits; 3A or 4A, a separator, 11 digits; 2A-99-9 digits; a 25-character mix with two separators (by count, Grab's); and **12 digits only** (by count, J&T Cargo's), which matches the client's `^\d{6}` rule, as every order id does | Length tells them apart: order id 18, J&T Cargo 12. What the label's barcode holds is still MQ8 | real run |
| F33 | orders | 9% of orders have no package and, in equal number, no deadline (so `ship_by` can't be filled); fewer than the cancelled ones, so probably cancelled early. No shipped order lacked a tracking number. Some cancelled Tokopedia orders have no `cancel_reason`, and a TikTok Shop one has a reason without being `CANCELLED` | Use `status` for cancellation, never the reason. Don't insert an order without a deadline. Confirms SQ6 | real run (cause inferred) |
| F34 | packages | Two TikTok Shop orders carry `split_or_combine_tag` `combined`: one parcel can hold several orders. No bundle, split, `UNPAID`, `ON_HOLD` or `PARTIALLY_SHIPPING` order appeared | Combined parcels exist and one label then stands for several orders. The unseen cases stay unknown and loud | real run |
| F35 | barcodes | **Shopee's own formats** (`shopee_format_report.py` on the server). Every order number has 14 characters and starts with a valid date; one was digits only. Item and variant ids have 9 to 12 digits. 60% of the tracking numbers stored are digits only (J&T Cargo 12, Anteraja Sameday 14, SPX Instant and Sameday 19) | So the `^\d{6}` rule already lets most Shopee tracking numbers through today: F20 and F32 add nothing new. **Length tells order numbers apart** (14 Shopee, 18 TikTok), but not tracking numbers: J&T Cargo, Gojek and Grab look the same on both. Match those by exact lookup across all marketplaces. No listing id clash either: TikTok's have 19 digits | real run, server (2026-12-11) |
| F36 | barcodes | One fifth of the labels scanned at outbound in 30 days match no Shopee order. Nearly all have the J&T Express (about 4 in 5) or J&T Cargo format, and Shopee has no J&T Express orders. About two thirds as many as the TikTok Shop / Tokopedia orders with those couriers | These strays are almost surely TikTok Shop / Tokopedia parcels, and **the barcode scanned is the plain tracking number**, so importing the orders explains them. Claiming scans the order number, so whether the label has that as a barcode is still MQ8 | real run (cause inferred) |
| F37 | outbound | No scan has an instant or same-day courier's format, on either marketplace, though they carry about two thirds of Shopee's orders and 70% of Tokopedia's | Those parcels apparently skip the outbound scan. Ask whether that's intended (MQ12) | real run (cause inferred) |
| F38 | packages | In 86 stored Shopee orders with `split_up` true, none has two live packages | `split_up` marks a re-arranged shipment, never a real split here (confirms #59 and MQ11) | real run |
| F39 | catalog | Shopee's data is clean: 96% of order lines find an item, and the other 4% come from **6 listings** with no SKU and no BOM. No duplicate or untidy SKUs, no BOM errors. 443 of 444 listing BOMs are sets of several items. Only 55 of 1,319 items have stock | The clean-up is mostly TikTok's (F30). Deducting stock hardly matters yet: few items have any | real run |
| F40 | orders | Shopee now sends `cancelled_qty` and `active_qty` per line, and `can_partial_cancel_order`. Our sync reads only the quantity bought | If a buyer cancels part of a line, we'd still ask for all of it. Not seen happening | real run |

**Correction to F30:** TikTok sends one line per unit, so "37% of order lines" means 37% of
*units*; one bulk order can weigh a lot. Per order it is 18% (Tokopedia) and 31% (TikTok Shop).

## 7. Spec questions (§7) and new questions

| Ref | Answer or new question | My preference |
|---|---|---|
| SQ3 webhooks in sandbox? | Docs list them (F14); sandbox delivery not tested | Poll orders; consider webhooks 6/7 only |
| SQ5 first token exchange | Detached CLI, as for Shopee (F1) | Keep it manual |

## 8. Harness fixes needed

Code that the findings prove wrong (the agent fixes these and ticks §4 in the same change).

| File | What | Correct value |
|---|---|---|
| `compat.py` | Bundles, gifts, missing city before payment | Done: `virtual_bundle`, `gift_line`, `no_city_expected` findings |
| `sandbox.py` | Search only by `create_time` | Done: `--by update` |
| `sandbox.py` | Label path | ➖ not used |
| `sandbox.py` | Two responses saved in one second overwrote each other | Done: `-2`, `-3` suffix, with a test |
| `compat.py`, `sandbox.py` | Unverified cases passed silently | Done: `!!! UNKNOWN` on stderr, with tests |
| `README.md` | `auth-link` is for real shops only | Done: Development Shops use the console link |
