# BOM resolution: what the tests cover, and what they don't

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Checked against `dev` @ `9a71a8a` (2026-12-01). Review only, no code changes. Every claim below
comes from reading the source at that commit. Items marked **(unverified)** are inferred from the
code, not reproduced against a database.

Context: we suspect a BOM resolution regression and the prod BOM data is being checked at the
same time. §5 lists read-only SQL that tests each hypothesis against prod.

---

## 1. System map: where BOMs are resolved

There are **two independent implementations** of the same rules:

| Path | Code | Used by |
| --- | --- | --- |
| **A. Batched flattening** (production) | `src/services/order_payload.py`, `_Catalog` | `build_order_responses`, which feeds every order list/WS payload (`shopee_service.build_shopee_order_responses`, `admin.py` order routes, `connection_manager` fan-out), `task_service.order_tasks` (the *Picked* state: required SKUs come from `payload.item_list`), and `expand_lines`, which builds pick task leaf snapshots (`queries/tasks.py:210`) |
| **B. Per-node tree** | `src/services/queries/bom.py` (`get_standard_bom_node_internal`, `get_marketplace_bom_node`) | `GET /admin/bom/tree` only. Since b32de0f the console no longer has a BOM page, so nothing visible calls it. |
| B′. `resolve_shopee_order_bom_tree` | `queries/orders.py:43` | **No production caller.** Only the test oracle uses it (§3.1). |

Resolution rules for one order line (path A, `_components` + `_Catalog`, documented in
`SYSTEM_REFERENCE.md` §7.3):

1. `sku = model_sku or item_sku or ""`, `shopee_id = model_id or item_id`,
   `qty = model_quantity_purchased or 1`. The sync stores `model_id = 0` as `NULL`
   (`queries/orders.py:150`).
2. Marketplace BOM for `shopee_id`: total = `qty × (header.quantity_standard or 1)`. Each detail
   contributes `standard_leaves(component, (detail.quantity_standard or 1) × total)`. A header
   with no details yields a single leaf, `MP:<shopee_id>`.
3. Otherwise, a standard BOM for `sku` (exact string match): `standard_leaves(sku, qty)`.
4. Otherwise the line itself is the leaf. Its name is the warehouse item's name, then the Shopee
   item name, then the SKU.
5. `standard_leaves` recurses with `detail.quantity_standard × qty`. A cycle or an empty BOM
   turns the node into a leaf.
6. Leaves are summed per `(sku, name, location)` in first-seen order.

Not used by the expansion: `bom_headers.quantity_standard`, `factor_f5`, and
`is_not_primary_child` (both levels).

---

## 2. Inventory of the tests that touch BOMs

| Test | Kind | What it actually checks |
| --- | --- | --- |
| `test_services.py::test_marketplace_bom_quantity_multiplication` | unit, MagicMock DB | **Path B only.** Header ×1, one detail ×2, qty 10 → child qty 20. The mock picks results by matching SQL text substrings. |
| `test_bom_routes.py::test_tree_rejects_non_positive_qty` | unit, route | `qty=0` returns 422 |
| `test_bom_routes.py::test_tree_keeps_node_shape` | unit, route | The resolver is monkeypatched; this only checks serialization (`exclude_unset`) |
| `test_bom_routes.py::test_bom_routes_have_response_models` | unit, OpenAPI | Schema has `$ref` |
| `test_routers.py::test_bom_router_selectors` | unit, router fn | Resolvers monkeypatched. Checks the sku/shopee_id selector and `strip()`. The 400 cases pass `actor` positionally into `qty`; they pass only because the 400 fires first. |
| `integration/test_order_payload_pg.py::test_payload_matches_reference_and_fills_new_fields` | PG + seed | **The only correctness test of path A for orders.** Compares path A against an oracle built on path B (§3.1), on seed data. Also asserts nested BOM leaves for DEV0003. |
| `integration/test_order_payload_pg.py::test_query_count_is_independent_of_order_count` | PG + seed | Query count is bounded (≤ 10, and few + 2) |
| `integration/test_order_payload_pg.py::test_bom_headers_load_in_one_query` | PG + seed | `get_bom_headers` runs in 1 query |
| `integration/test_tasks_pg.py::test_pick_task_stores_the_bom_leaves_at_creation` (+ pick tests) | PG, both modes | `expand_lines`: one-level standard BOM (B01_001 → 2×A01_001 + 1×A01_002), entered BUNDLE×2 + FLOUR×1 → leaves summed {FLOUR:5, SUGAR:2}. The snapshot is immune to later BOM edits. |
| `integration/test_task_routes_pg.py::test_claimed_orders_are_tasks_until_picked` | PG, both modes | **The only test of an order line resolved by `model_sku` through a standard BOM** (path A step 3). One level, no `model_id`/`item_id`. Checks `required_skus == 2` and the Picked transition. |
| `integration/test_seed_dev_pg.py`, `test_migrations_pg.py` | PG | Only count BOM rows or check that tables exist |

