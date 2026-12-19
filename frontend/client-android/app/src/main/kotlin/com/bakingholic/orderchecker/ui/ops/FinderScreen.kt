package com.bakingholic.orderchecker.ui.ops

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntRect
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupPositionProvider
import androidx.compose.ui.window.PopupProperties
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.asString
import com.bakingholic.orderchecker.ops.ItemStock
import com.bakingholic.orderchecker.ops.LocationIndex
import com.bakingholic.orderchecker.ops.TrayLocation
import com.bakingholic.orderchecker.ops.mapPlan
import com.bakingholic.orderchecker.ops.StockAction
import com.bakingholic.orderchecker.ops.StockFlow
import com.bakingholic.orderchecker.ops.StockLock
import com.bakingholic.orderchecker.ops.StockRow
import com.bakingholic.orderchecker.ops.Tray
import com.bakingholic.orderchecker.ops.itemStock
import com.bakingholic.orderchecker.ops.itemsAt
import com.bakingholic.orderchecker.ops.matchLocation
import com.bakingholic.orderchecker.ops.partsStock
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.ui.scan.ScanField
import com.bakingholic.orderchecker.ui.scan.rememberScanFieldState

/**
 * Item finder (T13.4, FINDER_MAP_SPEC §4): scan or type a SKU or name; tapping a result (or a
 * single result) opens the tray with where the item is and how many. The tray fills the screen
 * (a popup that never takes focus), not a modal sheet, so the scanner keeps typing into the scan
 * field and a new scan replaces the tray's item (P-82). A location on record gets a row of its own (P-83).
 * *Catat lokasi* runs a Count locked to the item right here and comes back to the tray (P-84).
 */
@Composable
fun FinderScreen(ops: OpsController, suffix: ScanSuffix) {
    var recording by rememberSaveable { mutableStateOf<String?>(null) }
    val mode by ops.stockMode.collectAsStateWithLifecycle()
    val single = when (mode) {
        "single" -> true
        "multi" -> false
        else -> null
    }
    val sku = recording
    if (sku != null && single != null) {
        Column(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.tray_record_hint, sku), modifier = Modifier.testTag("finder_record_hint"))
            key(sku) {
                GuidedStockFlow(
                    start = StockFlow(action = StockAction.COUNT, single = single, lock = StockLock(sku, null, blind = false, task = false)),
                    ops = ops,
                    suffix = suffix,
                    onExit = { recording = null },
                    onCompleted = { recording = null },
                )
            }
        }
        return
    }
    FinderSearch(ops, suffix, onRecord = { recording = it })
}

@Composable
private fun FinderSearch(ops: OpsController, suffix: ScanSuffix, onRecord: (String) -> Unit) {
    val found by ops.found.collectAsStateWithLifecycle()
    val saving by ops.saving.collectAsStateWithLifecycle()
    val stocks by ops.repo.stocks.collectAsStateWithLifecycle()
    val query by ops.lastQuery.collectAsStateWithLifecycle()
    val tray by ops.tray.collectAsStateWithLifecycle()
    val index by ops.locations.collectAsStateWithLifecycle()
    val scan = rememberScanFieldState()
    RefocusOn(ops, scan)
    LaunchedEffect(Unit) { ops.refreshLayout() }
    val bin = if (found != null) matchLocation(stocks, query) else null
    Column(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        ScanField(state = scan, suffix = suffix, label = stringResource(R.string.finder_field), enabled = !saving, onScan = { ops.find(it.value) })
        LazyColumn(Modifier.weight(1f).fillMaxWidth()) {
            if (bin != null) {
                item(key = "bin") {
                    Text(
                        stringResource(R.string.finder_location_row, index.displayLocation(bin), itemsAt(stocks, bin).size),
                        style = MaterialTheme.typography.titleMedium,
                        modifier = Modifier.fillMaxWidth().noKeyFocus().clickable {
                            ops.event("bin_lookup")
                            ops.openTray(Tray.Location(bin))
                        }
                            .padding(vertical = 10.dp).testTag("finder_bin_row"),
                    )
                    HorizontalDivider()
                }
            }
            items(found.orEmpty(), key = { it.sku }) { item ->
                Column(
                    Modifier.fillMaxWidth().noKeyFocus().clickable { ops.openTray(Tray.Item(item.sku, item.itemName)) }
                        .padding(vertical = 8.dp).testTag("finder_result"),
                ) {
                    Text(item.sku, fontWeight = FontWeight.SemiBold)
                    Text(item.itemName ?: stringResource(R.string.unknown_item))
                    Text("📍 ${item.location?.let(index::displayLocations) ?: stringResource(R.string.no_location)}", style = MaterialTheme.typography.titleMedium)
                }
                HorizontalDivider()
            }
        }
        tray?.let { current ->
            TrayPanel(current, stocks, ops) { sku ->
                ops.event("record_location_tapped")
                onRecord(sku)
            }
        }
    }
}

