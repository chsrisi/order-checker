package com.bakingholic.orderchecker.ui.ops

import com.bakingholic.orderchecker.api.model.ShopeeOrderResponse
import com.bakingholic.orderchecker.api.model.StockUpdateResponse
import com.bakingholic.orderchecker.api.model.WarehouseItemResponse
import com.bakingholic.orderchecker.ops.ActionResult
import androidx.annotation.StringRes
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.ops.OpsRepository
import com.bakingholic.orderchecker.ops.QueueOutcome
import com.bakingholic.orderchecker.ops.ScanQueue
import com.bakingholic.orderchecker.ops.StockItem
import com.bakingholic.orderchecker.ops.StockPlan
import com.bakingholic.orderchecker.ops.LayoutStore
import com.bakingholic.orderchecker.ops.LocationIndex
import com.bakingholic.orderchecker.ops.Tray
import com.bakingholic.orderchecker.ops.matchLocation
import com.bakingholic.orderchecker.api.model.TaskPickResponse
import com.bakingholic.orderchecker.ops.taskPickWarning
import com.bakingholic.orderchecker.ops.displayCode
import com.bakingholic.orderchecker.ops.claimedOrder
import com.bakingholic.orderchecker.ops.pickWarning
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

/**
 * A message for the operator, shown like v1 (kept on purpose, V2_DELTA D8 / Q31): [alert] as a
 * dialog that must be dismissed, otherwise a snackbar.
 */
data class UiMessage(val text: UiText, val isError: Boolean = false, val alert: Boolean = false) {
    /** A server `detail`, shown as it came. */
    constructor(text: String, isError: Boolean = false, alert: Boolean = false) : this(UiText.Raw(text), isError, alert)
}

/**
 * The operator actions of the scaffold screens (V2_UX §2.2), with v1's messages. Lives in the
 * view model, so the selected order survives leaving the Orders screen (C4).
 */
/** The outcome of looking up a scanned item for Stockkeeping. */
sealed interface ItemLookup {
    data class Found(val item: StockItem) : ItemLookup

    data object NotFound : ItemLookup

    data object Several : ItemLookup

    data class Failed(val message: UiText) : ItemLookup
}

/** The parts of an item for the Finder tray (T13.3). */
sealed interface PartsLookup {
    data object Plain : PartsLookup

    data class Parts(val parts: List<Triple<String, String?, Int>>) : PartsLookup

    data class Failed(val message: UiText) : PartsLookup
}

