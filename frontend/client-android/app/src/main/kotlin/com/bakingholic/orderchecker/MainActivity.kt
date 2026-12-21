package com.bakingholic.orderchecker

import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.bakingholic.orderchecker.core.Language
import com.bakingholic.orderchecker.core.LanguageStore
import com.bakingholic.orderchecker.core.withLanguage
import com.bakingholic.orderchecker.device.DeviceStatus
import com.bakingholic.orderchecker.ui.AppViewModel
import com.bakingholic.orderchecker.ui.ConnectionBanner
import com.bakingholic.orderchecker.ui.ops.InfoRow
import com.bakingholic.orderchecker.ui.ops.MainShell
import com.bakingholic.orderchecker.ui.LoginScreen
import com.bakingholic.orderchecker.ui.Screen
import com.bakingholic.orderchecker.ui.SettingsScreen
import com.bakingholic.orderchecker.ui.UpdateBanner
import com.bakingholic.orderchecker.ui.UpdateBlockingScreen
import com.bakingholic.orderchecker.ui.blocking
import com.bakingholic.orderchecker.ui.VersionLabel
import com.bakingholic.orderchecker.ws.WsClient
import com.bakingholic.orderchecker.ui.scan.camera.LocalCameraBeep
import com.bakingholic.orderchecker.ui.scan.camera.LocalScanInput
import androidx.compose.runtime.CompositionLocalProvider

class MainActivity : ComponentActivity() {
    private val viewModel: AppViewModel by viewModels {
        object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                AppViewModel((application as OrderCheckerApp).graph) as T
        }
    }

    /** The language this activity's resources use. */
    private lateinit var shown: Language

    /** The worker's language as stored, not the system's (V2_LOCALIZATION_DELTA LQ2, P-37). */
    override fun attachBaseContext(newBase: Context) {
        shown = LanguageStore.from(newBase).language
        super.attachBaseContext(newBase.withLanguage(shown))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                val language by viewModel.language.collectAsStateWithLifecycle()
                Box(Modifier.fillMaxSize()) {
                    // Stays composed, so its saved state (the open screen) survives the recreate.
                    App(viewModel, shown)
                    if (language != shown) {
                        // The session already stored it (P-41): cover the old language, Home
                        // included, and recreate. The view model survives the recreate.
                        LaunchedEffect(language) { recreate() }
                        Surface(Modifier.fillMaxSize()) {
                            Box(Modifier.fillMaxSize()) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
                        }
                    }
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        viewModel.setForeground(true) // the login screen's state poll (T8.7, W5)
        viewModel.checkForUpdate(minIntervalMillis = 60_000) // T6.12: also on resume
    }

    override fun onPause() {
        viewModel.setForeground(false)
        super.onPause()
    }
}

@Composable
private fun App(vm: AppViewModel, language: Language) {
    // Every scan field reads the device's scan input and camera beep from here (step 23).
    val scanInput by vm.scanInput.collectAsStateWithLifecycle()
    val cameraBeep by vm.cameraBeep.collectAsStateWithLifecycle()
    CompositionLocalProvider(LocalScanInput provides scanInput, LocalCameraBeep provides cameraBeep) {
        AppScreens(vm, language)
    }
}

