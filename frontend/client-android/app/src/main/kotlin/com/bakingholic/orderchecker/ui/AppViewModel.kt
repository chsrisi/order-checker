package com.bakingholic.orderchecker.ui

import com.bakingholic.orderchecker.device.EnrollResult
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.core.Language
import com.bakingholic.orderchecker.api.model.MetaResponse
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.bakingholic.orderchecker.AppGraph
import com.bakingholic.orderchecker.auth.LoginRequestResult
import com.bakingholic.orderchecker.auth.LoginWait
import com.bakingholic.orderchecker.device.DeviceState
import com.bakingholic.orderchecker.device.DeviceStatus
import com.bakingholic.orderchecker.net.ApiException
import com.bakingholic.orderchecker.net.AppEvent
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.net.ServerUnreachableException
import com.bakingholic.orderchecker.net.UpgradeRequiredException
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.ui.ops.OpsController
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

private val DEVICE_REVOKED = UiText.res(R.string.login_device_revoked)

sealed interface Screen {
    data object Starting : Screen

    data class Login(
        val busy: Boolean = false,
        val error: UiText? = null,
        val waiting: LoginWait? = null,
        /** A line under the error, not an error itself (the logout reason, W8). */
        val notice: UiText? = null,
        /** The admin chose this worker: open the password step for them (T8.7). */
        val preselect: String? = null,
    ) : Screen

    data object Home : Screen

    data class UpdateRequired(val minSupportedVersionCode: Int?) : Screen
}

/** The login screen polls for a worker switch only while idle and in the foreground (W5). */
fun pollsDeviceState(screen: Screen, foreground: Boolean): Boolean =
    foreground && screen is Screen.Login && !screen.busy && screen.waiting == null

/** The login screen after a state poll that did not log in (T8.7). */
fun loginAfter(login: Screen.Login, state: DeviceState): Screen.Login = when (state) {
    is DeviceState.Preselect -> login.copy(
        error = null, // "Session ended" is answered by the admin's choice
        preselect = state.username,
        notice = UiText.join(state.logoutReason, UiText.res(R.string.login_admin_chose, state.username)),
    )
    is DeviceState.Idle -> login.copy(notice = state.logoutReason)
    DeviceState.Revoked -> login.copy(error = DEVICE_REVOKED, notice = null)
    DeviceState.ClockOff -> login.copy(notice = UiText.res(R.string.login_clock_off))
    is DeviceState.LoggedIn -> login
}

/**
 * Device info offers the language only when the server stores it per worker (P-43); an older
 * server, or no `/v2/meta` yet, hides it and the app stays as it is.
 */
fun offersLanguageChoice(meta: MetaResponse?): Boolean = meta?.features?.get("worker_language") == true

/** The map shows when the server's `warehouse_map` feature and this device's switch are on (P-91). */
fun mapShown(meta: MetaResponse?, onDevice: Boolean): Boolean = onDevice && meta?.features?.get("warehouse_map") == true

/** Why the worker's language was not saved (P-42: the language on screen stays). */
fun languageSaveError(e: Throwable): UiText = UiText.join(
    UiText.res(R.string.language_not_saved),
    when (e) {
        is ServerUnreachableException -> UiText.res(R.string.err_offline)
        is UpgradeRequiredException -> null // the update screen takes over (AppEvent.UpgradeRequired)
        is ApiException -> e.error.text() ?: e.detail?.let { UiText.Raw(it) } ?: UiText.res(R.string.request_failed_code, e.code)
        else -> e.message?.let { UiText.Raw(it) }
    },
)

class AppViewModel(val graph: AppGraph) : ViewModel() {
    private val _screen = MutableStateFlow<Screen>(Screen.Starting)
    val screen: StateFlow<Screen> = _screen
    private val _settingsOpen = MutableStateFlow(false)
    val settingsOpen: StateFlow<Boolean> = _settingsOpen
    private val _onFallback = MutableStateFlow(false)
    val onFallback: StateFlow<Boolean> = _onFallback

    val user = graph.session.user