### Seed data shape (`scripts/seed_dev/seed.py`), which path A is mostly tested on

- 2 standard BOMs (`Z90_010` → 2×001 + 1×002; `Z90_011` → 1×Z90_010 + 1×003, two levels deep),
  all header `quantity_standard = 1`.
- 3 marketplace BOMs, all header `quantity_standard = 1`; detail qty 1 or 2.
- **Every seeded order line has `item_id == model_id == shopee_id`, no `item_sku`/`model_sku`,
  and a marketplace BOM that exists.**

---

## 3. What the tests do NOT cover

### 3.1 Structural weaknesses

1. **The oracle isn't independent.** `_reference_components` calls the same production
   functions as path B and repeats the same `model_id or item_id` / `model_sku or item_sku`
   selection rule. A wrong *rule* (as opposed to a mismatch between A and B) passes both sides.
   The test proves that A equals B. It doesn't prove that either one is right.
2. **The comparison only runs on seed data**, and the seed only exercises the marketplace path
   with matching IDs. On orders, steps 3 and 4 of §1 are never compared against the oracle.
3. **No unit tests for `_Catalog`.** Nothing exercises `standard_leaves`, `marketplace_leaves`,
   `expand_line` or `load_standard_closure` directly with targeted fixtures.
4. **Path B's unit test uses a SQL-substring MagicMock.** Its branch order depends on table
   names inside the rendered SQL (`bom_headers` is a substring of `bom_headers_marketplace`).
   It would stop matching silently if a query changed shape.
5. **Ordering is only implicitly tested.** Path A sorts details `ORDER BY id`. The oracle's
   per-node queries have no `ORDER BY`, so the test depends on PostgreSQL returning rows in
   heap order. Not a prod bug, but a flaky-oracle risk once rows are updated.

### 3.2 Untested behaviour (likely regression suspects first)