@Composable
private fun TrayPanel(tray: Tray, stocks: List<StockRow>, ops: OpsController, onRecord: (String) -> Unit) {
    // Mobile trays fill the whole screen, with a close button and no size switch (docs/UX.md
    // §1.3). A popup covers the app's top bar too; it never takes focus, so a scan still goes to
    // the Finder's field underneath and replaces the tray (P-82). Back closes it.
    BackHandler { ops.openTray(null); ops.requestRefocus() }
    Popup(popupPositionProvider = FullScreen, properties = PopupProperties(focusable = false, clippingEnabled = false)) {
        // Within the system bars, so the status bar keeps its own colour and icons.
        Surface(modifier = Modifier.fillMaxSize().systemBarsPadding().testTag("finder_tray")) {
            Column(Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    val title = when (tray) {
                        is Tray.Item -> tray.name ?: tray.sku
                        is Tray.Location -> stringResource(R.string.location_sheet_title, ops.locations.collectAsStateWithLifecycle().value.displayLocation(tray.location))
                    }
                    Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    IconButton(onClick = { ops.openTray(null); ops.requestRefocus() }, modifier = Modifier.noKeyFocus().testTag("finder_tray_close")) {
                        Icon(painterResource(R.drawable.ic_close), contentDescription = stringResource(R.string.action_close), modifier = Modifier.size(24.dp))
                    }
                }
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    when (tray) {
                        is Tray.Item -> key(tray.sku) { ItemTray(itemStock(stocks, tray.sku, tray.name), stocks, ops, onRecord) }
                        is Tray.Location -> key(tray.location) {
                            MapSection(listOf(TrayLocation(tray.location, 0)), ops)
                            LocationTray(itemsAt(stocks, tray.location), ops)
                        }
                    }
                }
            }
        }
    }
}

/** Places a popup at the window's top left, so with `fillMaxSize` it covers the whole window. */
private object FullScreen : PopupPositionProvider {
    override fun calculatePosition(anchorBounds: IntRect, windowSize: IntSize, layoutDirection: LayoutDirection, popupContentSize: IntSize) = IntOffset.Zero
}

/** The state of an unrecorded item's parts lookup. */
private sealed interface PartsState {
    data object Loading : PartsState

    data class Done(val lookup: PartsLookup) : PartsState
}

@Composable
private fun ItemTray(stock: ItemStock, stocks: List<StockRow>, ops: OpsController, onRecord: (String) -> Unit) {
    val index by ops.locations.collectAsStateWithLifecycle()
    val mapOn by ops.mapEnabled.collectAsStateWithLifecycle()
    LaunchedEffect(stock.sku) {
        // The trial's question (S6): is the item on the map? null = not recorded or no map.
        val onMap = if (!mapOn || !index.hasLayout || stock.locations.isEmpty()) null else stock.locations.any { index.clusterFor(it.location) != null }
        ops.event("finder_tray_opened", "on_map" to onMap)
    }
    Text(stock.sku, style = MaterialTheme.typography.bodySmall)
    if (!stock.unrecorded) {
        MapSection(stock.locations, ops)
        StockLines(stock, index, mapOn)
        return
    }
    // Only an item without stock can be an assembly (MQ15), so only then ask for its parts.
    var parts by remember { mutableStateOf<PartsState>(PartsState.Loading) }
    LaunchedEffect(stock.sku) { parts = PartsState.Done(ops.itemParts(stock.sku)) }
    when (val state = parts) {
        PartsState.Loading -> Text(stringResource(R.string.tray_parts_loading), modifier = Modifier.testTag("finder_parts_loading"))
        is PartsState.Done -> when (val lookup = state.lookup) {
            is PartsLookup.Parts -> {
                val parts = partsStock(stocks, lookup.parts)
                MapSection(parts.flatMap { it.stock.locations }, ops)
                Text(stringResource(R.string.tray_parts_title), fontWeight = FontWeight.SemiBold)
                parts.forEach { part ->
                    HorizontalDivider()
                    Text("${part.stock.sku} · ${part.stock.name ?: stringResource(R.string.unknown_item)}", fontWeight = FontWeight.SemiBold)
                    Text(stringResource(R.string.tray_part_qty, part.perItem), style = MaterialTheme.typography.bodySmall)
                    if (part.stock.unrecorded) Unrecorded(part.stock.sku, onRecord, compact = true) else StockLines(part.stock, index, mapOn)
                }
            }
            PartsLookup.Plain -> Unrecorded(stock.sku, onRecord)
            is PartsLookup.Failed -> {
                Unrecorded(stock.sku, onRecord)
                Text(lookup.message.asString(), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("finder_parts_failed"))
            }
        }
    }
}

