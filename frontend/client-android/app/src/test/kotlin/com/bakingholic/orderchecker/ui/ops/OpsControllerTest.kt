package com.bakingholic.orderchecker.ui.ops

import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.core.en
import com.bakingholic.orderchecker.core.id
import com.bakingholic.orderchecker.auth.InMemoryTokenStore
import com.bakingholic.orderchecker.auth.SessionManager
import com.bakingholic.orderchecker.auth.Tokens
import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.net.AddressSelector
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.ops.OpsRepository
import com.bakingholic.orderchecker.ops.OrderPick
import com.bakingholic.orderchecker.ops.QueueState
import com.bakingholic.orderchecker.ops.ScanQueue
import com.bakingholic.orderchecker.ops.Tray
import com.bakingholic.orderchecker.ws.WsClient
import com.bakingholic.orderchecker.ws.WsEventType
import java.util.Base64
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** The picking rules of the client (V2_PICKING_SPEC §5) against a fake server. */
class OpsControllerTest {
    private val server = MockWebServer()
    private val scope = CoroutineScope(Dispatchers.Unconfined)
    private val messages = LinkedBlockingQueue<UiMessage>()
    private lateinit var repo: OpsRepository
    private lateinit var ops: OpsController

    @Before
    fun setUp() {
        server.start()
        val profile = ServerProfile(server.url("/").toString().trimEnd('/'))
        val info = AppInfo(1, "2.0.0")
        val http = OkHttpClient()
        val session = SessionManager(ApiClient(http, info, { profile }, AddressSelector()), InMemoryTokenStore(Tokens(jwt(), "r")))
        repo = OpsRepository(session, WsClient(http, session, info, { profile }, { null }, {}, scope), scope)
        ops = OpsController(repo, scope)
        scope.launch { ops.messages.collect { messages += it } }
    }

    @After
    fun tearDown() {
        scope.cancel()
        server.shutdown()
    }

    private fun jwt(): String {
        fun part(s: String) = Base64.getUrlEncoder().withoutPadding().encodeToString(s.toByteArray())
        return part("{}") + "." + part("""{"sub":"op","sid":"s","exp":${System.currentTimeMillis() / 1000 + 3600}}""") + ".x"
    }

    private fun orders(vararg sns: String) = repo.apply(
        WsEventType.ORDERS,
        Json.parseToJsonElement(
            sns.joinToString(",", "[", "]") {
                """{"order_sn":"$it","ship_by":"2026-11-26T00:00:00Z","status":"READY_TO_SHIP","item_list":[{"component_sku":"A","quantity":2}]}"""
            },
        ).jsonArray,
    )

    private fun message(): UiMessage = messages.poll(5, TimeUnit.SECONDS) ?: error("no message")

    /** The English text of a message, as the operator would read it in English. */
    private val UiMessage.plain: String get() = text.en!!

    /** Compares messages by what they say, not by how they are built. */
    private fun UiMessage.english() = Triple(text.en, isError, alert)

    private fun answer(code: Int, body: String) = server.enqueue(MockResponse().setResponseCode(code).setBody(body))

    private fun line(sku: String, qty: Int) = answer(200, """{"order_sn":"261125A","sku":"$sku","qty":$qty,"item_name":null}""")

    @Test
    fun itemModeNeedsAnOrder() {
        ops.setItemMode(true)
        assertFalse(ops.itemMode.value)
        ops.scanSku("A")
        ops.pick(1)
        assertEquals("No order selected.", message().plain)
        assertEquals(0, server.requestCount)
        ops.selectOrder("261125A")
        assertTrue(ops.itemMode.value)
    }

    @Test
    fun pickGoesIntoTheSelectedOrderAndWarns() {
        orders("261125A")
        ops.selectOrder("261125A")
        line("A", 2)
        ops.scanSku("BARCODE")
        ops.pick(2)
        assertEquals(UiMessage("Scan entry posted.").english(), message().english())
        val request = server.takeRequest()
        assertEquals("/v2/orders/261125A/picks", request.path)
        assertEquals("""{"qty":2,"sku":"BARCODE"}""", request.body.readUtf8())
        assertNull(ops.pendingSku.value)

        line("A", 3)
        ops.scanSku("A")
        ops.pick(1)
        assertTrue(message().let { it.alert && it.plain.contains("exceeds requirement (2)") })
        line("OTHER", 1)
        ops.scanSku("OTHER")
        ops.pick(1)
        assertTrue(message().let { it.alert && it.plain.contains("not part of this order") })
    }

