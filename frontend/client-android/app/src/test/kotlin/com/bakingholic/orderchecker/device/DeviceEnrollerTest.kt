package com.bakingholic.orderchecker.device

import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.net.ServerProfile
import java.security.Signature
import java.util.Base64
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** QR enrollment (T8.3, P-78). */
class DeviceEnrollerTest {
    private lateinit var server: MockWebServer
    private val keys = SoftwareDeviceKeys()
    private val events = mutableListOf<String>()

    private inner class Targets(var current: ServerProfile) : EnrollTargets {
        var token: String? = null
        var record: RegistrationRecord? = null

        override suspend fun profile() = current

        override suspend fun saveProfile(profile: ServerProfile) {
            current = profile
            events += "profile ${profile.primary}"
        }

        override suspend fun saveToken(token: String) {
            this.token = token
            events += "token"
        }

        override suspend fun saveRegistration(record: RegistrationRecord) {
            this.record = record
            events += "registration"
        }

        override suspend fun applyConfig() {
            events += "config"
        }
    }

    @Before
    fun setUp() {
        server = MockWebServer().apply { start() }
    }

    @After
    fun tearDown() = server.shutdown()

    private fun base() = server.url("/").toString().trimEnd('/')

    private fun enroller(targets: Targets) =
        DeviceEnroller(OkHttpClient(), AppInfo(9, "2.5.0"), keys, "Newland MT67", "11", targets)

    private fun ok(profile: String = "null") = MockResponse().setBody(
        """{"device":{"id":"dev-9","status":"active","enrolled_at":"2026-12-05T10:00:00Z"},"device_token":"tok-9",""" +
            """"config":{"version":"v1","label":null,"server_profile":$profile,"scan_input":null,"scan_suffix":null}}""",
    )

    // --- parsing ---

    @Test
    fun parsesTheQrTextWithAnAddressThatHasAPort() {
        assertEquals(EnrollTarget("http://192.168.1.50:8000", "ABCD1234"), parseEnrollInput("oc-enroll:1:http://192.168.1.50:8000:ABCD1234"))
        assertEquals(EnrollTarget("https://api.example.com", "ABCD1234"), parseEnrollInput(" oc-enroll:1:https://api.example.com/:ABCD1234\n"))
    }

    @Test
    fun aTypedCodeHasNoAddress() {
        assertEquals(EnrollTarget(null, "abcd-1234"), parseEnrollInput("abcd-1234"))
    }

    @Test
    fun otherScansAreRefused() {
        assertNull(parseEnrollInput("SPXID0123456789012345")) // too long for a code
        assertNull(parseEnrollInput("oc-enroll:1:ftp://x:ABCD1234"))
        assertNull(parseEnrollInput("oc-enroll:2:http://x:ABCD1234"))
        assertNull(parseEnrollInput("https://example.com/order?id=1"))
        assertNull(parseEnrollInput(""))
    }

    // --- enrolling ---

    @Test
    fun theQrAddressIsUsedAndBecomesTheServerWithoutAPushedProfile() = runBlocking {
        server.enqueue(ok())
        val targets = Targets(ServerProfile("http://old.example:8000"))
        val result = enroller(targets).enroll("oc-enroll:1:${base()}:ABCD1234")
        assertEquals(EnrollResult.Enrolled("dev-9"), result)
        assertEquals("tok-9", targets.token)
        assertEquals(RegistrationRecord("dev-9", "active", ""), targets.record)
        assertEquals(listOf("token", "registration", "profile ${base()}", "config"), events)
        val sent = Json.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        val ok = Signature.getInstance("SHA256withECDSA").run {
            initVerify(keys.pair.public)
            update("oc-device:enroll:ABCD1234".toByteArray())
            verify(Base64.getDecoder().decode(sent["signature"]!!.jsonPrimitive.content))
        }
        assertTrue(ok)
        assertEquals("ABCD1234", sent["code"]!!.jsonPrimitive.content)
    }

    @Test
    fun aPushedProfileWinsOverTheQrAddress() = runBlocking {
        server.enqueue(ok("""{"primary":"https://api.example.com","fallback":null}"""))
        val targets = Targets(ServerProfile("http://old.example:8000"))
        enroller(targets).enroll("oc-enroll:1:${base()}:ABCD1234")
        assertEquals(listOf("token", "registration", "config"), events) // config sync applies the profile
    }

    @Test
    fun aTypedCodeGoesToTheCurrentServer() = runBlocking {
        server.enqueue(ok())
        val targets = Targets(ServerProfile(base()))
        assertEquals(EnrollResult.Enrolled("dev-9"), enroller(targets).enroll("abcd-1234"))
        assertEquals(1, server.requestCount)
        assertEquals(listOf("token", "registration", "config"), events)
    }

    @Test
    fun errorsAreExplained() = runBlocking {
        val targets = Targets(ServerProfile(base()))
        server.enqueue(MockResponse().setResponseCode(404).setBody("""{"detail":"x","code":"enrollment_code_invalid"}"""))
        assertEquals(EnrollResult.Failed(UiText.res(R.string.enroll_code_invalid)), enroller(targets).enroll("ABCD1234"))
        server.enqueue(MockResponse().setResponseCode(403).setBody("""{"detail":"Device revoked","code":"device_revoked"}"""))
        assertEquals(EnrollResult.Failed(UiText.res(R.string.enroll_revoked)), enroller(targets).enroll("ABCD1234"))
        assertEquals(EnrollResult.Failed(UiText.res(R.string.enroll_not_a_code)), enroller(targets).enroll("not a code!"))
        assertNull(targets.token)
        assertEquals(emptyList<String>(), events)
    }

    @Test
    fun anUnreachableServerIsSaid() = runBlocking {
        val dead = base()
        server.shutdown()
        val result = enroller(Targets(ServerProfile(dead))).enroll("ABCD1234")
        assertEquals(EnrollResult.Failed(UiText.res(R.string.enroll_unreachable, dead)), result)
    }

    @Test
    fun theCameraTakesOnlyTheConsolesQr() {
        // T23.5, P-325: a shipping label or a bare code read by the camera is refused.
        assertTrue(isEnrollQr("oc-enroll:1:https://api.example.com:ABCD1234"))
        assertTrue(!isEnrollQr("ABCD1234"))
        assertTrue(!isEnrollQr("SPXID0123456789"))
        assertTrue(!isEnrollQr("oc-enroll:1:ftp://x:ABCD1234"))
    }
}
