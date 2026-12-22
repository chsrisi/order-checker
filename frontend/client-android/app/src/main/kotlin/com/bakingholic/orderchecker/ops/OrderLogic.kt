package com.bakingholic.orderchecker.ops

import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText

import com.bakingholic.orderchecker.api.model.ShopeeOrderResponse
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** What an order has of one SKU. The server's pick entry IDs stay inside [OpsRepository]. */
data class OrderPick(val orderSn: String, val sku: String, val name: String?, val qty: Int)

/** One SKU line of an order: what the BOM requires and what was picked; [name] null = unknown item. */
data class SkuLine(val sku: String, val name: String?, val location: String?, val required: Int, val picked: Int) {
    val state: LineState
        get() = when {
            picked == 0 -> LineState.NONE
            picked < required -> LineState.PARTIAL
            picked == required -> LineState.DONE
            else -> LineState.OVER
        }
}

enum class LineState { NONE, PARTIAL, DONE, OVER }

enum class OrderState { NOT_STARTED, PARTIAL, DONE, EXTRA }

data class OrderProgress(val lines: List<SkuLine>, val doneSkus: Int, val requiredSkus: Int, val state: OrderState)

/**
 * The line key of a BOM line. A no-SKU line (a custom item) is keyed by its name, so two different
 * custom items stay two lines (BOM_RESOLUTION_TEST_REVIEW Q5). Picks never carry such a key: a pick
 * always resolves to a catalog SKU.
 */
private fun bomSku(sku: String, name: String?) = sku.ifEmpty { "$UNKNOWN_SKU:${name.orEmpty()}" }

const val UNKNOWN_SKU = "unknown"

/** What the UI shows for a line key: "No SKU" for a custom item, else the SKU. */
fun skuLabel(key: String): UiText =
    if (key == UNKNOWN_SKU || key.startsWith("$UNKNOWN_SKU:")) UiText.res(R.string.no_sku) else UiText.Raw(key)

/**
 * The order number a claim answered (`order_sn` of `POST /v2/orders/acquire`): with a label that
 * holds only the courier's tracking number (TikTok Shop and Tokopedia regular labels), the server
 * claims the order that package belongs to and names it here. Null for an empty or unexpected body.
 */
fun claimedOrder(body: String): String? = runCatching {
    Json.parseToJsonElement(body).jsonObject["order_sn"]?.jsonPrimitive?.contentOrNull
}.getOrNull()?.takeIf { it.isNotBlank() }

fun displayCode(order: ShopeeOrderResponse): String =
    order.info.orEmpty().firstOrNull { !it.pickupCode.isNullOrEmpty() }?.pickupCode ?: order.orderSn

/**
 * Where the buyer ordered (T18.10): the mark on order cards. [color] is ARGB, the same colours as
 * the console's marks. An unfamiliar platform shows as it came, in grey; a null or blank one shows
 * no mark. An order from a server that leaves the field out decodes as Shopee (its default).
 */
data class MarketplaceMark(val name: String, val color: Long)

private val KNOWN_MARKETPLACES = mapOf(
    "shopee" to MarketplaceMark("Shopee", 0xFFEE4D2D),
    "tokopedia" to MarketplaceMark("Tokopedia", 0xFF03AC0E),
    "tiktok_shop" to MarketplaceMark("TikTok Shop", 0xFFFE2C55),
)

fun marketplaceMark(platform: String?): MarketplaceMark? =
    platform?.trim()?.takeIf { it.isNotEmpty() }?.let { KNOWN_MARKETPLACES[it] ?: MarketplaceMark(it, 0xFF8A8A8A) }

private data class Requirement(val quantity: Int, val name: String?, val location: String?)

/** BOM lines sharing a SKU are one requirement (V2_ORDERS_DELTA F2); no-SKU lines, one per name. */
private fun requirements(order: ShopeeOrderResponse): Map<String, Requirement> {
    val out = LinkedHashMap<String, Requirement>()
    order.itemList.orEmpty().forEach { b ->
        val sku = bomSku(b.componentSku, b.componentName)
        val prev = out[sku]
        out[sku] = prev?.copy(quantity = prev.quantity + b.quantity)
            ?: Requirement(b.quantity, b.componentName?.takeIf { it.isNotEmpty() }, b.location?.takeIf { it.isNotEmpty() })
    }
    return out
}

