package com.bakingholic.orderchecker.auth

import com.bakingholic.orderchecker.api.model.Token
import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.core.Language
import com.bakingholic.orderchecker.core.LanguageStore
import com.bakingholic.orderchecker.net.AddressSelector
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ApiException
import com.bakingholic.orderchecker.net.ApiRequest
import com.bakingholic.orderchecker.net.AppEvent
import com.bakingholic.orderchecker.net.NotLoggedInException
import com.bakingholic.orderchecker.net.ServerProfile
import java.util.Base64
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test

/** A fake backend: one valid access token at a time; refresh rotates it. */
class SessionManagerTest {
    private lateinit var server: MockWebServer
    private val refreshes = AtomicInteger()
    private val events = mutableListOf<AppEvent>()

    @Volatile private var validAccess = jwt("alice", "sid-1", far())

    @Volatile private var refreshAllowed = true

    /** The `lang` claim (JSON) of tokens issued by a refresh. */
    @Volatile private var refreshLang: String? = null

    private val languageBodies = java.util.concurrent.CopyOnWriteArrayList<String>()

    @Volatile private var languageAnswer =
        MockResponse().setBody("""{"username":"alice","scope":"client","language":"en"}""")

    @Before
    fun setUp() {
        server = MockWebServer()
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = when (request.path) {
                "/v2/auth/login" -> tokens()
                "/v2/auth/refresh" -> {
                    refreshes.incrementAndGet()
                    Thread.sleep(100) // keep the refresh in flight while others queue up
                    if (refreshAllowed) {
                        validAccess = jwt("alice", "sid-1", far(), nonce = refreshes.get(), lang = refreshLang)
                        tokens()
                    } else {
                        MockResponse().setResponseCode(401).setBody("""{"detail":"Invalid refresh token"}""")
                    }
                }
                "/v2/auth/logout" -> MockResponse().setBody("""{"message":"ok"}""")
                "/v2/me/language" -> {
                    languageBodies += request.body.readUtf8()
                    languageAnswer
                }
                else ->
                    if (request.getHeader("Authorization") == "Bearer $validAccess") {
                        MockResponse().setBody("[]")
                    } else {
                        MockResponse().setResponseCode(401).setBody("""{"detail":"Invalid access token"}""")
                    }
            }
        }
        server.start()
    }

    @After
    fun tearDown() = server.shutdown()

    private fun tokens() = MockResponse().setBody("""{"access_token":"$validAccess","refresh_token":"r-${refreshes.get()}","token_type":"bearer"}""")

    private fun session(store: TokenStore = InMemoryTokenStore(), languages: LanguageStore = LanguageStore.inMemory()): SessionManager {
        val profile = ServerProfile(server.url("/").toString().trimEnd('/'))
        val api = ApiClient(OkHttpClient(), AppInfo(1, "2.0.0"), { profile }, AddressSelector(), { events += it })
        return SessionManager(api, store, onEvent = { events += it }, languages = languages)
    }

    // --- The language on screen (T10.8, P-41, P-42, LQ16, LQ19) ---

    @Test
    fun aPasswordLoginShowsTheWorkersLanguage() = runBlocking {
        validAccess = jwt("alice", "sid-1", far(), lang = "\"en\"")
        val languages = LanguageStore.inMemory()
        val s = session(languages = languages)
        s.login("alice", "pw")
        assertEquals(Language.EN, s.language.value)
        assertEquals(Language.EN, languages.language) // stored before Home, for the recreate
    }

    @Test
    fun aLoginWithoutTheClaimShowsIndonesian() = runBlocking {
        val languages = LanguageStore.inMemory(Language.EN) // the previous worker's
        val s = session(languages = languages)
        s.login("alice", "pw") // an older server: no lang claim
        assertEquals(Language.ID, s.language.value)
        assertEquals(Language.ID, languages.language)
    }

    @Test
    fun anAcceptedTokenPairShowsItsLanguage() = runBlocking {
        // The approved login request and the admin's direct switch both start here.
        val s = session(languages = LanguageStore.inMemory(Language.ID))
        s.accept(Token(accessToken = jwt("eko", "sid-2", far(), lang = "\"en\""), refreshToken = "r"))
        assertEquals(Language.EN, s.language.value)
        s.accept(Token(accessToken = jwt("budi", "sid-3", far(), lang = "\"id\""), refreshToken = "r"))
        assertEquals(Language.ID, s.language.value)
    }

    @Test
    fun aRefreshNeverChangesTheLanguage() = runBlocking {
        // On screen: English. The refreshed token says Indonesian (changed in the console).
        val store = InMemoryTokenStore(Tokens(jwt("alice", "sid-1", far(), nonce = -1, lang = "\"en\""), "r-old"))
        val languages = LanguageStore.inMemory(Language.EN)
        val s = session(store, languages)
        assertEquals(200, s.authorized(ApiRequest("GET", "/v2/shopee/orders")).code)
        assertEquals(1, refreshes.get())
        assertEquals(Language.EN, s.language.value)
        assertEquals(Language.EN, languages.language)
    }

    @Test
    fun anAppRestartShowsTheStoredTokensLanguage() = runBlocking {
        // On screen: English. The console changed it to Indonesian and a refresh brought that in.
        val store = InMemoryTokenStore(Tokens(jwt("alice", "sid-1", far(), lang = "\"id\""), "r"))
        val languages = LanguageStore.inMemory(Language.EN)
        val s = session(store, languages)
        assertTrue(s.restore())
        assertEquals(Language.ID, s.language.value) // an app restart is a session start (LQ19)
        assertEquals(Language.ID, languages.language)
    }

    @Test
    fun noSessionAtStartIsIndonesian() = runBlocking {
        val languages = LanguageStore.inMemory(Language.EN)
        val s = session(languages = languages)
        assertEquals(false, s.restore())
        assertEquals(Language.ID, s.language.value)
        assertEquals(Language.ID, languages.language)
    }

    @Test
    fun logoutRevokedAndEndedSessionsGoBackToIndonesian() = runBlocking {
        validAccess = jwt("alice", "sid-1", far(), lang = "\"en\"")
        val languages = LanguageStore.inMemory()
        val s = session(languages = languages)

        s.login("alice", "pw")
        s.logout()
        assertEquals(Language.ID, s.language.value)
        assertEquals(Language.ID, languages.language)

        s.login("alice", "pw")
        s.endBecauseDeviceRevoked()
        assertEquals(Language.ID, s.language.value)

        s.login("alice", "pw")
        refreshAllowed = false
        validAccess = "something else" // the next call is a 401 and the refresh is rejected
        runCatching { s.authorized(ApiRequest("GET", "/v2/shopee/orders")) }
        assertTrue(AppEvent.LoggedOut in events)
        assertEquals(Language.ID, s.language.value)
    }

    @Test
    fun aSavedLanguageIsShownOnlyAfterTheServerTookIt() = runBlocking {
        val store = InMemoryTokenStore(Tokens(validAccess, "r"))
        val languages = LanguageStore.inMemory(Language.ID)
        val s = session(store, languages)
        refreshLang = "\"en\""
        s.saveLanguage(Language.EN)
        assertEquals("""{"language":"en"}""", languageBodies.single())
        assertEquals(Language.EN, s.language.value)
        assertEquals(Language.EN, languages.language)

        // The stored token now carries the new claim, so an app restart keeps English.
        assertEquals(1, refreshes.get())
        assertEquals(Language.EN, AccessClaims.parse(store.load()!!.access).language)
        val restarted = session(store, LanguageStore.inMemory(Language.EN))
        assertTrue(restarted.restore())
        assertEquals(Language.EN, restarted.language.value)
    }

    @Test
    fun aSaveStillCountsWhenTheRefreshAfterItFails() = runBlocking {
        val store = InMemoryTokenStore(Tokens(validAccess, "r"))
        val languages = LanguageStore.inMemory(Language.ID)
        val s = session(store, languages)
        assertTrue(s.restore())
        server.dispatcher.let { real ->
            server.dispatcher = object : Dispatcher() {
                override fun dispatch(request: RecordedRequest): MockResponse =
                    if (request.path == "/v2/auth/refresh") MockResponse().setResponseCode(503) else real.dispatch(request)
            }
        }
        s.saveLanguage(Language.EN) // no exception
        assertEquals(Language.EN, s.language.value)
        assertEquals("alice", s.user.value) // still logged in
    }

    @Test
    fun aFailedSaveKeepsTheLanguage() = runBlocking {
        val store = InMemoryTokenStore(Tokens(validAccess, "r"))
        val languages = LanguageStore.inMemory(Language.ID)
        val s = session(store, languages)
        languageAnswer = MockResponse().setResponseCode(500).setBody("""{"detail":"Internal error"}""")
        try {
            s.saveLanguage(Language.EN)
            fail("expected the error")
        } catch (e: ApiException) {
            assertEquals(500, e.code)
        }
        assertEquals(Language.ID, s.language.value)
        assertEquals(Language.ID, languages.language)

        server.shutdown() // offline
        assertTrue(runCatching { s.saveLanguage(Language.EN) }.isFailure)
        assertEquals(Language.ID, s.language.value)
        assertEquals(Language.ID, languages.language)
    }

    @Test
    fun loginStoresTokensAndUser() = runBlocking {
        val s = session()
        s.login("alice", "pw")
        assertEquals("alice", s.user.value)
        assertEquals("sid-1", s.sessionId())
    }

    @Test
    fun concurrent401sShareOneRefreshAndAllSucceed() = runBlocking {
        val store = InMemoryTokenStore(Tokens(jwt("alice", "sid-1", far(), nonce = -1), "r-old"))
        val s = session(store)
        val results = withContext(Dispatchers.IO) {
            (1..8).map { async { s.authorized(ApiRequest("GET", "/v2/shopee/orders")).code } }.awaitAll()
        }
        assertEquals(List(8) { 200 }, results)
        assertEquals(1, refreshes.get())
    }

    @Test
    fun rejectedRefreshLogsOutAndReports() = runBlocking {
        refreshAllowed = false
        val store = InMemoryTokenStore(Tokens(jwt("alice", "sid-1", far(), nonce = -1), "r-old"))
        val s = session(store)
        try {
            s.authorized(ApiRequest("GET", "/v2/shopee/orders"))
            fail("expected logout")
        } catch (e: NotLoggedInException) {
            assertNull(store.load())
        }
        assertTrue(AppEvent.LoggedOut in events)
        assertNull(s.user.value)
    }

    @Test
    fun accessTokenAboutToExpireIsRefreshedBeforeTheCall() = runBlocking {
        val store = InMemoryTokenStore(Tokens(jwt("alice", "sid-1", System.currentTimeMillis() / 1000 + 10), "r-old"))
        val s = session(store)
        assertEquals(200, s.authorized(ApiRequest("GET", "/v2/shopee/orders")).code)
        assertEquals(1, refreshes.get())
        assertEquals(1, server.requestCount - 1) // the refresh, then one call without a 401
    }

    @Test
    fun logoutClearsLocallyEvenWhenTheServerIsDown() = runBlocking {
        val store = InMemoryTokenStore(Tokens(validAccess, "r"))
        val s = session(store)
        server.shutdown()
        s.logout()
        assertNull(store.load())
        Unit
    }

    companion object {
        fun far() = System.currentTimeMillis() / 1000 + 3600

        /** [lang] is the claim's JSON value as written (`"\"en\""`, `"42"`); null leaves it out. */
        fun jwt(sub: String, sid: String, exp: Long, nonce: Int = 0, lang: String? = null): String {
            val enc = Base64.getUrlEncoder().withoutPadding()
            val header = enc.encodeToString("""{"alg":"none"}""".toByteArray())
            val langClaim = lang?.let { ""","lang":$it""" }.orEmpty()
            val payload = enc.encodeToString("""{"sub":"$sub","sid":"$sid","exp":$exp,"n":$nonce$langClaim}""".toByteArray())
            return "$header.$payload.sig"
        }
    }
}