| # | Case | What the code does | Risk in prod | Tested? |
| --- | --- | --- | --- | --- |
| G1 | **Variant line whose marketplace BOM is keyed by `item_id`** (line has `model_id ≠ item_id`, BOM row only for `item_id`) | Looks up `model_id` only. **No fallback to `item_id`.** Falls through to the standard BOM by SKU, or to the raw SKU. | High if prod BOMs are keyed by item for variant listings | ❌ the seed has `item_id == model_id` |
| G2 | **Line with both a marketplace BOM and a SKU** | The marketplace BOM wins. A wrong or stale MP BOM shadows a correct standard BOM. | Medium | ❌ seed lines have no SKU |
| G3 | **SKU text mismatch** (trailing space, lowercase, `\n`) between `model_sku`/`item_sku` and `bom_headers.sku` / `items.sku` | Exact `IN (...)` / dict lookup, no normalization. Only `/admin/bom/tree` strips. The line falls through to a raw leaf with the wrong SKU, and that leaf can never be picked. | Medium to high on hand-typed Shopee SKUs | ❌ |
| G4 | **Marketplace header without details** | One leaf `MP:<id>` with no location, which can never be picked. The order stays in a non-Picked state in `order_tasks`. | Medium | ❌ |
| G5 | **Standard header with no details** | The parent SKU itself becomes the leaf | Low/medium | ❌ |
| G6 | **`bom_headers.quantity_standard ≠ 1`** (a batch/yield header) | Ignored. Components are counted per 1 parent regardless. | Depends on data meaning | ❌ the seed always uses 1 |
| G7 | **Marketplace detail/header `quantity_standard` = 0 or NULL** | `or 1`: both 0 and NULL become 1, so a 0 never zeroes the quantity | Low/medium | ❌ |
| G8 | **Standard detail `quantity_standard = 0`** | Leaf with qty 0. It shows in the payload, and `order_tasks` requires qty 0 (it counts as done only if picked == 0). | Low | ❌ |
| G9 | **Cycle** (A→B→A, or self-reference) | Cut via `visited`. The repeated SKU becomes a leaf. | Low, but quantities are silently wrong | ❌ |
| G10 | **Depth > 2** | Closure loads one level per query; correct but untested past 2 | Low | partial (depth 2) |
| G11 | **Same component listed twice in one BOM** | Summed | Low | ❌ |
| G12 | **Same SKU as a direct line and as a BOM leaf, not in `warehouse.items`** | Names differ (`raw.item_name` vs the SKU), so it shows as **two rows with the same `component_sku`**. `order_tasks` re-sums by SKU (fine). Clients rely on the F2 merge. | Low | ❌ |
| G13 | **`model_quantity_purchased` = 0/NULL** | `or 1`: a 0 becomes 1 | Low | ❌ |
| G14 | **`is_not_primary_child = true`** | Included in the payload like any other child. Only path B exposes the flag. | Depends on meaning | ❌ |
| G15 | **Path A vs path B divergence for `/admin/bom/tree`** | Same multipliers. Path B includes `is_not_primary_child`. Nothing compares them outside the seed. | Low | partial |
| G16 | **Single vs multi `STOCK_LOCATION_MODE` on order payloads** | `location` comes from `WarehouseItem.location` (derived bins). The payload PG tests run the seed in `multi` only. | Low | ❌ for orders (✅ for tasks) |
| G17 | **Client-side aggregation** (Android / console "BOM lines sharing a SKU are one requirement", F2) | Not a backend concern | — | outside the backend suite |

### 3.3 Regression history worth knowing

- `5c86c04` (T4.5) replaced per-order resolution (path B′) with path A. The oracle test was
  written then, on seed data.
- `f3380c3` (T5.3) removed the `resolve_standard_bom` chain as dead code.
- `18eca0f` (T9.1) extracted `expand_line`. The diff keeps the exact behaviour
  (`sku and standard.get(sku) is not None`, same name fallback). Tasks now share it.
- `b32de0f` removed the console BOM page, so there's no UI to see how a SKU or listing resolves.
  The API `/admin/bom/tree` still exists.
- None of these changed the G1/G3 rules. If prod broke recently, the trigger is more likely
  **data** (new variant listings, BOMs keyed differently, SKU typos) than code. **(unverified)**

---

## 4. Recommended tests (once the prod data check shows which cases are real)

Each fix comes with a test that fails without it (working agreement). Proposed, not written:

1. **`_Catalog` unit tests on PG** (`integration/test_order_payload_pg.py` or a new
   `test_bom_resolution_pg.py`), each with a hand-computed **expected list** rather than the
   oracle:
   G1 (model vs item id), G2 (MP shadows standard), G3 (whitespace/case SKU), G4, G5, G6,
   G7/G8 (0/NULL qty), G9 (cycle and self-loop), G11, G12, depth 3.
2. Seed a **variant listing** (`model_id ≠ item_id`) and a **SKU-only line** so the oracle test
   covers steps 3 and 4 as well.
3. Keep the oracle, and add `ORDER BY id` to the per-node detail queries in path B so both sides
   order rows the same way.
4. Run the payload tests in both `STOCK_LOCATION_MODE`s.
5. Fix `test_bom_router_selectors` so the 400 cases pass `qty` explicitly.

Decisions for the maintainer (each with a recommendation):