    @Test
    fun scannedOrderNumbersAreOnePathSegment() {
        ops.selectOrder("261125 A/B?#")
        line("A", 1)
        ops.scanSku("A")
        ops.pick(1)
        assertEquals("/v2/orders/261125%20A%2FB%3F%23/picks", server.takeRequest(5, TimeUnit.SECONDS)!!.path)
    }

    @Test
    fun unassignReturnsToStockAndShowsConflicts() {
        line("A", 0)
        ops.unassign("261125A", "A", 2)
        assertEquals("Returned 2 × A to stock.", message().plain)
        assertEquals("/v2/orders/261125A/picks/unassign", server.takeRequest().path)
        answer(409, """{"detail":"Order already completed"}""")
        ops.unassign("261125A", "A", 1)
        assertEquals(UiMessage("Order already completed", isError = true, alert = true).english(), message().english())
    }

    @Test
    fun selectionClearsWhenTheOrderLeavesTheList() {
        orders("261125A", "261125B")
        ops.selectOrder("261125A")
        ops.scanSku("A")
        orders("261125A", "261125B")
        assertNotNull(ops.selectedOrder.value)
        // Tapped between two snapshots: still noticed.
        ops.selectOrder("261125B")
        orders("261125A")
        assertNull(ops.selectedOrder.value)
        assertFalse(ops.itemMode.value)
        assertNull(ops.pendingSku.value)
        assertTrue(message().let { it.alert && it.plain.contains("261125B") })
    }

    @Test
    fun aFreshClaimKeepsItsSelectionUntilItsFrameArrives() {
        orders("261125B")
        ops.selectOrder("261125A")
        orders("261125B")
        assertEquals("261125A", ops.selectedOrder.value)
        orders("261125A", "261125B")
        assertEquals("261125A", ops.selectedOrder.value)
    }

    @Test
    fun logoutClearsTheSelectionSilently() {
        orders("261125A")
        ops.selectOrder("261125A")
        repo.clear()
        assertNull(ops.selectedOrder.value)
        assertTrue(messages.isEmpty())
    }

    @Test
    fun anotherOrderDropsTheWaitingSku() {
        ops.selectOrder("261125A")
        ops.scanSku("A")
        ops.selectOrder("261125A") // a tap on the same order keeps it
        assertEquals("A", ops.pendingSku.value)
        ops.selectOrder("261125B")
        assertNull(ops.pendingSku.value)
    }

    // ------------------------------------------------------------------ tasks (T9.4)
    /** Calls finish on OkHttp's thread: wait for their effect. */
    private fun eventually(check: () -> Boolean) {
        val until = System.currentTimeMillis() + 5_000
        while (!check()) {
            if (System.currentTimeMillis() > until) error("condition not reached")
            Thread.sleep(10)
        }
    }

    private fun taskFrame(vararg json: String) = repo.apply(WsEventType.TASKS, Json.parseToJsonElement(json.joinToString(",", "[", "]")).jsonArray)

    private fun pickTask(id: Int, picked: Int) =
        """{"id":$id,"type":"pick","status":"open","in_progress":${picked > 0},"assigned_to":"op","created_by":"boss","created_at":"2026-11-27T10:00:00Z",
            "lines":[{"id":1,"kind":"leaf","sku":"A","qty":2,"picked":$picked}]}"""

    @Test
    fun tasksFollowTheirFrames() {
        taskFrame(pickTask(7, 0))
        assertEquals(listOf(7), repo.tasks.value.map { it.id })
        repo.clear()
        assertTrue(repo.tasks.value.isEmpty())
    }

