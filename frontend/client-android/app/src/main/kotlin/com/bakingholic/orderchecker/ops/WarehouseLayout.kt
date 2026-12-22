package com.bakingholic.orderchecker.ops

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * The warehouse layout as `GET /v2/layout` serves it (schema v2, IMPLEMENTATION_PLAN T13.6;
 * backend `domain/layout_data.py`): floors of clusters, landmarks and the walkable floor, with each
 * cluster's location values and label merged in. Kept by hand here: the route answers raw JSON,
 * so it is not in the generated models.
 */
@Serializable
data class WarehouseLayout(
    val version: Int,
    val locationRule: String = "exact",
    val floors: List<LayoutFloor>,
)

@Serializable
data class LayoutFloor(
    val index: Int,
    val name: String,
    val grid: LayoutGrid,
    val outlines: LayoutOutlines,
    val regions: List<LayoutRegion>,
)

/** Column and row edges in drawing units: column c spans colX[c-1]..colX[c] (1-based cells). */
@Serializable
data class LayoutGrid(val colX: List<Double>, val rowY: List<Double>)

/** Lines under cell (r, c) and right of column c at row r. */
@Serializable
data class LayoutOutlines(val below: List<List<Int>>, val right: List<List<Int>>)

@Serializable
data class LayoutRegion(
    val id: String,
    /** cluster, stairs, lift, wc or floor. */
    val kind: String,
    val name: String? = null,
    val labelAt: List<Double>? = null,
    /** Runs `[row, firstCol, lastCol]`. */
    val cells: List<List<Int>>,
    val locations: List<String> = emptyList(),
    val label: String? = null,
) {
    val isCluster: Boolean get() = kind == "cluster"
    val isLandmark: Boolean get() = kind == "stairs" || kind == "lift" || kind == "wc"

    fun contains(row: Int, col: Int): Boolean = cells.any { (r, c0, c1) -> r == row && col in c0..c1 }
}

private val layoutJson = Json { ignoreUnknownKeys = true }

/** The layout from the server's JSON, or null when it isn't a v2 layout. */
fun parseLayout(text: String): WarehouseLayout? =
    runCatching { layoutJson.decodeFromString(WarehouseLayout.serializer(), text) }.getOrNull()?.takeIf { it.version == 2 }

/** How locations and labels compare (V2_STOCK_DELTA round 9): trimmed, spaces collapsed, case ignored. */
fun normLocation(text: String): String = text.trim().split(Regex("\\s+")).joinToString(" ").lowercase()

/** A cluster on a floor. */
data class ClusterHit(val floor: LayoutFloor, val region: LayoutRegion)

/**
 * Location ids ↔ clusters and labels (MQ11, P-89, P-90), by the layout's rule: `exact` (equal)
 * or `prefix` (the longest location value the stock location starts with). Without a layout
 * every function passes the id through.
 */
class LocationIndex(val layout: WarehouseLayout?) {
    private data class Entry(val key: String, val location: String, val hit: ClusterHit)

    private val prefix = layout?.locationRule == "prefix"
    private val entries: List<Entry> = layout?.floors.orEmpty().flatMap { floor ->
        floor.regions.filter { it.isCluster }.flatMap { region ->
            region.locations.map { Entry(normLocation(it), it, ClusterHit(floor, region)) }
        }
    }.sortedByDescending { it.key.length }

    val hasLayout: Boolean get() = layout != null

    fun clusterFor(location: String?): ClusterHit? {
        if (location.isNullOrBlank()) return null
        val key = normLocation(location)
        return entries.firstOrNull { key == it.key || (prefix && key.startsWith(it.key)) }?.hit
    }

    fun labelOf(location: String?): String? = clusterFor(location)?.region?.label

    /** "L2 Cluster 1 · 203" while people learn the names (MQ11b); the id alone otherwise. */
    fun displayLocation(location: String): String = labelOf(location)?.let { "$it · $location" } ?: location

    /** The joined form of `/items/find` and order lines ("203, 210"), part by part. */
    fun displayLocations(joined: String): String =
        joined.split(',').map(String::trim).filter(String::isNotEmpty).joinToString(", ") { displayLocation(it) }

    /**
     * Typed or scanned text to a location id (MQ11c): an id wins, then a label (its cluster's
     * first location), else the text as typed. Without a layout the text passes through.
     */
    fun fromInput(text: String): String {
        val typed = text.trim()
        if (layout == null || typed.isEmpty()) return typed
        val key = normLocation(typed)
        entries.firstOrNull { it.key == key }?.let { return it.location }
        return entries.firstOrNull { normLocation(it.hit.region.label.orEmpty()) == key }?.hit?.region?.locations?.first() ?: typed
    }

    companion object {
        val EMPTY = LocationIndex(null)
    }
}

/** The 1-based cell under drawing coordinates (x, y), or null outside the grid. */
fun cellAt(grid: LayoutGrid, x: Double, y: Double): Pair<Int, Int>? {
    val col = grid.colX.indexOfFirst { it > x }
    val row = grid.rowY.indexOfFirst { it > y }
    if (col < 1 || row < 1) return null
    return row to col
}

/** The region under (x, y): a cluster or landmark before the floor. */
fun regionAt(floor: LayoutFloor, x: Double, y: Double): LayoutRegion? {
    val (row, col) = cellAt(floor.grid, x, y) ?: return null
    return floor.regions.filter { it.contains(row, col) }.minByOrNull { if (it.kind == "floor") 1 else 0 }
}

/** What the tray's map shows for some locations (FINDER_MAP_SPEC §4.2). */
data class MapPlan(
    /** Floors with a highlighted cluster, most stock first, with how many locations each. */
    val floors: List<Pair<LayoutFloor, Int>>,
    /** The clusters to highlight. */
    val highlighted: Set<String>,
    /** Locations that match no cluster: listed as "not on the map". */
    val notOnMap: List<String>,
)

fun mapPlan(index: LocationIndex, locations: List<TrayLocation>): MapPlan {
    val hits = locations.map { it to index.clusterFor(it.location) }
    val onMap = hits.filter { it.second != null }
    val floors = onMap.groupBy { it.second!!.floor.index }
        .map { (_, here) -> Triple(here[0].second!!.floor, here.size, here.sumOf { it.first.qty }) }
        .sortedWith(compareByDescending<Triple<LayoutFloor, Int, Int>> { it.third }.thenBy { it.first.index })
        .map { it.first to it.second }
    return MapPlan(
        floors = floors,
        highlighted = onMap.map { it.second!!.region.id }.toSet(),
        notOnMap = hits.filter { it.second == null }.map { it.first.location },
    )
}