| Q | Question | Recommendation |
| --- | --- | --- |
| Q1 | G1: fall back from `model_id` to `item_id` when no MP BOM exists for the model? | Yes, if prod has item-keyed BOMs for variant listings (SQL 1). Small change in `_components`, plus mirroring it in B′. |
| Q2 | G3: normalize SKUs (`strip`, upper?) at sync time or at lookup? | Strip at sync (`_item_rows`), so the stored data is clean. Case-fold only if SQL 3 shows case mismatches. |
| Q3 | G4/G5: should empty BOMs be an error the admin sees, rather than a silent leaf? | Report them in an admin data-quality check; keep the leaf behaviour. |
| Q4 | G6: does `bom_headers.quantity_standard` mean yield (divide) in prod data? | Leave it ignored unless SQL 5 shows values other than 1. |

---

## 5. Read-only SQL for the prod BOM data check

Active orders = `done = false AND status IN ('READY_TO_SHIP','PROCESSED','RETRY_SHIP')`.

```sql
-- 1 (G1) variant lines that miss their MP BOM by model_id but would hit it by item_id
SELECT l.order_sn, l.item_id, l.model_id, l.model_sku, l.item_sku
FROM shopee.order_item_list l JOIN shopee.orders o USING (order_sn)
WHERE o.done = false AND o.status IN ('READY_TO_SHIP','PROCESSED','RETRY_SHIP')
  AND l.model_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM warehouse.bom_headers_marketplace h WHERE h.shopee_id = l.model_id)
  AND EXISTS     (SELECT 1 FROM warehouse.bom_headers_marketplace h WHERE h.shopee_id = l.item_id);

-- 2 lines that resolve to nothing pickable (no MP BOM, no standard BOM, SKU not an item)
SELECT l.order_sn, l.item_id, l.model_id, coalesce(l.model_sku, l.item_sku) AS sku
FROM shopee.order_item_list l JOIN shopee.orders o USING (order_sn)
WHERE o.done = false AND o.status IN ('READY_TO_SHIP','PROCESSED','RETRY_SHIP')
  AND NOT EXISTS (SELECT 1 FROM warehouse.bom_headers_marketplace h
                  WHERE h.shopee_id = coalesce(l.model_id, l.item_id))
  AND NOT EXISTS (SELECT 1 FROM warehouse.bom_headers b
                  WHERE b.sku = coalesce(nullif(l.model_sku, ''), l.item_sku))
  AND NOT EXISTS (SELECT 1 FROM warehouse.items i
                  WHERE i.sku = coalesce(nullif(l.model_sku, ''), l.item_sku));

-- 3 (G3) SKUs that only match after trimming / case folding
SELECT DISTINCT coalesce(nullif(l.model_sku, ''), l.item_sku) AS raw_sku, i.sku AS item_sku
FROM shopee.order_item_list l
JOIN warehouse.items i
  ON upper(btrim(i.sku)) = upper(btrim(coalesce(nullif(l.model_sku, ''), l.item_sku)))
WHERE i.sku <> coalesce(nullif(l.model_sku, ''), l.item_sku);

-- 4 (G4/G5) empty BOMs
SELECT 'mp' AS kind, h.shopee_id::text AS id FROM warehouse.bom_headers_marketplace h
WHERE NOT EXISTS (SELECT 1 FROM warehouse.bom_details_marketplace d WHERE d.shopee_id = h.shopee_id)
UNION ALL
SELECT 'std', b.sku FROM warehouse.bom_headers b
WHERE NOT EXISTS (SELECT 1 FROM warehouse.bom_details d WHERE d.bom_header_id = b.id);

-- 5 (G6/G7/G8) quantities other than 1 or unusual values
SELECT 'std_hdr' AS t, quantity_standard, count(*) FROM warehouse.bom_headers GROUP BY 2
UNION ALL SELECT 'std_dtl', quantity_standard, count(*) FROM warehouse.bom_details
  WHERE quantity_standard IS NULL OR quantity_standard <= 0 GROUP BY 2
UNION ALL SELECT 'mp_hdr', quantity_standard, count(*) FROM warehouse.bom_headers_marketplace GROUP BY 2
UNION ALL SELECT 'mp_dtl', quantity_standard, count(*) FROM warehouse.bom_details_marketplace
  WHERE quantity_standard IS NULL OR quantity_standard <= 0 GROUP BY 2;

-- 6 (G2) active lines where an MP BOM shadows a standard BOM on the line's SKU
SELECT l.order_sn, coalesce(l.model_id, l.item_id) AS shopee_id,
       coalesce(nullif(l.model_sku, ''), l.item_sku) AS sku
FROM shopee.order_item_list l JOIN shopee.orders o USING (order_sn)
JOIN warehouse.bom_headers_marketplace h ON h.shopee_id = coalesce(l.model_id, l.item_id)
JOIN warehouse.bom_headers b ON b.sku = coalesce(nullif(l.model_sku, ''), l.item_sku)
WHERE o.done = false AND o.status IN ('READY_TO_SHIP','PROCESSED','RETRY_SHIP');

-- 7 (G9) cycles in standard BOMs
WITH RECURSIVE e AS (
  SELECT b.sku AS parent, d.component_sku AS child FROM warehouse.bom_headers b
  JOIN warehouse.bom_details d ON d.bom_header_id = b.id),
walk(root, sku, path, cyc) AS (
  SELECT parent, child, ARRAY[parent, child], parent = child FROM e
  UNION ALL
  SELECT w.root, e.child, w.path || e.child, e.child = ANY (w.path)
  FROM walk w JOIN e ON e.parent = w.sku WHERE NOT w.cyc)
SELECT DISTINCT root, path FROM walk WHERE cyc;

-- 8 (G11) duplicate components inside one BOM
SELECT bom_header_id, component_sku, count(*) FROM warehouse.bom_details
GROUP BY 1, 2 HAVING count(*) > 1;
SELECT shopee_id, component_sku, count(*) FROM warehouse.bom_details_marketplace
GROUP BY 1, 2 HAVING count(*) > 1;
```