class OpsController(
    val repo: OpsRepository,
    private val scope: CoroutineScope,
    /** `/v2/meta` `stock_location_mode` (`single` | `multi`), null until the meta is loaded. */
    val stockMode: StateFlow<String?> = MutableStateFlow(null),
    /** The warehouse layout for labels and the map (T13.8); none in tests that don't need it. */
    private val layouts: LayoutStore? = null,
    /** `features.warehouse_map` and this device's switch (P-91): draw the map in the tray. */
    val mapEnabled: StateFlow<Boolean> = MutableStateFlow(false),
) {
    /** Location ids ↔ clusters and labels; empty until a layout is known. */
    val locations: StateFlow<LocationIndex> = layouts?.index ?: MutableStateFlow(LocationIndex.EMPTY)

    /** Fetches the layout when the cached one is old; screens that show locations call it. */
    fun refreshLayout() {
        val store = layouts ?: return
        scope.launch { store.refresh() }
    }

    /** A trial event (P-88): sent in the background, a failure is ignored, nothing waits. */
    fun event(name: String, vararg props: Pair<String, Any?>) {
        scope.launch { runCatching { repo.postEvent(name, props.toMap()) } }
    }

    private val _selectedOrder = MutableStateFlow<String?>(null)
    val selectedOrder: StateFlow<String?> = _selectedOrder
    private val _messages = MutableSharedFlow<UiMessage>(extraBufferCapacity = 8)
    val messages: SharedFlow<UiMessage> = _messages

    /** The Picking order scans (T12.2): claimed one at a time, in the order scanned. */
    val orderQueue = ScanQueue(scope) { orderSn, note -> claim(orderSn, note) }

    /** The Outbound label scans (T12.2). */
    val outboundQueue = ScanQueue(scope) { label, _ -> saveOutbound(label) }

    /** Scans queued or being sent on either screen; logging out would lose them (P-62). */
    val pendingScans: Int get() = orderQueue.waiting + outboundQueue.waiting
    private val _saving = MutableStateFlow(false)
    val saving: StateFlow<Boolean> = _saving
    private val _found = MutableStateFlow<List<WarehouseItemResponse>?>(null)
    val found: StateFlow<List<WarehouseItemResponse>?> = _found

    /** The last Finder search, for the bin-lookup row (P-83). */
    private val _lastQuery = MutableStateFlow("")
    val lastQuery: StateFlow<String> = _lastQuery

    /** The Finder tray (T13.4): kept here, so it survives leaving the Finder. */
    private val _tray = MutableStateFlow<Tray?>(null)
    val tray: StateFlow<Tray?> = _tray

    fun openTray(tray: Tray?) {
        _tray.value = tray
    }

    /** Bumped when a pop-up closes: the visible screen puts the cursor back into its scan field. */
    private val _refocus = MutableStateFlow(0)
    val refocus: StateFlow<Int> = _refocus

    fun requestRefocus() {
        _refocus.value++
    }

    private fun say(text: UiText, isError: Boolean = false, alert: Boolean = false) {
        _messages.tryEmit(UiMessage(text, isError, alert))
    }

    private fun say(@StringRes id: Int, vararg args: Any) = say(UiText.res(id, *args))

    /** v1's failure handling: 409 (duplicate) as an alert with the server's detail. */
    private fun failed(result: ActionResult.Failed, @StringRes fallback: Int) = when {
        result.code == 409 -> say(result.message, isError = true, alert = true)
        else -> say(failureText(result, fallback), isError = true)
    }

    /** The wording of a failed call, for screens that show it inline instead of as a message. */
    fun failureText(result: ActionResult.Failed, @StringRes fallback: Int): UiText = when {
        result.code == 0 -> UiText.res(R.string.err_offline)
        result.code >= 500 -> UiText.res(R.string.err_server)
        else -> UiText.join(UiText.res(fallback), result.message)
    }

    /** 409: this screen is stale (a push may have been missed), so reload it. */
    private fun orderFailed(result: ActionResult.Failed, @StringRes fallback: Int) {
        failed(result, fallback)
        if (result.code == 409) repo.requestSnapshots()
    }

    private fun launchSaving(block: suspend () -> Unit) {
        scope.launch {
            _saving.value = true
            try {
                block()
            } finally {
                _saving.value = false
            }
        }
    }

    /** Input shows the Item mode; only possible with a selected order (V2_PICKING_SPEC §5.1). */
    private val _itemMode = MutableStateFlow(false)
    val itemMode: StateFlow<Boolean> = _itemMode

    /** The scanned SKU waiting for its quantity, for the selected order. */
    private val _pendingSku = MutableStateFlow<String?>(null)
    val pendingSku: StateFlow<String?> = _pendingSku

    init {
        // The selected order may leave the list (done, cancelled). Right after a claim its frame
        // has not arrived yet, so it must have been in the list before.
        scope.launch {
            var previous = emptyList<ShopeeOrderResponse>()
            repo.orders.collect { orders ->
                val selected = _selectedOrder.value
                val before = previous.firstOrNull { it.orderSn == selected }
                previous = orders
                if (before != null && orders.none { it.orderSn == selected }) {
                    selectOrder(null)
                    if (repo.ordersLoaded.value) { // else: logged out
                        say(UiText.res(R.string.msg_order_gone, displayCode(before), before.orderSn), alert = true)
                    }
                }
            }
        }
    }

    /** Selects [orderSn]; Input switches to the Item mode unless [itemMode] says otherwise. */
    fun selectOrder(orderSn: String?, itemMode: Boolean = orderSn != null) {
        if (orderSn != _selectedOrder.value) _pendingSku.value = null
        _selectedOrder.value = orderSn
        _itemMode.value = itemMode && orderSn != null
    }

    fun setItemMode(on: Boolean) {
        _itemMode.value = on && _selectedOrder.value != null
        _pendingSku.value = null
    }

    fun scanSku(sku: String?) {
        _pendingSku.value = sku
    }

    fun clear() {
        orderQueue.clear()
        outboundQueue.clear()
        selectOrder(null)
        _found.value = null
        _tray.value = null
        _lastQuery.value = ""
        repo.clear()
    }

    /** A held order found by a label's tracking number: the scanned value → the order to take over. */
    private val claimTargets = mutableMapOf<String, String>()

    /** Order mode: queue the scanned label (order number or tracking number) for a claim (T12.2). */
    fun acquire(orderSn: String) {
        orderQueue.offer(orderSn.trim())
    }

    /** The wording of a failed queued scan: offline, server trouble, or what the server said. */
    private fun queueFailure(result: ActionResult.Failed): UiText = when {
        result.code == 0 -> UiText.res(R.string.err_offline)
        result.code >= 500 -> UiText.res(R.string.err_server)
        else -> result.message
    }

    /**
     * One queued order scan: claim it; on 404 sync Shopee once and claim again (v1), shown as a
     * note on the line instead of a blocking dialog. The order is selected; Input switches to the
     * Item mode only when no other order scan is waiting, so the next one stays visible.
     */
    private suspend fun claim(orderSn: String, note: (UiText) -> Unit): QueueOutcome {
        // Any scan goes to the server: a TikTok Shop or Tokopedia regular label holds only the
        // courier's tracking number, which the server resolves to its order (2026-12-19).
        var result = repo.acquire(orderSn)
        if (result is ActionResult.Failed && result.code == 404) {
            note(UiText.res(R.string.msg_order_refresh))
            val synced = repo.syncOrders()
            result = if (synced is ActionResult.Ok) repo.acquire(orderSn) else result
            if (result is ActionResult.Failed && result.code == 404) {
                return QueueOutcome.Failed(UiText.res(R.string.msg_order_not_found))
            }
        }
        return when (result) {
            is ActionResult.Ok -> {
                selectOrder(result.value ?: orderSn, itemMode = orderQueue.waiting <= 1) // this line still counts
                QueueOutcome.Done
            }
            is ActionResult.Failed -> {
                if (result.code == 409) repo.requestSnapshots()
                val holder = result.params["owner"].takeIf { result.errorCode == "order_claimed_by_other" }
                result.params["order_sn"]?.takeIf { holder != null && it != orderSn }?.let { claimTargets[orderSn] = it }
                QueueOutcome.Failed(queueFailure(result), heldBy = holder)
            }
        }
    }

    /**
     * Takes an order another worker holds, with its picks, after the worker confirmed (T12.4).
     * Its red line goes and the order is selected; a refusal is an alert.
     */
    fun takeOver(scanned: String) = launchSaving {
        val orderSn = claimTargets[scanned] ?: scanned
        when (val r = repo.takeOver(orderSn)) {
            is ActionResult.Ok -> {
                claimTargets.remove(scanned)
                orderQueue.resolve(scanned)
                selectOrder(orderSn)
                say(R.string.msg_taken_over, orderSn)
            }
            is ActionResult.Failed -> failed(r, R.string.fail_take_over)
        }
    }

    /** Item mode: picks the pending SKU into the selected order; warns, never blocks (Q63). */
    fun pick(qty: Int) {
        val orderSn = _selectedOrder.value ?: return say(UiText.res(R.string.msg_no_order), alert = true)
        val sku = _pendingSku.value ?: return
        _pendingSku.value = null
        launchSaving {
            when (val result = repo.pick(orderSn, sku, qty)) {
                is ActionResult.Ok -> {
                    val order = repo.orders.value.firstOrNull { it.orderSn == orderSn }
                    val warning = order?.let { pickWarning(it, result.value.sku, result.value.qty) }
                    if (warning != null) say(warning, alert = true) else say(R.string.msg_scan_posted)
                }
                is ActionResult.Failed -> orderFailed(result, R.string.fail_scan)
            }
        }
    }

    /** Takes a quantity off an order; it goes back to stock at once. */
    fun unassign(orderSn: String, sku: String, qty: Int) = launchSaving {
        when (val r = repo.unassign(orderSn, sku, qty)) {
            is ActionResult.Ok -> say(R.string.msg_returned, qty, sku)
            is ActionResult.Failed -> orderFailed(r, R.string.fail_unassign)
        }
    }

    /** Queues an outbound label (T12.2). */
    fun outbound(content: String) {
        outboundQueue.offer(content.trim())
    }

    /** One queued label: a label this worker already has open is recorded, so it is neutral (P-61). */
    private suspend fun saveOutbound(label: String): QueueOutcome = when (val r = repo.outbound(label)) {
        is ActionResult.Ok -> QueueOutcome.Done
        is ActionResult.Failed -> when (r.errorCode) {
            "duplicate_scan" -> QueueOutcome.Neutral(UiText.res(R.string.queue_already_scanned, label))
            else -> QueueOutcome.Failed(queueFailure(r))
        }
    }

    /**
     * The item behind a Stockkeeping scan: an SKU on record first (no call), else the server's
     * exact lookup (SKU or supplier barcode). One search result counts as found; the next step
     * shows its name, so a wrong match is visible before anything changes.
     */
    fun resolveItem(raw: String, onResult: (ItemLookup) -> Unit) {
        val query = raw.trim()
        repo.stocks.value.firstOrNull { it.sku.equals(query, ignoreCase = true) }?.let {
            return onResult(ItemLookup.Found(StockItem(it.sku, it.itemName)))
        }
        launchSaving {
            onResult(
                when (val r = repo.findItems(query)) {
                    is ActionResult.Ok -> when (r.value.size) {
                        0 -> ItemLookup.NotFound
                        1 -> ItemLookup.Found(StockItem(r.value[0].sku, r.value[0].itemName))
                        else -> r.value.firstOrNull { it.sku.equals(query, ignoreCase = true) }
                            ?.let { ItemLookup.Found(StockItem(it.sku, it.itemName)) } ?: ItemLookup.Several
                    }
                    is ActionResult.Failed -> ItemLookup.Failed(failureText(r, R.string.fail_lookup))
                },
            )
        }
    }

    /** Sends a confirmed Stockkeeping change; the screen shows the outcome inline (V2_UX §2.10). */
    fun applyStock(plan: StockPlan, onResult: (ActionResult<StockUpdateResponse>) -> Unit) = launchSaving {
        onResult(repo.updateStock(plan.sku, plan.qty, plan.mode, plan.location, plan.moveTo))
    }

    // ------------------------------------------------------------------ tasks (T9.4)

    /** A count task's confirmed count (the guided Count in task mode): error text or null. */
    fun countTask(taskId: Int, plan: StockPlan, onResult: (error: UiText?) -> Unit) = launchSaving {
        when (val r = repo.countTask(taskId, plan.sku, plan.qty, plan.location)) {
            is ActionResult.Ok -> {
                say(R.string.msg_count_done)
                onResult(null)
            }
            is ActionResult.Failed -> {
                if (r.code == 404 || r.code == 409) repo.refreshTasks() // reassigned or cancelled meanwhile
                onResult(if (r.code == 409 || r.code == 404) r.message else failureText(r, R.string.fail_count))
            }
        }
    }

    /** Picks into a pick task; warns on an over-pick, never blocks (as for orders). */
    fun pickTask(taskId: Int, sku: String, qty: Int, onDone: (TaskPickResponse) -> Unit = {}) = launchSaving {
        when (val r = repo.pickTask(taskId, sku, qty)) {
            is ActionResult.Ok -> {
                val task = repo.tasks.value.firstOrNull { it.id == taskId }
                val warning = task?.let { taskPickWarning(it, r.value.sku, r.value.qty) }
                when {
                    r.value.status == TaskPickResponse.Status.DONE -> say(R.string.msg_task_done)
                    warning != null -> say(warning, alert = true)
                    else -> say(R.string.msg_scan_posted)
                }
                onDone(r.value)
            }
            is ActionResult.Failed -> taskFailed(r, R.string.fail_scan)
        }
    }

    fun unassignTask(taskId: Int, sku: String, qty: Int) = launchSaving {
        when (val r = repo.unassignTask(taskId, sku, qty)) {
            is ActionResult.Ok -> say(if (r.value.status == TaskPickResponse.Status.DONE) R.string.msg_returned_done else R.string.msg_returned, qty, sku)
            is ActionResult.Failed -> taskFailed(r, R.string.fail_unassign)
        }
    }

    /** Can't finish (T7): the task waits for the admin. */
    fun blockTask(taskId: Int, reason: String, onDone: () -> Unit) = launchSaving {
        when (val r = repo.blockTask(taskId, reason)) {
            is ActionResult.Ok -> {
                say(R.string.msg_sent_admin, reason)
                onDone()
            }
            is ActionResult.Failed -> taskFailed(r, R.string.fail_block)
        }
    }

    /** 404/409: the task changed elsewhere (reassigned, cancelled, done), so reload the list. */
    private suspend fun taskFailed(result: ActionResult.Failed, @StringRes fallback: Int) {
        if (result.code == 404) say(result.message, isError = true, alert = true) else failed(result, fallback)
        if (result.code == 404 || result.code == 409) repo.refreshTasks()
    }

    /**
     * A Finder search. One result opens its tray straight away (P-82); a location on record
     * keeps "not found" quiet, since the bin-lookup row answers it (P-83).
     */
    fun find(query: String) = launchSaving {
        _lastQuery.value = query
        when (val r = repo.findItems(query)) {
            is ActionResult.Ok -> {
                _found.value = r.value
                val single = r.value.singleOrNull()
                _tray.value = single?.let { Tray.Item(it.sku, it.itemName) }
                val bin = matchLocation(repo.stocks.value, query) != null
                if (r.value.isEmpty() && !bin) say(R.string.msg_no_items)
            }
            is ActionResult.Failed -> failed(r, R.string.fail_search)
        }
    }

    /** An assembled item's parts for its tray: null when it isn't assembled. */
    suspend fun itemParts(sku: String): PartsLookup = when (val r = repo.itemParts(sku)) {
        is ActionResult.Ok ->
            if (r.value.assembled) PartsLookup.Parts(r.value.parts.map { Triple(it.sku, it.itemName, it.quantity) }) else PartsLookup.Plain
        is ActionResult.Failed -> PartsLookup.Failed(failureText(r, R.string.tray_parts_failed))
    }
}
