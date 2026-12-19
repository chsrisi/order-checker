package com.bakingholic.orderchecker.device

import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.net.AddressSelector
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

/** Settings pushed from the console (T8.5, P-73–P-76). */
class DeviceConfigSyncTest {
    private lateinit var server: MockWebServer
    private val tokens = InMemoryUpdateTokenStore("tok-1")
    private val versions = InMemoryConfigVersionStore()
    private var probeAnswers = true
    private val probed = mutableListOf<ServerProfile>()

    private class FakeTarget(var current: ServerProfile) : ConfigTarget {
        var suffix: ScanSuffix? = null
        var input: ScanInputKind? = null
        var map: Boolean? = null
        var saves = 0

        override suspend fun profile() = current

        override suspend fun saveProfile(profile: ServerProfile) {
            current = profile
            saves++
        }

        override suspend fun setScanSuffix(suffix: ScanSuffix) {
            this.suffix = suffix
        }

        override suspend fun setScanInput(input: ScanInputKind) {
            this.input = input
        }

        override suspend fun setMapOnDevice(on: Boolean) {
            map = on
        }
    }

    private lateinit var target: FakeTarget

    @Before
    fun setUp() {
        server = MockWebServer().apply { start() }
        target = FakeTarget(ServerProfile(base(), accessClientId = "typed-id", accessClientSecret = "typed-secret"))
    }

    @After
    fun tearDown() = server.shutdown()

    private fun base() = server.url("/").toString().trimEnd('/')

    private fun sync(): DeviceConfigSync {
        val api = ApiClient(OkHttpClient(), AppInfo(8, "2.4.0"), { target.current }, AddressSelector())
        return DeviceConfigSync(api, tokens, versions, target) { probed += it; probeAnswers }
    }

    private fun config(body: String, version: String = "v1") =
        MockResponse().setBody("""{"version":"$version","label":null,$body}""".replace(",}", "}"))

    private val nothing = """"server_profile":null,"scan_input":null,"scan_suffix":null"""

    @Test
    fun theTokenGoesInTheHeader() = runBlocking {
        server.enqueue(config(nothing))
        sync().sync()
        assertEquals("tok-1", server.takeRequest().getHeader("X-Device-Token"))
        Unit
    }

    @Test
    fun scanKeysAreApplied() = runBlocking {
        server.enqueue(config(""""server_profile":null,"scan_input":"wedge","scan_suffix":"tab""""))
        assertEquals(ConfigOutcome.Applied, sync().sync())
        assertEquals(ScanSuffix.TAB, target.suffix)
        assertEquals(ScanInputKind.WEDGE, target.input)
        assertEquals("v1", versions.load())
    }

    @Test
    fun theMapSwitchIsAppliedOffAsWellAsOn() = runBlocking {
        server.enqueue(config("$nothing,\"warehouse_map\":false"))
        sync().sync()
        assertEquals(false, target.map)
        server.enqueue(config("$nothing,\"warehouse_map\":true", version = "v2"))
        sync().sync()
        assertEquals(true, target.map)
    }

    @Test
    fun unsetKeysKeepTheDevicesOwnValues() = runBlocking {
        val before = target.current
        server.enqueue(config(nothing))
        assertEquals(ConfigOutcome.Applied, sync().sync())
        assertNull(target.suffix)
        assertNull(target.input)
        assertNull(target.map) // an older server has no map key at all
        assertEquals(before, target.current)
        assertEquals(0, target.saves)
    }

    @Test
    fun aProfileThatAnswersIsAppliedKeepingTheTypedServiceTokenWhenTheServerHasNone() = runBlocking {
        server.enqueue(
            config(""""server_profile":{"primary":"https://api.example.com","fallback":"http://192.168.1.50:8000","access_client_id":null,"access_client_secret":null},"scan_input":null,"scan_suffix":null"""),
        )
        assertEquals(ConfigOutcome.Applied, sync().sync())
        assertEquals("https://api.example.com", target.current.primary)
        assertEquals("http://192.168.1.50:8000", target.current.fallback)
        assertEquals("typed-id", target.current.accessClientId)
        assertEquals("typed-secret", target.current.accessClientSecret)
        assertEquals("https://api.example.com", probed.single().primary)
    }

    @Test
    fun theServersServiceTokenReplacesTheTypedOne() = runBlocking {
        server.enqueue(
            config(""""server_profile":{"primary":"https://api.example.com","fallback":null,"access_client_id":"cf-id","access_client_secret":"cf-secret"},"scan_input":null,"scan_suffix":null"""),
        )
        sync().sync()
        assertEquals("cf-id", target.current.accessClientId)
        assertEquals("cf-secret", target.current.accessClientSecret)
    }

    @Test
    fun aProfileThatDoesNotAnswerIsKeptOutButTheRestApplies() = runBlocking {
        probeAnswers = false
        val before = target.current
        server.enqueue(
            config(""""server_profile":{"primary":"https://dead.example.com","fallback":null},"scan_input":null,"scan_suffix":"tab""""),
        )
        assertEquals(ConfigOutcome.ProfileUnreachable, sync().sync())
        assertEquals(before, target.current)
        assertEquals(ScanSuffix.TAB, target.suffix)
        assertEquals("v1", versions.load()) // not probed again on every poll
    }

    @Test
    fun theSameProfileIsNotProbedOrSavedAgain() = runBlocking {
        server.enqueue(config(""""server_profile":{"primary":"${base()}","fallback":null},"scan_input":null,"scan_suffix":null"""))
        target.current = ServerProfile(base())
        sync().sync()
        assertEquals(0, target.saves)
        assertEquals(emptyList<ServerProfile>(), probed)
    }

    @Test
    fun withoutATokenNothingIsFetched() = runBlocking {
        tokens.clear()
        assertEquals(ConfigOutcome.NoToken, sync().sync())
        assertEquals(0, server.requestCount)
    }

    @Test
    fun a401ClearsTheTokenSoTheNextPollAsksForOne() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"x","code":"device_token_required"}"""))
        assertEquals(ConfigOutcome.NoToken, sync().sync())
        assertNull(tokens.load())
    }

    @Test
    fun cameraInputIsApplied() = runBlocking {
        server.enqueue(config(""""server_profile":null,"scan_input":"camera","scan_suffix":null"""))
        assertEquals(ConfigOutcome.Applied, sync().sync())
        assertEquals(ScanInputKind.CAMERA, target.input)
    }

    @Test
    fun anUnknownValueFromANewerServerReadsAsNotPushed() = runBlocking {
        // How 3.1.x reads `camera` (coerceInputValues), and how this app reads a later value.
        server.enqueue(config(""""server_profile":null,"scan_input":"bluetooth","scan_suffix":"tab""""))
        assertEquals(ConfigOutcome.Applied, sync().sync())
        assertNull(target.input)
        assertEquals(ScanSuffix.TAB, target.suffix)
    }

    @Test
    fun aKnownVersionIsNotFetchedAgain() = runBlocking {
        versions.save("v1")
        val s = sync()
        s.onVersion("v1")
        s.onVersion(null)
        assertEquals(0, server.requestCount)
        server.enqueue(config(nothing, version = "v2"))
        s.onVersion("v2")
        assertEquals(1, server.requestCount)
        assertEquals("v2", versions.load())
    }

    @Test
    fun aServerErrorKeepsTheOldVersion() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(500))
        assertEquals(ConfigOutcome.Failed("HTTP 500"), sync().sync())
        assertNull(versions.load())
    }
}
