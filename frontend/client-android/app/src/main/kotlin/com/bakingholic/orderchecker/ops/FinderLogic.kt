package com.bakingholic.orderchecker.ops

/**
 * What the Finder tray shows (IMPLEMENTATION_PLAN T13.4, FINDER_MAP_SPEC §4, P-82–P-84). Pure:
 * everything comes from the live stock snapshot, except an assembled item's parts (T13.3).
 */

/** One place an item is kept, with the quantity there. */
data class TrayLocation(val location: String, val qty: Int)

/** An item's stock, as the tray lists it. */
data class ItemStock(
    val sku: String,
    val name: String?,
    /** Most stock first. */
    val locations: List<TrayLocation>,
    /** Stock recorded without a location (rare in `single` mode since T13.1). */
    val unlocated: Int,
) {
    val total: Int get() = locations.sumOf { it.qty } + unlocated

    /** Nobody has recorded any stock of it: the tray offers *Catat lokasi*. */
    val unrecorded: Boolean get() = locations.isEmpty() && unlocated == 0
}

/** A part of an assembled item: how many go into one, and where the part is kept. */
data class TrayPart(val perItem: Int, val stock: ItemStock)

/** The tray's content: one item, or one location's items (bin lookup, P-83). */
sealed interface Tray {
    data class Item(val sku: String, val name: String?) : Tray

    data class Location(val location: String) : Tray
}

/** The item's rows; rows at 0 say nothing and are left out. */
fun itemStock(stocks: List<StockRow>, sku: String, name: String? = null): ItemStock {
    val rows = stocks.filter { it.sku.equals(sku, ignoreCase = true) && it.stock != 0 }
    val located = rows.filter { !it.location.isNullOrBlank() }
        .groupBy { it.location!!.trim() }
        .map { (location, here) -> TrayLocation(location, here.sumOf { it.stock }) }
        .sortedWith(compareByDescending<TrayLocation> { it.qty }.thenBy { it.location })
    return ItemStock(
        sku = rows.firstOrNull()?.sku ?: sku,
        name = name ?: rows.firstNotNullOfOrNull { it.itemName },
        locations = located,
        unlocated = rows.filter { it.location.isNullOrBlank() }.sumOf { it.stock },
    )
}

/** Each part with its own stock, in the order the server gave. */
fun partsStock(stocks: List<StockRow>, parts: List<Triple<String, String?, Int>>): List<TrayPart> =
    parts.map { (sku, name, perItem) -> TrayPart(perItem, itemStock(stocks, sku, name)) }

/**
 * Bin lookup (P-83): the location on record that [query] names exactly (trimmed, ignoring
 * case), in its recorded spelling; null when no stock row has it.
 */
fun matchLocation(stocks: List<StockRow>, query: String): String? {
    val q = query.trim()
    if (q.isEmpty()) return null
    return stocks.firstNotNullOfOrNull { row -> row.location?.trim()?.takeIf { it.equals(q, ignoreCase = true) } }
}

/** What is kept at [location]: one line per item, by SKU; rows at 0 left out. */
fun itemsAt(stocks: List<StockRow>, location: String): List<ItemStock> =
    stocks.filter { it.stock != 0 && sameLocation(it.location, location) }
        .groupBy { it.sku.uppercase() }
        .map { (_, rows) ->
            ItemStock(rows[0].sku, rows.firstNotNullOfOrNull { it.itemName }, listOf(TrayLocation(location, rows.sumOf { it.stock })), 0)
        }
        .sortedBy { it.sku }