To see what a specific listing or SKU resolves to without the console page, use
`GET /admin/bom/tree?shopee_id=<model_id>` (or `?sku=`). Path A gives the same multipliers.

---

## 6. Round 2 (2026-12-01): lines with no BOM resolution (query 2), v2 vs v1

Maintainer: query 2 returns rows in prod. The admin view shows such lines aggregated onto
**one** item (thought to be picked at random), with no split.

### 6.1 What happens, layer by layer

Verified with a probe at `9a71a8a`: the server `_components` with an empty catalog, and the
console `progress()` under vitest. Input is one order with four lines that have no BOM and no SKU:
`Custom cake A` ×1, `Custom cake B` ×2, `Cookie box / Chocolate` ×3, `Cookie box / Vanilla` ×4.

| Layer | Rule | Result for the probe |
| --- | --- | --- |
| **Server** (`order_payload.expand_line` fallback, step 4) | Leaf `(sku, name, qty, location)`. `name` = warehouse item name, else **`raw.item_name`** (the listing name; `model_name` is never used), else the SKU. Summed per `(sku, name, location)`. | 3 lines: `("", Custom cake A, 1)`, `("", Custom cake B, 2)`, `("", Cookie box, 7)`. **Variants of one listing already merge here**, because both carry the listing name. |
| **Console** (`admin-web/src/lib/orders.ts` `progress`) and **Android** (`OrderLogic.kt` `requirements`): the F2 fix | Lines grouped by SKU, with `'' → 'unknown'`. Quantities are summed. The **first** line's name and location are kept. | **1 line**: `Custom cake A · No SKU · 0 / 10`. B, Cookie box and both variants disappear into it. |
| **Server** `task_service.order_tasks` | `component_sku or "unknown"`, summed | `required_skus = 1` |

So the aggregation happens in the clients. The server splits by listing name (except for variants).

**Which item it lands on** isn't random, but it isn't guaranteed either. It's the first no-SKU line
in `order.item_list` order. That relationship has **no `order_by`** (`models.py:284`), and the sync
deletes and re-inserts an order's item rows on every refresh (`queries/orders.py:235`). In
practice that's Shopee's line order; PostgreSQL doesn't promise it.

