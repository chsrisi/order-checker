# Marketplace sandbox findings: session 1

> Working copy of [the template](MARKETPLACE_SANDBOX_FINDINGS_TEMPLATE.md). Feeds [MARKETPLACE_SANDBOX_SPEC.md](MARKETPLACE_SANDBOX_SPEC.md)
> §4 (ticks), §6 (findings) and §7 (answers).
>
> **Never paste buyer data.** No names, phones, addresses, tokens or `out/` contents. Quote
> shapes: field names, types, lengths, an id with digits masked (`5770••••••••••123`, 18 digits).

- **Date:** 2026-12-01 (started)
- **Who:** <maintainer>
- **Sources:** docs only so far
- **Partner Center docs viewed:** 2026-12-01 and 12-02, saved as Markdown in `docs/external/tiktok-shop/`
  ([Authorization overview](external/tiktok-shop/authorization-overview.md), [Seller authorization guide](external/tiktok-shop/seller-authorization-guide.md),
  [Methods and endpoints](external/tiktok-shop/methods-and-endpoints.md), [Common parameters](external/tiktok-shop/common-parameters.md), [Sign your API request](external/tiktok-shop/sign-your-api-request.md), [Common errors](external/tiktok-shop/common-errors.md))
- **Sandbox app / shop:** <region, sandbox or test shop; no keys>
- **Harness commit:** <git short hash of tools/marketplace-sandbox/>

## 1. Assumptions (spec §4)

One row per V-number. **Status:** ✅ confirmed · ✏️ corrected (write the real value) · ❓ still
unknown · ➖ not applicable. **How:** `doc` (official page), `call` (sandbox, give the `out/`
file stem or `request_id`), or `both`.

| # | Status | Real value / correction | How | Source (doc page + section, or call) |
|---|---|---|---|---|
| V1 hosts | ✅ | API host `open-api.tiktokglobalshop.com`, also for the sandbox app (no separate sandbox host). Auth host `auth.tiktok-shops.com`. Seller authorization link (ROW, so Indonesia): `services.tiktokshop.com/open/authorize?service_id=…` | doc | [Methods and endpoints](external/tiktok-shop/methods-and-endpoints.md) "Domains and environments"; [Authorization overview](external/tiktok-shop/authorization-overview.md) |
| V2 signature | ✅ | As assumed. `sign()` reproduces the doc's worked example (`b596b73e…`), now a test. Sign the body bytes exactly as sent | doc | [Sign your API request](external/tiktok-shop/sign-your-api-request.md) "Step-by-step breakdown" |
| V3 token header, query params | ✅ | `x-tts-access-token` header (not signed); `app_key`, `timestamp` (10-digit seconds), `sign` in the query. `shop_cipher` only where the endpoint asks for it: sending it to an endpoint that doesn't want it is an error | doc | [Common parameters](external/tiktok-shop/common-parameters.md); [Common errors](external/tiktok-shop/common-errors.md) "Parameter errors" |
| V4 envelope, success rule | ✅ | `code` 0 = success. Errors also come with HTTP 401/403/404/408/429/5xx | doc | [Common errors](external/tiktok-shop/common-errors.md) |
| V5 token calls, expiry fields | ✏️ | GET, `app_key` + `app_secret` in the query, no signature, `grant_type=authorized_code` (get) / `refresh_token` (refresh), as assumed. **Correction:** `*_expire_in` are Unix timestamps, not durations. Access token 7 days by default; refresh token lasts as long as the seller's authorization. Response also has `user_type` (0 = seller) and `granted_scopes` | doc | [Authorization overview](external/tiktok-shop/authorization-overview.md) "Get Access Token API", "Get Refresh Token API" |
| V6 search body, paging, page_size max | | | | |
| V7 detail ids, max per call | | | | |
| V8 order fields | | | | |
| V9 line_items per unit | | | | |
| V10 status set | | | | |
| V11 package + shipping-document paths | | | | |

## 2. Endpoints

### 2.0 Rules for every call (from the general pages)

- **URL:** `https://open-api.tiktokglobalshop.com/{category}/{version}/{resource}`. The version
  is per endpoint, not global: copy method and path from each reference page. Wrong method →
  `36009010`, wrong path → `36009009`. ([Methods and endpoints](external/tiktok-shop/methods-and-endpoints.md))
- **Timestamp window:** now − 5 min to now + 30 s, 10-digit seconds. ([Common parameters](external/tiktok-shop/common-parameters.md))
- **Error codes vs our Shopee handling** (`shopee_service.shopee_request`). `36009004` is reused
  for several failures: branch on the message as well, never on the code alone. ([Common errors](external/tiktok-shop/common-errors.md))

