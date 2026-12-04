package com.bakingholic.orderchecker.device

import com.bakingholic.orderchecker.api.model.ClientReleaseResponse
import com.bakingholic.orderchecker.api.model.DeviceCommand
import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.net.AddressSelector
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.updater.UpdateDecision
import java.security.Signature
import java.util.Base64
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** Commands from the console (T8.4b, P-77). */
class DeviceCommandRunnerTest {
    private lateinit var server: MockWebServer
    private val keys = SoftwareDeviceKeys()
    private val registrations = MemoryRegistrationStore().apply { record = RegistrationRecord("dev-1", "active", "sid") }
    private val events = mutableListOf<String>()
    private var decision: UpdateDecision? = UpdateDecision.UpToDate
    private var configOutcome: ConfigOutcome = ConfigOutcome.Applied
    private var busyChecks = 0

    private val updates = object : UpdateControl {
        override suspend fun checkNow(): UpdateDecision? {
            events += "check"
            return decision
        }

        override suspend fun update() {
            events += "update after ${server.requestCount} ack(s)"
        }
    }

    @Before
    fun setUp() {
        server = MockWebServer().apply { start() }
        repeat(5) { server.enqueue(MockResponse().setBody("""{"acknowledged":true}""")) }
    }

    @After
    fun tearDown() = server.shutdown()

    private fun runner(busyFor: Int = 0): DeviceCommandRunner {
        val profile = ServerProfile(server.url("/").toString().trimEnd('/'))
        val api = ApiClient(OkHttpClient(), AppInfo(8, "2.4.0"), { profile }, AddressSelector())
        return DeviceCommandRunner(
            api,
            keys,
            registrations,
            updates,
            config = { events += "config"; configOutcome },
            idlePollMillis = 1,
        ).apply {
            busy = { (busyChecks++ < busyFor).also { if (it) events += "busy" } }
        }
    }

    private fun cmd(kind: DeviceCommand.Kind, id: String = "c1") = DeviceCommand(id = id, kind = kind)

    private fun ackBody(): JsonObject {
        val body = Json.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        events += "ack"
        return body
    }

    private fun JsonObject.str(key: String) = this[key]?.jsonPrimitive?.content

    @Test
    fun refreshConfigFetchesAndAcksDone() = runBlocking {
        runner().run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG)))
        val ack = ackBody()
        assertEquals(listOf("config", "ack"), events)
        assertEquals("done", ack.str("result"))
        assertEquals("c1", ack.str("command_id"))
    }

    @Test
    fun anUnreachableProfileIsReportedAsFailed() = runBlocking {
        configOutcome = ConfigOutcome.ProfileUnreachable
        runner().run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG)))
        val ack = ackBody()
        assertEquals("failed", ack.str("result"))
        assertEquals("profile_unreachable", ack.str("detail"))
    }

    @Test
    fun updateNowWithNothingNewerAcksUpToDate() = runBlocking {
        runner().run(listOf(cmd(DeviceCommand.Kind.UPDATE_NOW)))
        assertEquals("up_to_date", ackBody().str("detail"))
        assertEquals(listOf("check", "ack"), events)
    }

    @Test
    fun updateNowWaitsForScansThenAcksBeforeInstalling() = runBlocking {
        decision = UpdateDecision.Optional(release(9))
        runner(busyFor = 2).run(listOf(cmd(DeviceCommand.Kind.UPDATE_NOW)))
        val ack = ackBody()
        assertEquals("installing 9", ack.str("detail"))
        // waited while busy, acked, and only then started the install (it replaces the process)
        assertEquals(listOf("check", "busy", "busy", "update after 1 ack(s)", "ack"), events)
        assertEquals(1, server.requestCount)
    }

    @Test
    fun aFailedCheckIsReported() = runBlocking {
        decision = null
        runner().run(listOf(cmd(DeviceCommand.Kind.UPDATE_NOW)))
        assertEquals("update_check_failed", ackBody().str("detail"))
    }

    @Test
    fun theSameCommandRunsOnce() = runBlocking {
        val r = runner()
        r.run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG)))
        r.run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG)))
        r.run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG, id = "c2")))
        assertEquals(2, events.count { it == "config" })
        assertEquals(2, server.requestCount)
    }

    @Test
    fun theAckIsSignedWithTheDeviceKey() = runBlocking {
        runner().run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG)))
        val ack = ackBody()
        val message = "oc-device:ack:dev-1:c1:${ack.str("nonce")}"
        val ok = Signature.getInstance("SHA256withECDSA").run {
            initVerify(keys.pair.public)
            update(message.toByteArray())
            verify(Base64.getDecoder().decode(ack.str("signature")))
        }
        assertTrue(ok)
        assertEquals("dev-1", ack.str("device_id"))
    }

    @Test
    fun anUnregisteredDeviceSendsNoAck() = runBlocking {
        registrations.record = null
        runner().run(listOf(cmd(DeviceCommand.Kind.REFRESH_CONFIG)))
        assertEquals(0, server.requestCount)
    }

    private fun release(code: Int) = ClientReleaseResponse(
        versionCode = code,
        versionName = "2.$code.0",
        apkUrl = "/v2/client/apk/$code",
        sha256 = "00",
    )
}