Because a pick always resolves to a catalog SKU, the merged `unknown` line can never be picked.
That's KNOWN_LIMITATIONS #12(a) / V2_ORDERS_DELTA **F2b**. F2b assumed the line stays
*visible*, but with more than one no-SKU item, all of them except the first are now hidden.

### 6.2 v1 comparison

| | Server | v1 Flutter admin (`frontend/admin/lib/views/orders_view.dart:421-640`) and v1 operator client (`frontend/client/lib/screens/orders_view.dart`) | v2 console + Android |
| --- | --- | --- | --- |
| Fallback rule | **Identical.** The pre-T4.5 `build_shopee_order_response` (`5c86c04^`) had the same `(sku, name, loc)` key with `raw_item.item_name`. T4.5 and T9.1 kept it. | — | — |
| Grouping | — | One row per SKU (`'' → 'unknown'`) | Same |
| Name shown | — | First matching line's name, labelled "No SKU" | Same |
| Required quantity | — | **The first line's quantity only** (`.firstOrNull`). The others are dropped: `0 / 1` for the probe. | **Sum** of all lines: `0 / 10` |
| Picked state | — | Can't be reached | Can't be reached |

So **this isn't a code regression.** v1 collapsed no-SKU lines the same way (and showed a wrong
quantity). The F2 fix (`6ddc701`) only changed the quantity from the first line's to the sum. It
only became visible now because prod has lines that don't resolve (the data regression).

### 6.3 Options (for a delta round; not implemented)

| Q | Option | Recommendation |
| --- | --- | --- |
| Q5 | **Clients: don't merge no-SKU lines.** For an empty `component_sku`, key the line by `unknown:<component_name>` instead of `unknown`, so each item shows with its own quantity. Change `progress()` in `orders.ts`, `requirements()` in `OrderLogic.kt`, and `order_tasks` in `task_service.py` in step (`required_skus`). Contract-neutral. | **Yes.** It restores visibility and the right counts. A failing test first in all three places. |
| Q6 | **Server: name the variant.** In the step-4 fallback, use `item_name + " · " + model_name` when `model_name` is set, so variants of one listing stay separate lines. A value change only, no schema change (contract #8 is fine). v1 clients show the longer name. | **Yes**, together with Q5. |
| Q7 | **Stable line order.** Add `order_by=ShopeeOrderItemList.id` to `ShopeeOrder.item_list`. | **Yes.** It's cheap, and makes "first" deterministic everywhere. |
| Q8 | **Fix the data.** The real cause is lines in query 2. Add the missing marketplace/standard BOMs or SKUs. | Do it in parallel. Q5–Q7 still matter for the next custom item. |
| Q9 | Make no-SKU lines pickable (F2b countermeasure: let the BOM name a catalog SKU). | Later. Out of scope for this fix. |

### 6.4 Decisions (2026-12-01)

| Q | Decision | Done in |
| --- | --- | --- |
| Q5 | ✅ Accepted. No-SKU lines are keyed `unknown:<component_name>` and shown as "No SKU". | `admin-web/src/lib/orders.ts` (`bomSku`, `skuLabel`), `OrderCard.vue`; `OrderLogic.kt` (`requirements`, `skuLabel`), `PickingScreen.kt`; `task_service.order_tasks` |
| Q6 | ✅ Accepted. The fallback name is `item_name · model_name` when the line has a variant. | `order_payload._listing_name` |
| Q7 | ✅ Accepted. `ShopeeOrder.item_list` is ordered by `id`. | `models.py` |
| Q8 | 📌 Relayed to the BOM maintainer (prod data fix). | — |
| Q1–Q4, Q9 | ❓ Open, with the recommendations above as working defaults. | — |

Behaviour change: a pick stored with the SKU `unknown` no longer counts toward a no-SKU line, and
shows as an extra. The server never creates such a pick (`queries/pick_items.py` resolves every
pick to a catalog item), so only hand-made test data had it. The tests were changed to match.

Tests: `backend/tests/test_order_payload.py` (Q5 `order_tasks`, Q6, Q7); `orders.test.ts`
"keeps each no-SKU item on its own line"; `OrderLogicTest.eachNoSkuItemIsItsOwnLine`.