    @Test
    fun taskPickPostsToTheTaskAndSaysDoneOrWarns() {
        taskFrame(pickTask(7, 0))
        answer(200, """{"task_id":7,"sku":"A","qty":2,"required":2,"item_name":null,"status":"done"}""")
        ops.pickTask(7, "BARCODE", 2)
        assertEquals("Task done.", message().plain)
        val request = server.takeRequest()
        assertEquals("/v2/tasks/7/picks", request.path)
        assertEquals("""{"qty":2,"sku":"BARCODE"}""", request.body.readUtf8())

        answer(200, """{"task_id":7,"sku":"A","qty":3,"required":2,"item_name":null,"status":"open"}""")
        ops.pickTask(7, "A", 1)
        assertTrue(message().let { it.alert && it.plain.contains("exceeds requirement (2)") })
    }

    @Test
    fun aTaskThatChangedElsewhereReloadsTheList() {
        taskFrame(pickTask(7, 0))
        answer(404, """{"detail":"Task not found or not assigned to you"}""")
        answer(200, """{"tasks":[],"order_tasks":[]}""")
        ops.pickTask(7, "A", 1)
        assertEquals(UiMessage("Task not found or not assigned to you", isError = true, alert = true).english(), message().english())
        server.takeRequest()
        assertEquals("/v2/tasks", server.takeRequest(5, TimeUnit.SECONDS)!!.path)
        eventually { repo.tasks.value.isEmpty() }
    }

    @Test
    fun cantFinishSendsTheReason() {
        var closed = false
        answer(200, pickTask(7, 1).replace("\"open\"", "\"blocked\""))
        ops.blockTask(7, "Not enough stock") { closed = true }
        assertEquals("Sent to the admin: Not enough stock", message().plain)
        val request = server.takeRequest()
        assertEquals("/v2/tasks/7/block", request.path)
        assertEquals("""{"reason":"Not enough stock"}""", request.body.readUtf8())
        assertTrue(closed)
    }

    @Test
    fun aCountTaskSendsTheScannedLocationAndShowsARefusalInline() {
        val plan = com.bakingholic.orderchecker.ops.StockPlan(
            "A01_001", 17, com.bakingholic.orderchecker.api.model.StockCreate.Mode.SET, "201", null, emptyList(), false, UiText.Raw("Count 17"),
        )
        var error: String? = "unset"
        answer(409, """{"detail":"Wrong location: A01_001 is at 203"}""")
        answer(200, """{"tasks":[],"order_tasks":[]}""")
        ops.countTask(7, plan) { error = it.en }
        val request = server.takeRequest()
        assertEquals("/v2/tasks/7/count", request.path)
        assertEquals("""{"qty":17,"sku":"A01_001","location":"201"}""", request.body.readUtf8())
        eventually { error != "unset" }
        assertEquals("Wrong location: A01_001 is at 203", error)
    }

    @Test
    fun aCodedRefusalIsShownInTheAppsWordsNotTheServers() {
        val plan = com.bakingholic.orderchecker.ops.StockPlan(
            "A01_001", 17, com.bakingholic.orderchecker.api.model.StockCreate.Mode.SET, "201", null, emptyList(), false, UiText.Raw("Count 17"),
        )
        var error: UiText? = null
        answer(409, """{"detail":"server words","code":"task_wrong_location","params":{"sku":"A01_001","location":"203"}}""")
        answer(200, """{"tasks":[],"order_tasks":[]}""")
        ops.countTask(7, plan) { error = it }
        eventually { error != null }
        assertEquals("Wrong location: A01_001 is at 203.", error.en)
        assertEquals("Lokasi salah: A01_001 ada di 203.", error.id)
    }

    @Test
    fun aCodedConflictAlertsInTheAppsWords() {
        line("A", 0)
        ops.unassign("261125A", "A", 2)
        message()
        server.takeRequest()
        answer(409, """{"detail":"server words","code":"order_completed"}""")
        ops.unassign("261125A", "A", 1)
        assertEquals(UiMessage("Order already completed.", isError = true, alert = true).english(), message().english())
    }

