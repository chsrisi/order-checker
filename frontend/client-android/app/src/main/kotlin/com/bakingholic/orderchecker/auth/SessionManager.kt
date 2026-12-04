package com.bakingholic.orderchecker.auth

import com.bakingholic.orderchecker.api.model.LanguageUpdate
import com.bakingholic.orderchecker.api.model.RefreshTokenRequest
import com.bakingholic.orderchecker.api.model.Token
import com.bakingholic.orderchecker.api.model.UserAuth
import com.bakingholic.orderchecker.core.Language
import com.bakingholic.orderchecker.core.LanguageStore
import com.bakingholic.orderchecker.core.SessionChange
import com.bakingholic.orderchecker.core.languageAfter
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ApiException
import com.bakingholic.orderchecker.net.ApiRequest
import com.bakingholic.orderchecker.net.ApiResponse
import com.bakingholic.orderchecker.net.AppEvent
import com.bakingholic.orderchecker.net.NotLoggedInException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.Json

/**
 * Login, refresh and logout, plus authorized calls with the T6.11 rules: refresh early when the
 * access token is about to expire; on 401 one refresh (shared by every caller in flight) and one
 * retry; when that fails, log out locally and report [AppEvent.LoggedOut].
 *
 * It also keeps the language on screen (P-41): every session start ([login], [accept], and
 * [restore] at app start) shows the token's `lang` claim, a refresh keeps it, and every end goes
 * back to Indonesian (LQ16, LQ19). The view model exposes [language]; the activity recreates when it differs.
 */