/**
 * Picking progress (V2_ORDERS_DELTA R4.3, same rule as the console): NOT_STARTED = no pick
 * entry for the order; DONE = every required SKU exact; EXTRA = a SKU picked that the order
 * lacks (wins); otherwise PARTIAL. [OrderProgress.doneSkus] counts SKUs picked exactly (Q46).
 */
fun progress(order: ShopeeOrderResponse, picks: List<OrderPick>): OrderProgress {
    val bom = requirements(order)
    val mine = picks.filter { it.orderSn == order.orderSn }
    val skus = LinkedHashSet<String>().apply {
        addAll(bom.keys)
        mine.forEach { add(it.sku) }
    }
    val lines = skus.map { sku ->
        val req = bom[sku]
        val picked = mine.filter { it.sku == sku }.sumOf { it.qty }
        val name = req?.name
            ?: mine.firstOrNull { it.sku == sku && !it.name.isNullOrEmpty() }?.name
        SkuLine(sku, name, req?.location, req?.quantity ?: 0, picked)
    }
    val required = lines.filter { it.required > 0 }
    val done = required.count { it.picked == it.required }
    val state = when {
        lines.any { it.required == 0 } -> OrderState.EXTRA
        mine.isEmpty() -> OrderState.NOT_STARTED
        done == required.size -> OrderState.DONE
        else -> OrderState.PARTIAL
    }
    return OrderProgress(lines, done, required.size, state)
}

/** "Picking · 1/3 done": the state in words (C9) and the SKUs picked exactly (Q46). */
fun progressLabel(p: OrderProgress): UiText {
    val word = when (p.state) {
        OrderState.NOT_STARTED -> R.string.state_not_started
        OrderState.PARTIAL -> R.string.state_picking
        OrderState.DONE -> R.string.state_picked
        OrderState.EXTRA -> R.string.state_extra
    }
    return UiText.join(UiText.res(word), UiText.res(R.string.done_of, p.doneSkus, p.requiredSkus), separator = " · ")
}

/**
 * The warning after a pick (V2_PICKING_DELTA Q63: warn, never block), on the **resolved** SKU and
 * the line's total the server answered with. Null when the order needs that many.
 */
fun pickWarning(order: ShopeeOrderResponse, resolvedSku: String, total: Int): UiText? {
    val required = requirements(order)[resolvedSku]?.quantity
        ?: return UiText.res(R.string.warn_not_in_order, resolvedSku)
    return overWarning(resolvedSku, total, required)
}

/** Same words for an order and a task (Q63). */
internal fun overWarning(sku: String, total: Int, required: Int): UiText? =
    if (total > required) UiText.res(R.string.warn_over, total, required, sku) else null

/** Order search: SN, pickup code, tracking number, BOM or picked SKU or name (case-insensitive). */
fun matchesOrder(order: ShopeeOrderResponse, picks: List<OrderPick>, query: String): Boolean {
    val q = query.trim().lowercase()
    if (q.isEmpty()) return true
    if (order.orderSn.lowercase().contains(q)) return true
    if (order.info.orEmpty().any { it.pickupCode.orEmpty().lowercase().contains(q) || it.trackingNumber.orEmpty().lowercase().contains(q) }) return true
    if (order.itemList.orEmpty().any { it.componentSku.lowercase().contains(q) || it.componentName.orEmpty().lowercase().contains(q) }) return true
    return picks.any { it.orderSn == order.orderSn && (it.sku.lowercase().contains(q) || it.name.orEmpty().lowercase().contains(q)) }
}

/** List: what still needs work, then the fully picked orders (Q76), each in the server's order. */
fun splitPicked(orders: List<ShopeeOrderResponse>, picks: List<OrderPick>): Pair<List<ShopeeOrderResponse>, List<ShopeeOrderResponse>> =
    orders.partition { progress(it, picks).state != OrderState.DONE }

/** A quantity an operator typed: a whole number from 1 to [max], else null. */
fun validQty(text: String, max: Int = Int.MAX_VALUE): Int? = text.trim().toIntOrNull()?.takeIf { it in 1..max }
