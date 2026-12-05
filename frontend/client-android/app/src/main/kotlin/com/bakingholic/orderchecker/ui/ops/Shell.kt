package com.bakingholic.orderchecker.ui.ops

import com.bakingholic.orderchecker.core.Language
import com.bakingholic.orderchecker.core.UiText
import androidx.activity.compose.BackHandler
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import kotlinx.coroutines.launch
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.annotation.StringRes
import androidx.compose.ui.platform.LocalResources
import com.bakingholic.orderchecker.core.ResourceStrings
import com.bakingholic.orderchecker.core.asString
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.ops.menuButtonHeight
import com.bakingholic.orderchecker.ops.openTaskCount
import com.bakingholic.orderchecker.ops.taskEntries
import com.bakingholic.orderchecker.scan.ScanSuffix

/** Where the logged-in app is (V2_UX §2.2). Kept as a name so it survives rotation. */
enum class Destination(@param:StringRes val title: Int) {
    HOME(R.string.dest_home),
    DEVICE_INFO(R.string.dest_device_info),
    TASKS(R.string.dest_tasks),
    PICKING(R.string.dest_picking),
    OUTBOUND(R.string.dest_outbound),
    STOCK(R.string.dest_stock),
    FINDER(R.string.dest_finder),
}

/** One row of the Device info screen; [key] names its test tag in every language. */
data class InfoRow(val key: String, val label: String, val value: String)

/**
 * The logged-in app: a top bar with the title and the username (opens Device info), the home
 * menu, and the screens behind it. v1's pop-ups stay: alerts as dialogs, the rest as snackbars.
 */
@Composable
fun MainShell(
    ops: OpsController,
    username: String?,
    scanSuffix: ScanSuffix,
    deviceInfo: List<InfoRow>,
    onFallback: Boolean,
    onLogout: () -> Unit,
    footer: @Composable () -> Unit,
    notice: UiText? = null,
    onNoticeShown: () -> Unit = {},
    language: Language = Language.DEFAULT,
    languageChoice: Boolean = false,
    onSaveLanguage: (Language, (UiText?) -> Unit) -> Unit = { _, _ -> },
    onDeviceInfoOpen: () -> Unit = {},
) {
    var destination by rememberSaveable { mutableStateOf(Destination.HOME) }
    val snackbar = remember { SnackbarHostState() }
    var alert by remember { mutableStateOf<UiMessage?>(null) }
    // Logging out with scans still queued loses them, so ask first (T12.2, P-62).
    var unsent by remember { mutableIntStateOf(0) }
    val logout = {
        val waiting = ops.pendingScans
        if (waiting > 0) unsent = waiting else onLogout()
    }
    val strings = ResourceStrings(LocalResources.current)

    LaunchedEffect(ops) {
        ops.messages.collect { message ->
            if (message.alert) alert = message else snackbar.showSnackbar(message.text.resolve(strings))
        }
    }
    val noticeScope = rememberCoroutineScope()
    LaunchedEffect(notice) {
        if (notice != null) {
            onNoticeShown() // changes the key, so show it outside this effect
            val text = notice.resolve(strings)
            noticeScope.launch { snackbar.showSnackbar(text) }
        }
    }
    BackHandler(enabled = destination != Destination.HOME) { destination = Destination.HOME }
    LaunchedEffect(destination) { if (destination == Destination.DEVICE_INFO) onDeviceInfoOpen() }

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                // The top bar never takes key focus: a scanner's Enter must not press it.
                if (destination != Destination.HOME) {
                    IconButton(onClick = { destination = Destination.HOME }, modifier = Modifier.noKeyFocus().testTag("back")) {
                        Icon(painterResource(R.drawable.ic_arrow_back), contentDescription = stringResource(R.string.action_back), modifier = Modifier.size(28.dp))
                    }
                }
                Text(
                    stringResource(destination.title),
                    style = MaterialTheme.typography.titleLarge,
                    modifier = Modifier.weight(1f).padding(start = 8.dp),
                )
                if (onFallback) AssistChip(onClick = {}, label = { Text(stringResource(R.string.chip_lan)) }, modifier = Modifier.noKeyFocus())
                TextButton(
                    onClick = { destination = Destination.DEVICE_INFO },
                    modifier = Modifier.noKeyFocus().testTag("username"),
                ) { Text(username ?: "—") }
            }
            HorizontalDivider()
            Box(Modifier.weight(1f).fillMaxWidth()) {
                when (destination) {
                    Destination.HOME -> HomeMenu(ops, onOpen = { destination = it })
                    Destination.TASKS -> TasksScreen(ops, scanSuffix, onOpenOrder = { orderSn ->
                        ops.selectOrder(orderSn)
                        destination = Destination.PICKING
                    })
                    Destination.DEVICE_INFO -> DeviceInfoScreen(deviceInfo, logout) {
                        if (languageChoice) LanguageChoice(language, onSaveLanguage)
                    }
                    Destination.PICKING -> PickingScreen(ops, scanSuffix)
                    Destination.OUTBOUND -> OutboundScreen(ops, scanSuffix)
                    Destination.STOCK -> StockScreen(ops, scanSuffix)
                    Destination.FINDER -> FinderScreen(ops, scanSuffix)
                }
            }
            footer()
        }
    }

    alert?.let { message ->
        val close = { alert = null; ops.requestRefocus() }
        AlertDialog(
            onDismissRequest = close,
            title = { Text(stringResource(if (message.isError) R.string.alert_title_error else R.string.alert_title_notice)) },
            text = { Text(message.text.asString()) },
            confirmButton = { TextButton(onClick = close, modifier = Modifier.testTag("alert_ok")) { Text(stringResource(R.string.action_ok)) } },
        )
    }
    if (unsent > 0) {
        AlertDialog(
            onDismissRequest = { unsent = 0 },
            title = { Text(stringResource(R.string.queue_logout_title)) },
            text = { Text(stringResource(R.string.queue_logout_text, unsent)) },
            confirmButton = {
                TextButton(onClick = { unsent = 0; onLogout() }, modifier = Modifier.testTag("logout_anyway")) {
                    Text(stringResource(R.string.action_log_out))
                }
            },
            dismissButton = { TextButton(onClick = { unsent = 0 }) { Text(stringResource(R.string.action_cancel)) } },
        )
    }
}

