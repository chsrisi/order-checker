package com.bakingholic.orderchecker.ops

import com.bakingholic.orderchecker.api.model.ItemPartsResponse
import com.bakingholic.orderchecker.api.model.OutboundCreate
import com.bakingholic.orderchecker.api.model.OutboundResponse
import com.bakingholic.orderchecker.api.model.OrderPickRequest
import com.bakingholic.orderchecker.api.model.OrderPickResponse
import com.bakingholic.orderchecker.api.model.ShopeeOrderResponse
import com.bakingholic.orderchecker.api.model.StockCreate
import com.bakingholic.orderchecker.api.model.TaskBlockRequest
import com.bakingholic.orderchecker.api.model.TaskCountRequest
import com.bakingholic.orderchecker.api.model.TaskPickResponse
import com.bakingholic.orderchecker.api.model.TaskResponse
import com.bakingholic.orderchecker.api.model.V2TaskListResponse
import com.bakingholic.orderchecker.api.model.StockUpdateResponse
import com.bakingholic.orderchecker.api.model.WarehouseItemResponse
import com.bakingholic.orderchecker.auth.SessionManager
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.net.ApiRequest
import com.bakingholic.orderchecker.net.ServerError
import com.bakingholic.orderchecker.net.errorText
import com.bakingholic.orderchecker.net.ApiResponse
import com.bakingholic.orderchecker.ws.WsClient
import com.bakingholic.orderchecker.ws.WsEventType
import com.bakingholic.orderchecker.ws.WsFrame
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.net.URLEncoder

/** A row of the `stocks_update` frame (WS payloads are not in the OpenAPI export). */
@Serializable
data class StockRow(
    val id: Int = 0,
    val sku: String,
    val stock: Int,
    val location: String? = null,
    @SerialName("item_name") val itemName: String? = null,
)

/** A row of the `pick_item_entries_update` frame, shared with v1. */
@Serializable
private data class PickRow(
    val sku: String,
    val qty: Int,
    @SerialName("order_sn") val orderSn: String? = null,
    @SerialName("item_name") val itemName: String? = null,
)

/**
 * Outcome of an operator action: the decoded body, or the HTTP status, the API's detail and,
 * since T10.3, its error code and params ([ServerError]).
 */
sealed interface ActionResult<out T> {
    data class Ok<T>(val value: T) : ActionResult<T>

    data class Failed(
        val code: Int,
        val detail: String,
        val errorCode: String? = null,
        val params: Map<String, String> = emptyMap(),
    ) : ActionResult<Nothing> {
        /** The server's error in the chosen language when the app knows its code, else `detail`. */
        val message: UiText get() = errorText(errorCode, params) ?: UiText.Raw(detail)
    }
}

/**
 * Orders, picks, outbound history and stock as the server pushes them over `/v2/ws` (snapshots
 * requested on every connect, like v1), plus the operator actions over `/v2` HTTP. The lists are
 * dropped on logout.
 */