    @Test
    fun poolRowsOfV1AreIgnored() {
        repo.apply(
            WsEventType.PICK_ITEM_ENTRIES,
            Json.parseToJsonElement(
                """[{"id":1,"sku":"A","qty":2,"order_sn":null,"timestamp":"t","owner_user":"op","item_name":null},
                    {"id":2,"sku":"A","qty":3,"order_sn":"261125A","timestamp":"t","owner_user":"op","item_name":"Flour"}]""",
            ).jsonArray,
        )
        assertEquals(listOf(OrderPick("261125A", "A", "Flour", 3)), repo.picks.value)
    }

    // ---------------------------------------------------------------- scan queue (T12.2)

    /** Waits for the queue to settle (the calls run on OkHttp's threads). */
    private fun ScanQueue.settled(): List<Pair<String, QueueState>> {
        val until = System.currentTimeMillis() + 5_000
        while (waiting > 0) {
            check(System.currentTimeMillis() < until) { "queue still waiting: ${lines.value}" }
            Thread.sleep(10)
        }
        return lines.value.map { it.value to it.state }
    }

    private fun QueueState.english(): String? = when (this) {
        is QueueState.Failed -> reason.en
        is QueueState.Neutral -> reason.en
        else -> null
    }

    @Test
    fun twoOrderScansDuringASlowClaimBothReachTheServerInOrder() {
        server.enqueue(MockResponse().setResponseCode(200).setBody("{}").setBodyDelay(300, TimeUnit.MILLISECONDS))
        answer(200, "{}")
        ops.acquire("261125A")
        ops.acquire("261125B") // used to be dropped while the first was saving
        assertEquals(listOf("261125B", "261125A"), ops.orderQueue.lines.value.map { it.value })
        assertEquals(2, ops.pendingScans)

        assertTrue(ops.orderQueue.settled().isEmpty())
        assertEquals("/v2/orders/acquire?order_sn=261125A", server.takeRequest().path)
        assertEquals("/v2/orders/acquire?order_sn=261125B", server.takeRequest().path)
        assertEquals("261125B", ops.selectedOrder.value)
        assertTrue(ops.itemMode.value)
        assertTrue(messages.isEmpty())
    }

    @Test
    fun aClaimThatIsNotFoundRefreshesAndClaimsInsideTheQueue() {
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        answer(200, "[]")
        answer(200, "{}")
        ops.acquire("261125A")

        assertTrue(ops.orderQueue.settled().isEmpty())
        assertEquals("/v2/orders/acquire?order_sn=261125A", server.takeRequest().path)
        assertEquals("/v2/orders?refresh=true", server.takeRequest().path)
        assertEquals("/v2/orders/acquire?order_sn=261125A", server.takeRequest().path)
        assertEquals("261125A", ops.selectedOrder.value)
        assertTrue(messages.isEmpty()) // no blocking dialog, no alert
    }

    @Test
    fun aClaimStillNotFoundAfterTheRefreshIsRed() {
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        answer(200, "[]")
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        ops.acquire("261125A")

        val (line) = ops.orderQueue.settled()
        assertEquals("Order not found. Please check it.", line.second.english())
        assertNull(ops.selectedOrder.value)
    }

    @Test
    fun anOrderHeldByAnotherWorkerIsRedInTheAppsWords() {
        answer(409, """{"detail":"server words","code":"order_claimed_by_other","params":{"owner":"bob"}}""")
        ops.acquire("261125A")
        val (line) = ops.orderQueue.settled()
        assertTrue(line.second is QueueState.Failed)
        assertEquals("bob is working on this order.", line.second.english())
    }

    @Test
    fun aHeldOrderCanBeTakenOver() { // T12.4
        answer(409, """{"detail":"server words","code":"order_claimed_by_other","params":{"owner":"bob"}}""")
        ops.acquire("261125A")
        val (line) = ops.orderQueue.settled()
        assertEquals("bob", (line.second as QueueState.Failed).heldBy)
        server.takeRequest()

        answer(200, """{"order_sn":"261125A","owner_user":"op","previous_owner":"bob"}""")
        ops.takeOver("261125A")
        assertEquals("261125A is yours now.", message().plain)
        assertEquals("/v2/orders/261125A/takeover", server.takeRequest().path)
        assertTrue(ops.orderQueue.lines.value.isEmpty())
        assertEquals("261125A", ops.selectedOrder.value)
    }