@Composable
private fun AppScreens(vm: AppViewModel, language: Language) {
    val screen by vm.screen.collectAsStateWithLifecycle()
    val settingsOpen by vm.settingsOpen.collectAsStateWithLifecycle()
    val user by vm.user.collectAsStateWithLifecycle()
    val ws by vm.wsState.collectAsStateWithLifecycle()
    val connectionBanner by vm.connectionBanner.collectAsStateWithLifecycle()
    val onFallback by vm.onFallback.collectAsStateWithLifecycle()
    val meta by vm.meta.collectAsStateWithLifecycle()
    val update by vm.updateState.collectAsStateWithLifecycle()
    val device by vm.deviceStatus.collectAsStateWithLifecycle()
    val scanSuffix by vm.scanSuffix.collectAsStateWithLifecycle()
    val knownWorkers by vm.knownWorkers.collectAsStateWithLifecycle()
    val mapOnDevice by vm.mapOnDevice.collectAsStateWithLifecycle()
    val homeNotice by vm.homeNotice.collectAsStateWithLifecycle()
    val languageChoice by vm.languageChoice.collectAsStateWithLifecycle()
    val graph = vm.graph
    Surface(modifier = Modifier.fillMaxSize().appFrame()) {
        Column {
            if (!update.blocking() && !settingsOpen) UpdateBanner(update, vm::installUpdate, vm::postponeUpdate)
            if (!settingsOpen) ConnectionBanner(connectionBanner)
            Box(modifier = Modifier.weight(1f).fillMaxSize()) {
                when {
                    settingsOpen -> SettingsScreen(
                        pinGate = graph.pinGate,
                        profile = graph.profile,
                        appVersion = graph.appInfo.label,
                        deviceInfo = stringResource(R.string.settings_device, deviceLine(device)),
                        onSave = vm::saveProfile,
                        onCheckUpdate = { vm.checkForUpdate() },
                        onClose = vm::closeSettings,
                        scanSuffix = scanSuffix,
                        onScanSuffixChange = vm::setScanSuffix,
                        scanInput = LocalScanInput.current,
                        onScanInputChange = vm::setScanInput,
                        cameraBeep = LocalCameraBeep.current,
                        onCameraBeepChange = vm::setCameraBeep,
                        knownWorkers = knownWorkers,
                        onForgetWorker = vm::forgetWorker,
                        onForgetAllWorkers = vm::forgetAllWorkers,
                        mapOnDevice = mapOnDevice,
                        onMapOnDeviceChange = vm::setMapOnDevice,
                        onEnroll = vm::enroll,
                    )
                    update.blocking() -> UpdateBlockingScreen(update, graph.appInfo.label, vm::installUpdate, vm::checkForUpdate)
                    screen is Screen.Starting -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                    screen is Screen.Login -> LoginScreen(
                        state = screen as Screen.Login,
                        known = knownWorkers,
                        onLogin = vm::login,
                        onRequest = vm::requestLogin,
                        onCancelRequest = vm::cancelLoginRequest,
                        onClearError = vm::clearLoginError,
                    )
                    screen is Screen.Home -> MainShell(
                        ops = vm.ops,
                        username = user,
                        scanSuffix = scanSuffix,
                        onFallback = onFallback,
                        deviceInfo = listOfNotNull(
                            InfoRow("user", stringResource(R.string.info_logged_in_as), user ?: "—"),
                            InfoRow("device", stringResource(R.string.info_device), deviceLine(device)),
                            InfoRow("app", stringResource(R.string.info_app), graph.appInfo.label),
                            meta?.let { InfoRow("server", stringResource(R.string.info_server), com.bakingholic.orderchecker.meta.serverLine(it)) },
                            meta?.let { InfoRow("stock_mode", stringResource(R.string.info_stock_mode), it.stockLocationMode) },
                            meta?.let { InfoRow("contract", stringResource(R.string.info_contract), "${it.clientContract.min}–${it.clientContract.max}") },
                            InfoRow(
                                "live_updates",
                                stringResource(R.string.info_live_updates),
                                stringResource(
                                    when (ws) {
                                        WsClient.State.CONNECTED -> R.string.ws_connected
                                        WsClient.State.CONNECTING -> R.string.ws_connecting
                                        WsClient.State.DISCONNECTED -> R.string.ws_offline
                                    },
                                ),
                            ),
                            InfoRow(
                                "network",
                                stringResource(R.string.info_network),
                                stringResource(if (onFallback) R.string.network_fallback else R.string.network_primary),
                            ),
                        ),
                        onLogout = vm::logout,
                        notice = homeNotice,
                        onNoticeShown = vm::homeNoticeShown,
                        language = language,
                        languageChoice = languageChoice,
                        onSaveLanguage = vm::saveLanguage,
                        onDeviceInfoOpen = vm::deviceInfoOpened,
                        footer = { },
                    )
                    screen is Screen.UpdateRequired -> UpdateBlockingScreen(update, graph.appInfo.label, vm::installUpdate, vm::checkForUpdate)
                }
            }
            Box(modifier = Modifier.fillMaxSize().weight(0.08f), contentAlignment = Alignment.Center) {
                VersionLabel(graph.appInfo.label, onLongHold = vm::openSettings)
            }
        }
    }
}

@Composable
private fun deviceLine(device: DeviceStatus): String = when (device) {
    DeviceStatus.Unregistered -> stringResource(R.string.device_unregistered)
    DeviceStatus.Registering -> stringResource(R.string.device_registering)
    is DeviceStatus.Retrying -> stringResource(R.string.device_retrying, device.reason)
    is DeviceStatus.Registered -> stringResource(R.string.device_registered, device.deviceId.take(8), deviceStatusName(device.status))
    DeviceStatus.Revoked -> stringResource(R.string.device_revoked)
    is DeviceStatus.Rejected -> stringResource(R.string.device_rejected, device.reason)
}

/** The server's device status in words; an unknown value is shown as it came. */
@Composable
private fun deviceStatusName(status: String): String = when (status) {
    "pending" -> stringResource(R.string.device_status_pending)
    "active" -> stringResource(R.string.device_status_active)
    "revoked" -> stringResource(R.string.device_status_revoked)
    else -> status
}

/**
 * The app's frame: clear of the system bars and of the soft keyboard. On Android 15+ the window is
 * edge-to-edge (targetSdk 35+) and no longer shrinks for the keyboard, so without the IME padding a
 * phone's keyboard would cover a screen's primary action (Submit, Confirm, *Count N*; step 23,
 * T23.4). On the MT67 (Android 11) the window still resizes and the IME inset stays zero.
 */
internal fun Modifier.appFrame(): Modifier = systemBarsPadding().imePadding()