class OpsRepository(
    private val session: SessionManager,
    private val ws: WsClient,
    scope: CoroutineScope,
) {
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }
    private val _orders = MutableStateFlow<List<ShopeeOrderResponse>>(emptyList())
    val orders: StateFlow<List<ShopeeOrderResponse>> = _orders
    private val _picks = MutableStateFlow<List<OrderPick>>(emptyList())
    val picks: StateFlow<List<OrderPick>> = _picks
    private val _outbounds = MutableStateFlow<List<OutboundResponse>>(emptyList())
    val outbounds: StateFlow<List<OutboundResponse>> = _outbounds
    private val _stocks = MutableStateFlow<List<StockRow>>(emptyList())
    val stocks: StateFlow<List<StockRow>> = _stocks

    /** The worker's open and blocked tasks (T9.4): `GET /v2/tasks` on connect, then `tasks_update`. */
    private val _tasks = MutableStateFlow<List<TaskResponse>>(emptyList())
    val tasks: StateFlow<List<TaskResponse>> = _tasks

    /** False between logout and the next order snapshot: an empty list then means nothing. */
    private val _ordersLoaded = MutableStateFlow(false)
    val ordersLoaded: StateFlow<Boolean> = _ordersLoaded

    init {
        scope.launch {
            ws.state.collect {
                if (it == WsClient.State.CONNECTED) {
                    requestSnapshots()
                    refreshTasks() // no WS command for tasks: the command loop is shared with v1
                }
            }
        }
        scope.launch {
            ws.frames.collect { frame -> if (frame is WsFrame.Event) apply(frame.type, frame.data) }
        }
    }

    fun requestSnapshots() {
        ws.send("get_orders") // orders and pick entries
        ws.send("get_items") // outbound history
        ws.send("get_stocks")
    }

    private fun <T> decode(serializer: KSerializer<T>, data: JsonArray): List<T> =
        runCatching { json.decodeFromJsonElement(ListSerializer(serializer), data) }.getOrDefault(emptyList())

    internal fun apply(type: WsEventType, data: JsonArray) {
        when (type) {
            WsEventType.ORDERS -> {
                _orders.value = decode(ShopeeOrderResponse.serializer(), data)
                _ordersLoaded.value = true
            }
            WsEventType.PICK_ITEM_ENTRIES -> _picks.value = decode(PickRow.serializer(), data)
                // Rows without an order are v1's pool, which v2 does not have (V2_PICKING_DELTA Q66).
                .mapNotNull { row -> row.orderSn?.let { OrderPick(it, row.sku, row.itemName, row.qty) } }
            WsEventType.OUTBOUNDS -> _outbounds.value = decode(OutboundResponse.serializer(), data)
                .sortedByDescending { it.createdAt }
            WsEventType.STOCKS -> _stocks.value = decode(StockRow.serializer(), data)
            WsEventType.TASKS -> _tasks.value = decode(TaskResponse.serializer(), data)
            WsEventType.USERS -> Unit
            WsEventType.DEVICE_COMMAND -> Unit // handled by DeviceCommandRunner (AppGraph)
        }
    }

    fun clear() {
        _ordersLoaded.value = false // before the list empties: see OpsController
        _orders.value = emptyList()
        _picks.value = emptyList()
        _outbounds.value = emptyList()
        _stocks.value = emptyList()
        _tasks.value = emptyList()
    }

    private fun failure(response: ApiResponse): ActionResult.Failed {
        val error = ServerError.parse(response.body)
        return ActionResult.Failed(response.code, error.detail ?: "Status ${response.code}", error.code, error.params)
    }

    private suspend fun <T> call(request: ApiRequest, parse: (String) -> T): ActionResult<T> {
        val response = runCatching { session.authorized(request) }.getOrElse {
            return ActionResult.Failed(0, it.message ?: "Cannot reach the server")
        }
        return if (response.isSuccessful) ActionResult.Ok(parse(response.body)) else failure(response)
    }

    private inline fun <reified T> body(value: T, serializer: KSerializer<T>) = json.encodeToString(serializer, value)

    /** Claims what was scanned (an order number or a label's tracking number); answers the order claimed, null from an empty body. */
    suspend fun acquire(scanned: String) =
        call(ApiRequest("POST", "/v2/orders/acquire", query = mapOf("order_sn" to scanned))) { claimedOrder(it) }

    /** Takes the order, with its picks, from whoever holds it (T12.4). */
    suspend fun takeOver(orderSn: String) = call(
        ApiRequest("POST", "/v2/orders/${URLEncoder.encode(orderSn, "UTF-8").replace("+", "%20")}/takeover"),
    ) { }

    /** v1's "backend refresh" when an order is not found: a Shopee sync. */
    suspend fun syncOrders() = call(ApiRequest("GET", "/v2/orders", query = mapOf("refresh" to "true"))) { }

    /** Picks straight into the order (V2_PICKING_SPEC); answers the resolved SKU and its total. */
    suspend fun pick(orderSn: String, sku: String, qty: Int) = orderPicks(orderSn, "", sku, qty)

    /** Takes [qty] off the order and returns it to stock. */
    suspend fun unassign(orderSn: String, sku: String, qty: Int) = orderPicks(orderSn, "/unassign", sku, qty)

    private suspend fun orderPicks(orderSn: String, suffix: String, sku: String, qty: Int) = call(
        ApiRequest(
            "POST",
            // The label is scanned text: escape it as one path segment.
            "/v2/orders/${URLEncoder.encode(orderSn, "UTF-8").replace("+", "%20")}/picks$suffix",
            jsonBody = body(OrderPickRequest(qty = qty, sku = sku), OrderPickRequest.serializer()),
        ),
    ) { json.decodeFromString(OrderPickResponse.serializer(), it) }

    /** Reloads the task list (on connect; a `tasks_update` frame follows every change anyway). */
    suspend fun refreshTasks(): ActionResult<V2TaskListResponse> {
        val result = call(ApiRequest("GET", "/v2/tasks")) { json.decodeFromString(V2TaskListResponse.serializer(), it) }
        if (result is ActionResult.Ok) _tasks.value = result.value.tasks
        return result
    }

    suspend fun countTask(taskId: Int, sku: String, qty: Int, location: String?) = call(
        ApiRequest(
            "POST",
            "/v2/tasks/$taskId/count",
            jsonBody = body(TaskCountRequest(qty = qty, sku = sku, location = location), TaskCountRequest.serializer()),
        ),
    ) { json.decodeFromString(TaskResponse.serializer(), it) }

    suspend fun pickTask(taskId: Int, sku: String, qty: Int) = taskPicks(taskId, "", sku, qty)

    suspend fun unassignTask(taskId: Int, sku: String, qty: Int) = taskPicks(taskId, "/unassign", sku, qty)

    private suspend fun taskPicks(taskId: Int, suffix: String, sku: String, qty: Int) = call(
        ApiRequest(
            "POST",
            "/v2/tasks/$taskId/picks$suffix",
            jsonBody = body(OrderPickRequest(qty = qty, sku = sku), OrderPickRequest.serializer()),
        ),
    ) { json.decodeFromString(TaskPickResponse.serializer(), it) }

    suspend fun blockTask(taskId: Int, reason: String) = call(
        ApiRequest("POST", "/v2/tasks/$taskId/block", jsonBody = body(TaskBlockRequest(reason = reason), TaskBlockRequest.serializer())),
    ) { json.decodeFromString(TaskResponse.serializer(), it) }

    suspend fun outbound(content: String) = call(
        ApiRequest("POST", "/v2/outbound", jsonBody = body(OutboundCreate(content = content), OutboundCreate.serializer())),
    ) { }

    suspend fun findItems(query: String) = call(ApiRequest("GET", "/v2/items/find", query = mapOf("query" to query))) {
        json.decodeFromString(ListSerializer(WarehouseItemResponse.serializer()), it)
    }

    /** An item's parts by the standard BOM (T13.3); the SKU from a find result. */
    suspend fun itemParts(sku: String) = call(
        ApiRequest("GET", "/v2/items/${URLEncoder.encode(sku, "UTF-8").replace("+", "%20")}/parts"),
    ) { json.decodeFromString(ItemPartsResponse.serializer(), it) }

    /** The warehouse layout as JSON text (T13.8); parsed by [parseLayout]. */
    /**
     * `GET /v2/layout` with the last [etag] as `If-None-Match` (P-87): the layout text and its
     * ETag, or `Ok(null)` when it hasn't changed (304).
     */
    suspend fun layout(etag: String?): ActionResult<LayoutAnswer?> {
        val headers = etag?.let { mapOf("If-None-Match" to it) } ?: emptyMap()
        val response = runCatching { session.authorized(ApiRequest("GET", "/v2/layout", headers = headers)) }.getOrElse {
            return ActionResult.Failed(0, it.message ?: "Cannot reach the server")
        }
        return when {
            response.code == 304 -> ActionResult.Ok(null)
            response.isSuccessful -> ActionResult.Ok(LayoutAnswer(response.body, response.etag))
            else -> failure(response)
        }
    }

    /** One trial event of the map (P-88); the caller never waits on it. */
    suspend fun postEvent(name: String, props: Map<String, Any?>) = call(
        ApiRequest(
            "POST",
            "/v2/events",
            jsonBody = buildJsonObject {
                put("name", name)
                put(
                    "props",
                    buildJsonObject {
                        props.forEach { (k, v) ->
                            when (v) {
                                null -> put(k, JsonNull)
                                is Boolean -> put(k, v)
                                is Number -> put(k, v)
                                else -> put(k, v.toString())
                            }
                        }
                    },
                )
            }.toString(),
        ),
    ) { }

    suspend fun updateStock(sku: String, qty: Int, mode: StockCreate.Mode, location: String?, moveTo: String?) = call(
        ApiRequest(
            "POST",
            "/v2/stocks/update",
            jsonBody = body(StockCreate(sku = sku, stock = qty, location = location, mode = mode, moveTo = moveTo), StockCreate.serializer()),
        ),
    ) { json.decodeFromString(StockUpdateResponse.serializer(), it) }
}
