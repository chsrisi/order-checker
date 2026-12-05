package com.bakingholic.orderchecker.ui.ops

import androidx.compose.ui.res.stringResource
import com.bakingholic.orderchecker.R
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.ui.scan.ScanField
import com.bakingholic.orderchecker.ui.scan.rememberScanFieldState

/**
 * The label scan an admin later matches against the picking. Its own screen since Picking has the
 * Input and List tabs (V2_PICKING_DELTA Round 4).
 */
@Composable
fun OutboundScreen(ops: OpsController, suffix: ScanSuffix) {
    val outbounds by ops.repo.outbounds.collectAsStateWithLifecycle()
    var tag by rememberSaveable { mutableStateOf<String?>(null) }
    val scan = rememberScanFieldState()
    RefocusOn(ops, scan)
    val tags = outbounds.flatMap { it.tags.orEmpty() }.distinct()
    val shown = outbounds.filter { tag == null || it.tags.orEmpty().contains(tag) }
    // A new scan goes on top; without this the list keeps the previous row in place and the new
    // one ends up half above the view (seen on a short screen).
    val list = rememberLazyListState()
    LaunchedEffect(shown.firstOrNull()?.id) { list.scrollToItem(0) }
    Column(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        // Every scan is queued (T12.2), so the field never refuses one with "Still saving".
        ScanField(state = scan, suffix = suffix, label = stringResource(R.string.scan_shipping_label), onScan = { ops.outbound(it.value) })
        ScanQueueLines(ops.outboundQueue)
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            item { FilterChip(selected = tag == null, onClick = { tag = null }, label = { Text(stringResource(R.string.filter_all)) }) }
            items(tags) { t -> FilterChip(selected = tag == t, onClick = { tag = if (tag == t) null else t }, label = { Text(t) }) }
        }
        if (shown.isEmpty()) Text(stringResource(R.string.no_scans))
        LazyColumn(state = list, verticalArrangement = Arrangement.spacedBy(4.dp)) {
            items(shown, key = { it.id }) { item ->
                Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
                    Row {
                        Text(item.content, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                        Text(item.tags.orEmpty().joinToString(" "), style = MaterialTheme.typography.bodySmall)
                    }
                    Text(item.createdAt.replace('T', ' ').take(19) + " UTC", style = MaterialTheme.typography.bodySmall)
                }
                HorizontalDivider()
            }
        }
    }
}