    @Test
    fun aLabelWithOnlyATrackingNumberSelectsTheOrderTheServerClaimed() { // 2026-12-19
        answer(200, """{"message":"Order assigned successfully","order_sn":"579000000000000001"}""")
        ops.acquire("JX1234567890")

        assertTrue(ops.orderQueue.settled().isEmpty())
        assertEquals("/v2/orders/acquire?order_sn=JX1234567890", server.takeRequest().path)
        assertEquals("579000000000000001", ops.selectedOrder.value)
    }

    @Test
    fun aHeldOrderFoundByTrackingNumberIsTakenOverByItsOrderNumber() {
        answer(409, """{"detail":"server words","code":"order_claimed_by_other","params":{"owner":"bob","order_sn":"579000000000000001"}}""")
        ops.acquire("JX1234567890")
        val (line) = ops.orderQueue.settled()
        assertEquals("bob", (line.second as QueueState.Failed).heldBy)
        server.takeRequest()

        answer(200, """{"order_sn":"579000000000000001","owner_user":"op","previous_owner":"bob"}""")
        ops.takeOver("JX1234567890")
        assertEquals("579000000000000001 is yours now.", message().plain)
        assertEquals("/v2/orders/579000000000000001/takeover", server.takeRequest().path)
        assertTrue(ops.orderQueue.lines.value.isEmpty())
        assertEquals("579000000000000001", ops.selectedOrder.value)
    }

    @Test
    fun aRefusedTakeoverAlertsAndKeepsTheLine() {
        answer(409, """{"detail":"server words","code":"order_claimed_by_other","params":{"owner":"bob"}}""")
        ops.acquire("261125A")
        ops.orderQueue.settled()
        answer(409, """{"detail":"Order already completed","code":"order_completed"}""")
        ops.takeOver("261125A")
        assertEquals(UiMessage("Order already completed.", isError = true, alert = true).english(), message().english())
        assertEquals(1, ops.orderQueue.lines.value.size)
        assertNull(ops.selectedOrder.value)
    }

    @Test
    fun onlyAClaimHeldBySomeoneOffersATakeover() {
        answer(409, """{"detail":"Order already completed","code":"order_completed"}""")
        ops.acquire("261125A")
        val (line) = ops.orderQueue.settled()
        assertNull((line.second as QueueState.Failed).heldBy)
    }

    @Test
    fun aScanThatNamesNoOrderIsRedAfterTheServerSaidSo() { // any shape is sent since 2026-12-19
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        answer(200, "[]")
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        ops.acquire("SKU-1")
        val (line) = ops.orderQueue.settled()
        assertEquals("Order not found. Please check it.", line.second.english())
        assertEquals("/v2/orders/acquire?order_sn=SKU-1", server.takeRequest().path)
    }

    @Test
    fun outboundScansAreQueuedAndADuplicateIsNeutral() {
        server.enqueue(MockResponse().setResponseCode(200).setBody("{}").setBodyDelay(200, TimeUnit.MILLISECONDS))
        answer(409, """{"detail":"Duplicate scan detected","code":"duplicate_scan"}""")
        answer(500, """{"detail":"boom"}""")
        ops.outbound("LABEL1")
        ops.outbound(" LABEL2 ")
        ops.outbound("LABEL3")
        assertEquals(3, ops.pendingScans)

        val lines = ops.outboundQueue.settled()
        assertEquals(listOf("LABEL3", "LABEL2"), lines.map { it.first })
        assertEquals("LABEL2 already scanned", lines[1].second.english())
        assertTrue(lines[1].second is QueueState.Neutral)
        assertTrue(lines[0].second is QueueState.Failed)
        assertEquals(listOf("LABEL1", "LABEL2", "LABEL3"), List(3) { server.takeRequest().body.readUtf8().substringAfter("\"content\":\"").substringBefore("\"") })
    }

    @Test
    fun logoutForgetsTheQueues() {
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        answer(200, "[]")
        answer(404, """{"detail":"Order not found","code":"order_not_found"}""")
        ops.acquire("SKU-1")
        ops.orderQueue.settled()
        ops.clear()
        assertTrue(ops.orderQueue.lines.value.isEmpty())
        assertEquals(0, ops.pendingScans)
    }

