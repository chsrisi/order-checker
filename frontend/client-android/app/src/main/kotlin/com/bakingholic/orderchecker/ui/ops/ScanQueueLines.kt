package com.bakingholic.orderchecker.ui.ops

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.asString
import com.bakingholic.orderchecker.ops.QueueLine
import com.bakingholic.orderchecker.ops.QueueState
import com.bakingholic.orderchecker.ops.ScanQueue

private val queuedOrange = Color(0xFFB45309)
private val neutralGrey = Color(0xFF616161)

/**
 * The scans of [queue] under a scan field (T12.2, P-60): newest first, up to
 * [ScanQueue.SHOWN] with a "not shown" count. Orange while queued or sending, red with the reason and a ×
 * when it failed, grey for a moment when there was nothing to save. Saved scans leave the list.
 */
@Composable
fun ScanQueueLines(queue: ScanQueue, onTakeOver: ((orderSn: String) -> Unit)? = null) {
    val lines by queue.lines.collectAsStateWithLifecycle()
    var confirm by remember { mutableStateOf<Pair<String, String>?>(null) }
    if (lines.isEmpty()) return
    Column(Modifier.fillMaxWidth().testTag("scan_queue"), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        lines.take(ScanQueue.SHOWN).forEach { line ->
            val holder = (line.state as? QueueState.Failed)?.heldBy
            QueueRow(
                line,
                onDismiss = { queue.dismiss(line.id) },
                onTakeOver = if (onTakeOver != null && holder != null) ({ confirm = line.value to holder }) else null,
            )
        }
        if (lines.size > ScanQueue.SHOWN) {
            Text(
                stringResource(R.string.queue_more, lines.size - ScanQueue.SHOWN),
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
    confirm?.let { (orderSn, holder) ->
        // Names the holder: they lose the order and what they picked for it (P-65).
        AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text(stringResource(R.string.take_over_title, orderSn)) },
            text = { Text(stringResource(R.string.take_over_text, holder)) },
            confirmButton = {
                TextButton(onClick = { confirm = null; onTakeOver?.invoke(orderSn) }, modifier = Modifier.testTag("take_over_confirm")) {
                    Text(stringResource(R.string.action_take_over))
                }
            },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text(stringResource(R.string.action_cancel)) } },
        )
    }
}

@Composable
private fun QueueRow(line: QueueLine, onDismiss: () -> Unit, onTakeOver: (() -> Unit)?) {
    val state = line.state
    val color = when (state) {
        is QueueState.Failed -> MaterialTheme.colorScheme.error
        is QueueState.Neutral -> neutralGrey
        else -> queuedOrange
    }
    Row(Modifier.fillMaxWidth().testTag("queue_line"), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(vertical = 2.dp)) {
            val headline = when (state) {
                QueueState.Queued -> stringResource(R.string.queue_queued, line.value)
                is QueueState.Sending -> state.note?.let { stringResource(R.string.queue_note, line.value, it.asString()) }
                    ?: stringResource(R.string.queue_queued, line.value)
                is QueueState.Failed -> stringResource(R.string.queue_failed, line.value)
                is QueueState.Neutral -> state.reason.asString()
            }
            Text(headline, color = color, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodyMedium)
            if (state is QueueState.Failed) {
                Text(state.reason.asString(), color = color, style = MaterialTheme.typography.bodySmall)
            }
        }
        if (onTakeOver != null) {
            TextButton(onClick = onTakeOver, modifier = Modifier.noKeyFocus().testTag("queue_take_over")) {
                Text(stringResource(R.string.action_take_over))
            }
        }
        if (state is QueueState.Failed) {
            // Never takes key focus: the scanner's Enter must stay with the scan field.
            IconButton(onClick = onDismiss, modifier = Modifier.noKeyFocus().size(40.dp).testTag("queue_dismiss")) {
                Icon(painterResource(R.drawable.ic_close), contentDescription = stringResource(R.string.queue_dismiss))
            }
        }
    }
}