@Composable
private fun StockLines(stock: ItemStock, index: LocationIndex, mapOn: Boolean) {
    stock.locations.forEach { l ->
        Row(Modifier.fillMaxWidth().testTag("finder_tray_location")) {
            val shown = index.displayLocation(l.location)
            // With the map on, a location that matches no cluster says so (FINDER_MAP_SPEC §4.2).
            val text = if (mapOn && index.hasLayout && index.clusterFor(l.location) == null) stringResource(R.string.tray_not_on_map, shown) else shown
            Text("📍 $text", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            Text("${l.qty}", style = MaterialTheme.typography.titleMedium)
        }
    }
    if (stock.unlocated != 0) {
        Row(Modifier.fillMaxWidth()) {
            Text(stringResource(R.string.no_location), modifier = Modifier.weight(1f))
            Text("${stock.unlocated}")
        }
    }
    if (stock.locations.size + (if (stock.unlocated != 0) 1 else 0) > 1) {
        Text(stringResource(R.string.tray_total, stock.total), fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun Unrecorded(sku: String, onRecord: (String) -> Unit, compact: Boolean = false) {
    Text(stringResource(R.string.tray_no_stock), style = if (compact) MaterialTheme.typography.bodyMedium else MaterialTheme.typography.titleMedium, modifier = Modifier.testTag("finder_no_stock"))
    if (!compact) Text(stringResource(R.string.tray_no_stock_hint), style = MaterialTheme.typography.bodySmall)
    val record = { onRecord(sku) }
    if (compact) {
        OutlinedButton(onClick = record, modifier = Modifier.noKeyFocus().testTag("finder_record_$sku")) { Text(stringResource(R.string.tray_record)) }
    } else {
        Button(onClick = record, modifier = Modifier.fillMaxWidth().noKeyFocus().testTag("finder_record")) { Text(stringResource(R.string.tray_record)) }
    }
}

@Composable
private fun LocationTray(items: List<ItemStock>, ops: OpsController) {
    if (items.isEmpty()) {
        Text(stringResource(R.string.location_sheet_empty))
        return
    }
    items.forEach { item ->
        Row(
            Modifier.fillMaxWidth().noKeyFocus().clickable { ops.openTray(Tray.Item(item.sku, item.name)) }.padding(vertical = 6.dp).testTag("finder_location_item"),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(item.sku, fontWeight = FontWeight.SemiBold)
                Text(item.name ?: stringResource(R.string.unknown_item), style = MaterialTheme.typography.bodySmall)
            }
            Text("${item.total}", style = MaterialTheme.typography.titleMedium)
        }
        HorizontalDivider()
    }
}

/** The floor map for these locations, with floor chips when they span floors (T13.8, §4.2). */
@Composable
private fun MapSection(locations: List<TrayLocation>, ops: OpsController) {
    val enabled by ops.mapEnabled.collectAsStateWithLifecycle()
    val index by ops.locations.collectAsStateWithLifecycle()
    if (!enabled || !index.hasLayout) return
    val plan = remember(index, locations) { mapPlan(index, locations) }
    if (plan.floors.isEmpty()) return
    var chosen by remember(plan.floors.map { it.first.index }) { mutableIntStateOf(plan.floors[0].first.index) }
    if (plan.floors.size > 1) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            plan.floors.forEach { (floor, count) ->
                FilterChip(
                    selected = floor.index == chosen,
                    onClick = {
                        chosen = floor.index
                        ops.event("map_floor_switched", "floor" to floor.index)
                    },
                    label = { Text(stringResource(R.string.map_floor_chip, floor.name, count)) },
                    modifier = Modifier.noKeyFocus().testTag("map_floor_${floor.index}"),
                )
            }
        }
    }
    val floor = plan.floors.firstOrNull { it.first.index == chosen }?.first ?: plan.floors[0].first
    Text(floor.name, style = MaterialTheme.typography.labelMedium)
    FloorMap(floor, plan.highlighted, onTap = { region ->
        ops.event("cluster_tapped", "cluster" to region.id)
        ops.openTray(Tray.Location(region.locations.first()))
    })
}