| Situation | Shopee (what we handle today) | TikTok | Our reaction |
|---|---|---|---|
| Access token expired | `invalid_access_token`, `error_access_token` | `105002` | Refresh once, retry |
| Token invalid / wrong shop | same as above | `36009004` + "x-tts-access-token header is invalid"; `101000` | Refresh once; if it fails, circuit opens |
| Refresh token dead | refresh returns no token → circuit opens | ❓ (not on these pages: check the refresh reference or a call) | Circuit opens, manual re-auth |
| Auth code used or expired | — | `36004004` | Get a new code (manual script) |
| Rate limit | HTTP 429, `request_limit_exceeded`, `frequency_limited` | HTTP 429 / `36009002`, may send `Retry-After` | Back off, honour `Retry-After` |
| IP not allowed | `source_ip_undeclared` (we store the IP) | `36009033` | Same: record the IP, admin adds it in Partner Center |
| Missing scope | — | `105005` | Config problem: re-authorize with the scope |
| Bad signature | — | `106001` | Bug: no retry |
| Missing / unwanted `shop_cipher` | — | `106013` / `36009004` + "not required" | Bug: no retry |
| Timeout | — | `36009007` | Retry, or smaller requests |

### 2.1 Per endpoint

To gather (spec §3), each saved to `docs/external/tiktok-shop/` with its **Errorcode** section:

- [ ] Get Authorized Shops (`shops`)
- [ ] Search Orders (`orders-search`): mirrors `get_order_list`
- [ ] Get Order Detail (`order-detail`): mirrors `get_order_detail`
- [ ] Get Package Detail (`package`): tracking, mirrors `get_mass_tracking_number`
- [ ] Get Package Shipping Document (`label`)
- [ ] Rate limits page, and API versioning page
- [ ] Webhooks: order status change, package update, authorization expiring, deauthorization
      (only to decide polling vs webhooks, SQ3)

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
| F1 | auth | Same shape as Shopee: a one-off code from the authorization redirect, exchanged for an access + refresh pair. The code expires in **30 min** and works **once** | The first token exchange stays a manual, detached script like `shopee_get_token.py` (run by hand, tokens into Redis), not part of the server | doc ([Authorization overview](external/tiktok-shop/authorization-overview.md)) |
| F2 | auth | Access token 7 days; refresh token = authorization length; renewal is the seller re-authorizing. An "Upcoming authorization expiration" webhook fires 30 days before; deauthorization has its own webhook | Polling can't see these: either subscribe to the two webhooks or alarm on `refresh_token_expire_in` ourselves (Shopee: we only learn from dead-token errors) | doc ([Seller authorization guide](external/tiktok-shop/seller-authorization-guide.md)) |
| F3 | auth | During development, live sellers can't authorize the app; testing uses a Seller Center test account from **Development Shops** in Partner Center | The sandbox session needs a development shop first; real-shop facts (label, real ids) wait for app approval | doc ([Seller authorization guide](external/tiktok-shop/seller-authorization-guide.md)) |
| F4 | auth | Scopes are enabled per app before authorization, and the token reports `granted_scopes` | Record the exact scopes we need (orders, fulfillment, labels); a missing scope is an auth-time problem, not a call-time one | doc ([Authorization overview](external/tiktok-shop/authorization-overview.md) "Enable API Scope") |
| F5 | errors | The error model maps one-to-one onto what `shopee_request` already handles (§2.0 table): expiry → refresh → circuit, rate limit → backoff, IP allow list → record the IP | The adapter can reuse the request pipeline's shape; only the code → reaction table differs per marketplace | doc ([Common errors](external/tiktok-shop/common-errors.md)) |
| F6 | errors | `36009004` covers about ten different failures (signature missing, bad token, bad app key, timestamp, unwanted cipher…) | Error handling must look at the message too, unlike Shopee's distinct `error` strings | doc ([Common errors](external/tiktok-shop/common-errors.md)) |
| F7 | limits | Timestamp window is 5 min back, 30 s ahead | Server clock must be NTP-synced; a fast clock fails sooner than a slow one | doc ([Common parameters](external/tiktok-shop/common-parameters.md)) |

## 7. Spec questions (§7) and new questions

| Ref | Answer or new question | My preference |
|---|---|---|
| SQ3 webhooks in sandbox? | | |
| SQ5 first token exchange | Detached CLI, as for Shopee (F1) | Keep it manual |

## 8. Harness fixes needed

Code that the findings prove wrong (the agent fixes these and ticks §4 in the same change).

| File | What | Correct value |
|---|---|---|
| | | |