    // ------------------------------------------------------------------ Finder tray (T13.4)

    private fun stockSnapshot(json: String) = repo.apply(WsEventType.STOCKS, Json.parseToJsonElement(json).jsonArray)

    private fun found(json: String) = answer(200, json)

    @Test
    fun aSingleSearchResultOpensItsTray() {
        found("""[{"sku":"SKU-0012","item_name":"Ceramic mug","location":"203"}]""")
        ops.find("mug")
        assertEquals(Tray.Item("SKU-0012", "Ceramic mug"), waitFor { ops.tray.value })
        assertEquals("/v2/items/find?query=mug", server.takeRequest(5, TimeUnit.SECONDS)!!.path)

        found("""[{"sku":"A","item_name":null,"location":null},{"sku":"B","item_name":null,"location":null}]""")
        ops.find("x")
        waitFor { ops.found.value?.takeIf { it.size == 2 } }
        assertNull(ops.tray.value) // several: the worker picks one
    }

    @Test
    fun aLocationOnRecordKeepsNotFoundQuiet() {
        stockSnapshot("""[{"id":1,"sku":"SKU-0012","stock":36,"location":"203"}]""")
        found("[]")
        ops.find("203")
        waitFor { ops.found.value }
        assertEquals("203", ops.lastQuery.value)
        assertNull(messages.poll(300, TimeUnit.MILLISECONDS))

        found("[]")
        ops.find("nothing")
        assertEquals("No items found.", message().plain)
    }

    @Test
    fun partsOfAnAssembledItemAPlainItemAndAFailure() {
        answer(200, """{"sku":"KIT","assembled":true,"parts":[{"sku":"FLOUR","item_name":"Flour","quantity":2}]}""")
        val kit = kotlinx.coroutines.runBlocking { ops.itemParts("KIT A/B") }
        assertEquals(PartsLookup.Parts(listOf(Triple("FLOUR", "Flour", 2))), kit)
        assertEquals("/v2/items/KIT%20A%2FB/parts", server.takeRequest(5, TimeUnit.SECONDS)!!.path)

        answer(200, """{"sku":"FLOUR","assembled":false,"parts":[]}""")
        assertEquals(PartsLookup.Plain, kotlinx.coroutines.runBlocking { ops.itemParts("FLOUR") })

        answer(503, """{"detail":"down"}""")
        assertTrue(kotlinx.coroutines.runBlocking { ops.itemParts("FLOUR") } is PartsLookup.Failed)
    }

    @Test
    fun logoutClosesTheTray() {
        ops.openTray(Tray.Location("203"))
        ops.clear()
        assertNull(ops.tray.value)
    }

    private fun <T> waitFor(read: () -> T?): T {
        repeat(100) {
            read()?.let { return it }
            Thread.sleep(50)
        }
        error("timed out")
    }

    // ------------------------------------------------------------------ map trial events (T13.8)

    @Test
    fun eventsArePostedAndAFailureIsIgnored() {
        answer(200, """{"recorded":true}""")
        ops.event("finder_tray_opened", "on_map" to true, "floor" to 2, "none" to null)
        val request = server.takeRequest(5, TimeUnit.SECONDS)!!
        assertEquals("/v2/events", request.path)
        assertEquals(
            Json.parseToJsonElement("""{"name":"finder_tray_opened","props":{"on_map":true,"floor":2,"none":null}}"""),
            Json.parseToJsonElement(request.body.readUtf8()),
        )
        answer(503, """{"detail":"down"}""")
        ops.event("bin_lookup") // nothing thrown, no message
        server.takeRequest(5, TimeUnit.SECONDS)
        assertNull(messages.poll(300, TimeUnit.MILLISECONDS))
    }

    @Test
    fun withoutALayoutStoreLocationsPassThrough() {
        assertEquals("203", ops.locations.value.displayLocation("203"))
        assertEquals(false, ops.mapEnabled.value)
        ops.refreshLayout() // no store: nothing happens
    }
}