@Composable
private fun HomeMenu(ops: OpsController, onOpen: (Destination) -> Unit) {
    val tasks by ops.repo.tasks.collectAsStateWithLifecycle()
    val orders by ops.repo.orders.collectAsStateWithLifecycle()
    val picks by ops.repo.picks.collectAsStateWithLifecycle()
    // Tasks first (UX-T4): manual tasks plus claimed orders not yet picked, blocked ones not counted (UX-T5).
    val open = openTaskCount(taskEntries(tasks, orders, picks))
    val entries = listOf(Destination.TASKS, Destination.PICKING, Destination.OUTBOUND, Destination.STOCK, Destination.FINDER)
    // Buttons shrink to fit short scanner screens (72 dp down to 48 dp); below that, it scrolls.
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val buttonHeight = menuButtonHeight(maxHeight.value, entries.size, MENU_PADDING.toFloat(), MENU_GAP.toFloat()).dp
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = maxHeight).padding(horizontal = 24.dp, vertical = MENU_PADDING.dp),
            verticalArrangement = Arrangement.spacedBy(MENU_GAP.dp, Alignment.CenterVertically),
        ) {
            entries.forEach { d ->
                val title = stringResource(d.title)
                val label = if (d == Destination.TASKS && open > 0) stringResource(R.string.count_suffix, title, open) else title
                Button(
                    onClick = { onOpen(d) },
                    modifier = Modifier.fillMaxWidth().height(buttonHeight).testTag("home_${d.name.lowercase()}"),
                ) { Text(label, fontSize = 22.sp, fontWeight = FontWeight.SemiBold) }
            }
        }
    }
}

@Composable
private fun DeviceInfoScreen(rows: List<InfoRow>, onLogout: () -> Unit, beforeLogout: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        rows.forEach { row ->
            Row(Modifier.fillMaxWidth()) {
                Text(row.label, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(0.4f))
                Text(row.value, modifier = Modifier.weight(0.6f).testTag("info_${row.key}"))
            }
        }
        beforeLogout()
        Spacer(Modifier.height(16.dp))
        OutlinedButton(onClick = onLogout, modifier = Modifier.fillMaxWidth().testTag("logout")) { Text(stringResource(R.string.action_log_out)) }
    }
}

/**
 * The worker's language (LQ17), each named in itself so either can be found whatever is shown
 * now. Saved on the server first; the screen changes only once that succeeded (P-42).
 */
@Composable
private fun LanguageChoice(language: Language, onSave: (Language, (UiText?) -> Unit) -> Unit) {
    var saving by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<UiText?>(null) }
    // Laid out like the rows above (label 40 %), so Log out still fits on a small screen.
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(
                stringResource(R.string.info_language),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.weight(0.4f),
            )
            FlowRow(
                Modifier.weight(0.6f),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                itemVerticalAlignment = Alignment.CenterVertically,
            ) {
                LanguageChips(language, saving) { option ->
                    saving = true
                    error = null
                    onSave(option) { failure ->
                        saving = false
                        error = failure
                    }
                }
                if (saving) CircularProgressIndicator(Modifier.size(24.dp))
            }
        }
        error?.let { Text(it.asString(), color = MaterialTheme.colorScheme.error, modifier = Modifier.testTag("language_error")) }
    }
}

@Composable
private fun LanguageChips(language: Language, saving: Boolean, onChoose: (Language) -> Unit) {
    Language.entries.forEach { option ->
        FilterChip(
            selected = option == language,
            enabled = !saving,
            onClick = { if (option != language) onChoose(option) },
            label = { Text(stringResource(if (option == Language.ID) R.string.language_id else R.string.language_en)) },
            modifier = Modifier.noKeyFocus().testTag("language_${option.name}"),
        )
    }
}

private const val MENU_PADDING = 12 // matches menuButtonHeight defaults
private const val MENU_GAP = 10

/** Taps still work; the hardware keys (and a scanner's Enter) skip it. */
internal fun Modifier.noKeyFocus(): Modifier = focusProperties { canFocus = false }

/** Puts the cursor back into [scan] whenever a pop-up of [ops] closed. */
@Composable
internal fun RefocusOn(ops: OpsController, scan: com.bakingholic.orderchecker.ui.scan.ScanFieldState) {
    val tick by ops.refocus.collectAsStateWithLifecycle()
    LaunchedEffect(tick) { if (tick > 0) scan.refocus() }
}