    /** The language to show (P-41); MainActivity recreates when it differs from its own. */
    val language: StateFlow<Language> = graph.session.language
    val wsState = graph.ws.state
    val connectionBanner: StateFlow<Boolean> =
        connectionBannerVisible(graph.ws.state, screen.map { it is Screen.Home })
            .stateIn(viewModelScope, SharingStarted.Eagerly, false)
    val meta = graph.meta.meta
    val languageChoice: StateFlow<Boolean> =
        meta.map(::offersLanguageChoice).stateIn(viewModelScope, SharingStarted.Eagerly, false)
    val updateState = graph.updates.state
    val deviceStatus = graph.device.status
    val scanSuffix: StateFlow<ScanSuffix> =
        graph.scanPrefs.suffix.stateIn(viewModelScope, SharingStarted.Eagerly, ScanSuffix.ENTER)
    val scanInput: StateFlow<ScanInputKind> =
        graph.scanPrefs.input.stateIn(viewModelScope, SharingStarted.Eagerly, ScanInputKind.WEDGE)
    val cameraBeep: StateFlow<Boolean> =
        graph.scanPrefs.cameraBeep.stateIn(viewModelScope, SharingStarted.Eagerly, true)
    val knownWorkers: StateFlow<List<String>> =
        graph.knownWorkers.names.stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())
    private val foreground = MutableStateFlow(false)
    private val _homeNotice = MutableStateFlow<UiText?>(null)

    /** Shown once on the home screen ("Logged in by the admin as …"). */
    val homeNotice: StateFlow<UiText?> = _homeNotice
    private var registration: Job? = null
    private var loginRequest: Job? = null
    val mapOnDevice: StateFlow<Boolean> =
        graph.scanPrefs.mapOnDevice.stateIn(viewModelScope, SharingStarted.Eagerly, true)
    val ops = OpsController(
        graph.ops,
        viewModelScope,
        graph.meta.meta.map { it?.stockLocationMode }.stateIn(viewModelScope, SharingStarted.Eagerly, null),
        layouts = graph.layouts,
        mapEnabled = combine(graph.meta.meta, mapOnDevice) { meta, device -> mapShown(meta, device) }
            .stateIn(viewModelScope, SharingStarted.Eagerly, false),
    )

    fun setMapOnDevice(on: Boolean) {
        viewModelScope.launch { graph.scanPrefs.setMapOnDevice(on) }
    }

    init {
        // T8.4b: an `update_now` from the console waits until no scan is queued or sending.
        graph.commandRunner.busy = { ops.pendingScans > 0 }
        viewModelScope.launch {
            graph.events.collect { event ->
                when (event) {
                    is AppEvent.LoggedOut -> {
                        ops.selectOrder(null)
                        // A socket close or 401 can arrive after the revoked registration.
                        _screen.value = Screen.Login(
                            error = if (graph.device.status.value == DeviceStatus.Revoked) {
                                DEVICE_REVOKED
                            } else {
                                UiText.res(R.string.login_session_ended)
                            },
                        )
                    }
                    is AppEvent.DeviceRevoked -> {
                        ops.selectOrder(null)
                        _screen.value = Screen.Login(error = DEVICE_REVOKED)
                    }
                    is AppEvent.UpgradeRequired -> {
                        _screen.value = Screen.UpdateRequired(event.minSupportedVersionCode)
                        viewModelScope.launch { graph.updates.check() }
                    }
                }
            }
        }
        viewModelScope.launch {
            // The update check comes first, before the login screen (T6.12): a build with a
            // broken login must still be replaceable.
            graph.updates.check()
            _screen.value = if (graph.session.restore()) Screen.Home.also { enterHome() } else Screen.Login()
        }
        viewModelScope.launch {
            combine(_screen, foreground, ::pollsDeviceState).distinctUntilChanged().collectLatest { polling ->
                if (polling) graph.deviceState.run(::onDeviceState)
            }
        }
        viewModelScope.launch {
            while (isActive) {
                graph.api.probePrimaryIfDue()
                _onFallback.value = graph.selector.onFallback()
                delay(5_000)
            }
        }
    }

    fun setForeground(value: Boolean) {
        foreground.value = value
    }

    fun homeNoticeShown() {
        _homeNotice.value = null
    }

    /** One answer of the state poll; false stops polling until the login screen changes. */
    private fun onDeviceState(state: DeviceState): Boolean {
        val login = _screen.value as? Screen.Login ?: return false
        if (state is DeviceState.LoggedIn) {
            _homeNotice.value = UiText.res(R.string.login_by_admin, state.username)
            enterHome()
            _screen.value = Screen.Home
            return false
        }
        _screen.value = loginAfter(login, state)
        return state !is DeviceState.Revoked && state != DeviceState.ClockOff
    }

    fun login(username: String, password: String) {
        if (username.isBlank() || password.isEmpty()) return
        _screen.value = Screen.Login(busy = true)
        viewModelScope.launch {
            _screen.value = try {
                graph.session.login(username.trim(), password)
                enterHome()
                Screen.Home
            } catch (e: UpgradeRequiredException) {
                Screen.UpdateRequired(e.minSupportedVersionCode)
            } catch (e: ApiException) {
                Screen.Login(error = loginError(e))
            } catch (e: ServerUnreachableException) {
                Screen.Login(error = UiText.res(R.string.login_unreachable))
            } catch (e: Exception) {
                Screen.Login(error = UiText.res(R.string.login_failed_detail, e.message.orEmpty()))
            }
        }
    }

    /** Asks an admin to approve [username]'s login (T6.23). */
    fun requestLogin(username: String) {
        _screen.value = Screen.Login(busy = true)
        loginRequest?.cancel()
        loginRequest = viewModelScope.launch {
            _screen.value = try {
                when (graph.loginRequests.request(username) { _screen.value = Screen.Login(waiting = it) }) {
                    LoginRequestResult.APPROVED -> Screen.Home.also { enterHome() }
                    LoginRequestResult.DENIED -> Screen.Login(error = UiText.res(R.string.login_denied))
                    LoginRequestResult.EXPIRED -> Screen.Login(error = UiText.res(R.string.login_expired))
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: UpgradeRequiredException) {
                Screen.UpdateRequired(e.minSupportedVersionCode)
            } catch (e: ApiException) {
                Screen.Login(error = requestError(e))
            } catch (e: ServerUnreachableException) {
                Screen.Login(error = UiText.res(R.string.login_unreachable))
            } catch (e: Exception) {
                Screen.Login(error = UiText.res(R.string.request_failed_detail, e.message.orEmpty()))
            }
        }
    }

    fun cancelLoginRequest() {
        loginRequest?.cancel()
        if (_screen.value is Screen.Login) _screen.value = Screen.Login()
    }

    fun clearLoginError() {
        val login = _screen.value as? Screen.Login ?: return
        if (login.error != null) _screen.value = login.copy(error = null)
    }

    fun logout() {
        registration?.cancel()
        ops.selectOrder(null)
        viewModelScope.launch {
            graph.session.logout()
            _screen.value = Screen.Login()
        }
    }

    /**
     * `/v2/meta` is fetched when Home opens; after an offline start it is missing, and with it
     * the server rows and the language choice (P-43). Device info asks again.
     */
    fun deviceInfoOpened() {
        if (meta.value == null) viewModelScope.launch { runCatching { graph.meta.refresh() } }
    }

    /** The worker's own language from Device info; [onResult] gets the error, or null once saved. */
    fun saveLanguage(language: Language, onResult: (UiText?) -> Unit) {
        viewModelScope.launch {
            onResult(
                try {
                    graph.session.saveLanguage(language)
                    null
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    languageSaveError(e)
                },
            )
        }
    }

    fun checkForUpdate(minIntervalMillis: Long = 0) {
        viewModelScope.launch { graph.updates.check(minIntervalMillis) }
    }

    fun installUpdate() {
        viewModelScope.launch { graph.updates.update() }
    }

    fun postponeUpdate() = graph.updates.postpone()

    fun openSettings() {
        _settingsOpen.value = true
    }

    fun closeSettings() {
        _settingsOpen.value = false
    }

    fun forgetWorker(username: String) {
        viewModelScope.launch { graph.knownWorkers.forget(username) }
    }

    fun forgetAllWorkers() {
        viewModelScope.launch { graph.knownWorkers.forgetAll() }
    }

    fun setScanSuffix(suffix: ScanSuffix) {
        viewModelScope.launch { graph.scanPrefs.setSuffix(suffix) }
    }

    /** Hidden settings → Scan input (step 23, P-324); a console push replaces it later. */
    fun setScanInput(input: ScanInputKind) {
        viewModelScope.launch { graph.scanPrefs.setInput(input) }
    }

    /** Hidden settings → Camera beep (P-322). */
    fun setCameraBeep(on: Boolean) {
        viewModelScope.launch { graph.scanPrefs.setCameraBeep(on) }
    }

    /** Hidden settings → Enroll by QR (T8.3). */
    fun enroll(raw: String, onResult: (EnrollResult) -> Unit) {
        viewModelScope.launch {
            val result = runCatching { graph.enroller.enroll(raw) }
                .getOrElse { EnrollResult.Failed(UiText.res(R.string.enroll_failed, it.message ?: it.javaClass.simpleName)) }
            onResult(result)
        }
    }

    fun saveProfile(profile: ServerProfile, onResult: (String?) -> Unit) {
        viewModelScope.launch {
            onResult(runCatching { graph.profileStore.save(profile) }.exceptionOrNull()?.message)
        }
    }

    private fun enterHome() {
        graph.ws.start()
        registration?.cancel()
        registration = viewModelScope.launch { graph.device.registerWithRetry() }
        viewModelScope.launch { runCatching { graph.meta.refresh() } }
    }

    private fun requestError(e: ApiException): UiText = when {
        e.code == 403 && (e.error.code == "device_revoked" || e.detail == "Device revoked") -> DEVICE_REVOKED
        e.code == 403 -> UiText.res(R.string.request_not_registered)
        e.code == 429 -> UiText.res(R.string.request_too_many)
        e.code == 503 -> UiText.res(R.string.request_unavailable)
        else -> e.error.text() ?: e.detail?.let { UiText.Raw(it) } ?: UiText.res(R.string.request_failed_code, e.code)
    }

    private fun loginError(e: ApiException): UiText = when (e.code) {
        401 -> UiText.res(R.string.login_wrong_password)
        429 -> UiText.res(R.string.login_too_many)
        403 -> UiText.res(R.string.login_not_allowed)
        else -> e.error.text() ?: e.detail?.let { UiText.Raw(it) } ?: UiText.res(R.string.login_failed_code, e.code)
    }
}