class SessionManager(
    private val api: ApiClient,
    private val store: TokenStore,
    private val onEvent: (AppEvent) -> Unit = {},
    private val onLocalLogout: suspend () -> Unit = {},
    private val nowEpochSeconds: () -> Long = { System.currentTimeMillis() / 1000 },
    private val languages: LanguageStore = LanguageStore.inMemory(),
) {
    private val json = Json { ignoreUnknownKeys = true }
    private val refreshLock = Mutex()
    private val _user = MutableStateFlow<String?>(null)
    private val _language = MutableStateFlow(languages.language)

    /** Username of the current session, or null when logged out. */
    val user: StateFlow<String?> = _user

    /** The language to show (P-41); stored before it changes, so a recreate reads the new one. */
    val language: StateFlow<Language> = _language

    suspend fun restore(): Boolean {
        val tokens = store.load()
        if (tokens == null) {
            show(SessionChange.Ended) // "no session" at start: nobody's language (LQ16)
            return false
        }
        val claims = AccessClaims.parse(tokens.access)
        _user.value = claims.subject
        show(SessionChange.Restored(claims.language)) // an app restart is a session start (LQ19)
        return true
    }

    suspend fun login(username: String, password: String) {
        val body = json.encodeToString(UserAuth.serializer(), UserAuth(password = password, username = username))
        val response = api.send(ApiRequest("POST", "/v2/auth/login", jsonBody = body))
        if (!response.isSuccessful) throw ApiException(response.code, api.error(response.body))
        accept(json.decodeFromString(Token.serializer(), response.body))
    }

    /**
     * Saves the worker's own language on the server (`PUT /v2/me/language`) and shows it once
     * that succeeded. A failure throws and leaves the language as it was (P-42). Then a best-effort
     * refresh, so the stored token carries the new claim and the next app start keeps it.
     */
    suspend fun saveLanguage(language: Language) {
        val body = json.encodeToString(
            LanguageUpdate.serializer(),
            LanguageUpdate(if (language == Language.EN) LanguageUpdate.Language.EN else LanguageUpdate.Language.ID),
        )
        val response = authorized(ApiRequest("PUT", "/v2/me/language", jsonBody = body))
        if (!response.isSuccessful) throw ApiException(response.code, api.error(response.body))
        show(SessionChange.Saved(language))
        try {
            store.load()?.let { refreshAfter(it.access) }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            // Offline right after the save: the next refresh in this session catches up.
        }
    }

    private fun show(change: SessionChange) {
        val next = languageAfter(change, _language.value)
        if (next != languages.language) languages.language = next
        _language.value = next
    }

    /** Ends the session on the server (best effort) and always locally. */
    suspend fun logout() {
        store.load()?.let { endOnServer(it.refresh) }
        clearLocal(report = false)
    }

    /**
     * The device was revoked (T8.1): the server already ended this session, so only clear it
     * locally and report [AppEvent.DeviceRevoked] instead of [AppEvent.LoggedOut].
     */
    suspend fun endBecauseDeviceRevoked() {
        clearLocal(report = false)
        onEvent(AppEvent.DeviceRevoked)
    }

    /** Ends a session that was issued but is not wanted any more (best effort). */
    suspend fun giveBack(token: Token) = endOnServer(token.refreshToken)

    private suspend fun endOnServer(refresh: String) {
        runCatching {
            api.send(
                ApiRequest(
                    "POST",
                    "/v2/auth/logout",
                    jsonBody = json.encodeToString(RefreshTokenRequest.serializer(), RefreshTokenRequest(refresh)),
                ),
            )
        }
    }

    /** Current access token, refreshed first when it expires within a minute. */
    suspend fun accessToken(): String {
        val tokens = store.load() ?: throw NotLoggedInException()
        if (AccessClaims.parse(tokens.access).expiresWithin(60, nowEpochSeconds())) {
            return refreshAfter(tokens.access)
        }
        return tokens.access
    }

    /** The session id (`sid`) of the current access token. */
    suspend fun sessionId(): String? = store.load()?.let { AccessClaims.parse(it.access).sessionId }

    /** An authorized call with the 401 → refresh → retry-once rule. */
    suspend fun authorized(request: ApiRequest): ApiResponse {
        val token = accessToken()
        val first = api.send(request, token)
        if (first.code != 401) return first
        val fresh = refreshAfter(token)
        val second = api.send(request, fresh)
        if (second.code == 401) {
            clearLocal(report = true)
            throw NotLoggedInException()
        }
        return second
    }

    /**
     * Refresh unless another caller already replaced [stale]. One refresh at a time; callers
     * that waited reuse its result. A rejected refresh logs out; a network error propagates
     * (the session may still be fine).
     */
    suspend fun refreshAfter(stale: String): String =
        refreshLock.withLock {
            val current = store.load() ?: throw NotLoggedInException()
            if (current.access != stale) return current.access
            val response = api.send(
                ApiRequest(
                    "POST",
                    "/v2/auth/refresh",
                    jsonBody = json.encodeToString(RefreshTokenRequest.serializer(), RefreshTokenRequest(current.refresh)),
                ),
            )
            if (response.code in 400..499) {
                clearLocal(report = true)
                throw NotLoggedInException()
            }
            if (!response.isSuccessful) throw ApiException(response.code, api.error(response.body))
            val tokens = keep(json.decodeFromString(Token.serializer(), response.body))
            show(SessionChange.Refreshed) // never changes the language (LQ19)
            tokens.access
        }

    /**
     * Starts the local session with this token pair: a password login, an approved login request
     * or the admin's direct switch. The worker's language is shown before Home (P-41).
     */
    suspend fun accept(token: Token): Tokens {
        val tokens = keep(token)
        show(SessionChange.Started(AccessClaims.parse(tokens.access).language))
        return tokens
    }

    private suspend fun keep(token: Token): Tokens {
        val tokens = Tokens(token.accessToken, token.refreshToken)
        store.save(tokens)
        _user.value = AccessClaims.parse(tokens.access).subject
        return tokens
    }

    private suspend fun clearLocal(report: Boolean) {
        store.clear()
        _user.value = null
        show(SessionChange.Ended)
        onLocalLogout()
        if (report) onEvent(AppEvent.LoggedOut)
    }
}
