package com.bakingholic.orderchecker

import com.bakingholic.orderchecker.device.RegistrationRecord
import com.bakingholic.orderchecker.device.EnrollTargets
import com.bakingholic.orderchecker.device.DeviceEnroller
import com.bakingholic.orderchecker.api.model.DeviceCommand
import com.bakingholic.orderchecker.device.DeviceCommandRunner
import com.bakingholic.orderchecker.device.UpdateControl
import com.bakingholic.orderchecker.ws.WsEventType
import com.bakingholic.orderchecker.ws.WsFrame
import kotlinx.serialization.json.Json
import com.bakingholic.orderchecker.device.ConfigTarget
import com.bakingholic.orderchecker.device.DataStoreConfigVersionStore
import com.bakingholic.orderchecker.device.DeviceConfigSync
import com.bakingholic.orderchecker.net.probeProfile
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import android.content.Context
import android.os.Build
import com.bakingholic.orderchecker.device.DataStoreRegistrationStore
import com.bakingholic.orderchecker.device.EncryptedUpdateTokenStore
import com.bakingholic.orderchecker.device.DeviceRegistrar
import com.bakingholic.orderchecker.device.DeviceStatePoller
import com.bakingholic.orderchecker.device.KeystoreDeviceKeys
import android.net.ConnectivityManager
import android.net.Network
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.preferencesDataStore
import com.bakingholic.orderchecker.auth.AesGcmBox
import com.bakingholic.orderchecker.auth.EncryptedTokenStore
import com.bakingholic.orderchecker.auth.KnownWorkers
import com.bakingholic.orderchecker.auth.LoginRequester
import com.bakingholic.orderchecker.auth.SessionManager
import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.core.LanguageStore
import com.bakingholic.orderchecker.meta.MetaRepository
import com.bakingholic.orderchecker.net.AddressSelector
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.AppEvent
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.scan.ScanPrefs
import com.bakingholic.orderchecker.settings.PinGate
import com.bakingholic.orderchecker.settings.ProfileStore
import com.bakingholic.orderchecker.updater.AndroidPackageInspector
import com.bakingholic.orderchecker.updater.ApkVerifier
import com.bakingholic.orderchecker.updater.PackageInstallerApkInstaller
import com.bakingholic.orderchecker.updater.UpdateChecker
import com.bakingholic.orderchecker.updater.UpdateManager
import com.bakingholic.orderchecker.ops.OpsRepository
import com.bakingholic.orderchecker.ws.WsClient
import java.io.File
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient

private val Context.settingsStore: DataStore<Preferences> by preferencesDataStore("settings")
private val Context.secureStore: DataStore<Preferences> by preferencesDataStore("secure")

/** Hand-wired app dependencies (one per process). */
class AppGraph(context: Context) {
    val appInfo = AppInfo(BuildConfig.VERSION_CODE, BuildConfig.VERSION_NAME)
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    private val _events = MutableSharedFlow<AppEvent>(extraBufferCapacity = 16)
    val events: SharedFlow<AppEvent> = _events
    private val emit: (AppEvent) -> Unit = { _events.tryEmit(it) }

    val defaultProfile = ServerProfile(primary = BuildConfig.DEFAULT_SERVER)
    val profileStore = ProfileStore(context.settingsStore, defaultProfile)

    @Volatile
    var profile: ServerProfile = runBlocking { profileStore.profile.first() }
        private set

    val http: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    val selector = AddressSelector()
    val api = ApiClient(http, appInfo, { profile }, selector, emit)
    val session = SessionManager(
        api,
        EncryptedTokenStore(context.secureStore, AesGcmBox(AesGcmBox.keystoreKey("oc_tokens"))),
        onEvent = emit,
        onLocalLogout = { clearCaches() },
        // The same SharedPreferences MainActivity reads in attachBaseContext (P-37, P-41).
        languages = LanguageStore.from(context),
    )
    val knownWorkers = KnownWorkers(context.settingsStore)
    val meta = MetaRepository(api)
    val ws = WsClient(http, session, appInfo, { profile }, { selector.order().firstOrNull() }, emit, scope)
    val ops = OpsRepository(session, ws, scope)

    // The warehouse layout (T13.8), cached for offline use; kept across logins.
    val layouts = com.bakingholic.orderchecker.ops.LayoutStore(
        fetch = { etag -> ops.layout(etag) },
        file = File(context.filesDir, "warehouse-layout.json"),
    )
    val pinGate = PinGate(BuildConfig.SETTINGS_PIN)
    val scanPrefs = ScanPrefs(context.settingsStore)

    private val deviceKeys = KeystoreDeviceKeys()
    val loginRequests = LoginRequester(api, session, deviceKeys)

    // Device identity (T6.13): Keystore key, registered after every login.
    private val registrations = DataStoreRegistrationStore(context.settingsStore)

    // Update token (T8.2): its own Keystore AES key, collected at register or state poll.
    private val updateTokens = EncryptedUpdateTokenStore(context.secureStore, AesGcmBox(AesGcmBox.keystoreKey("oc_update_token")))
    val device = DeviceRegistrar(
        session,
        deviceKeys,
        appInfo,
        model = "${Build.MANUFACTURER} ${Build.MODEL}".trim(),
        androidVersion = Build.VERSION.RELEASE,
        store = registrations,
        updateTokens = updateTokens,
        onConfigVersion = { configSync.onVersion(it) },
    )

    // Worker switch from the console (T8.7): polled from the login screen.
    val deviceState = DeviceStatePoller(
        api,
        session,
        deviceKeys,
        registrations,
        updateTokens = updateTokens,
        onConfigVersion = { configSync.onVersion(it) },
        onCommands = { commands -> scope.launch { commandRunner.run(commands) } },
    )

    // Settings pushed from the console (T8.5): fetched with the update token.
    val configSync = DeviceConfigSync(
        api,
        updateTokens,
        DataStoreConfigVersionStore(context.settingsStore),
        object : ConfigTarget {
            override suspend fun profile() = profile

            override suspend fun saveProfile(profile: ServerProfile) = profileStore.save(profile)

            override suspend fun setScanSuffix(suffix: ScanSuffix) = scanPrefs.setSuffix(suffix)

            override suspend fun setScanInput(input: ScanInputKind) = scanPrefs.setInput(input)

            override suspend fun setMapOnDevice(on: Boolean) = scanPrefs.setMapOnDevice(on)
        },
        probe = { probeProfile(http, appInfo, it) },
    )

    // OTA updater (T6.12): independent of the login state.
    val updates = UpdateManager(
        appInfo,
        UpdateChecker(http, appInfo, { profile }, deviceToken = { updateTokens.load() }),
        ApkVerifier(AndroidPackageInspector(context)),
        PackageInstallerApkInstaller(context),
        downloadDir = File(context.cacheDir, "updates"),
    )

    // QR enrollment from the hidden settings (T8.3).
    val enroller = DeviceEnroller(
        http,
        appInfo,
        deviceKeys,
        model = "${Build.MANUFACTURER} ${Build.MODEL}".trim(),
        androidVersion = Build.VERSION.RELEASE,
        targets = object : EnrollTargets {
            override suspend fun profile() = profile

            override suspend fun saveProfile(profile: ServerProfile) = profileStore.save(profile)

            override suspend fun saveToken(token: String) = updateTokens.save(token)

            override suspend fun saveRegistration(record: RegistrationRecord) = registrations.save(record)

            override suspend fun applyConfig() {
                configSync.sync()
            }
        },
    )

    // Commands from the console (T8.4b): update now, reload settings.
    private val commandJson = Json { ignoreUnknownKeys = true }
    val commandRunner = DeviceCommandRunner(
        api,
        deviceKeys,
        registrations,
        object : UpdateControl {
            override suspend fun checkNow() = updates.checkNow()

            override suspend fun update() = updates.update()
        },
        config = { configSync.sync() },
    )

    init {
        scope.launch { profileStore.profile.collect { profile = it } }
        // Every session, restored ones included, feeds the login picker.
        scope.launch { session.user.filterNotNull().collect { knownWorkers.remember(it) } }
        scope.launch { updates.clearDownloads() }
        scope.launch { configSync.sync() } // T8.5: once at start; later on a new config_version
        // T8.4b: commands on this device's own socket while logged in.
        scope.launch {
            ws.frames.collect { frame ->
                if (frame is WsFrame.Event && frame.type == WsEventType.DEVICE_COMMAND) {
                    val commands = frame.data.mapNotNull { runCatching { commandJson.decodeFromJsonElement(DeviceCommand.serializer(), it) }.getOrNull() }
                    scope.launch { commandRunner.run(commands) }
                }
            }
        }
        context.getSystemService(ConnectivityManager::class.java)?.registerDefaultNetworkCallback(
            object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) = ws.kick()
            },
        )
    }

    /** Orders, picks and other per-operator caches are dropped on logout. */
    private fun clearCaches() {
        ws.stop()
        ops.clear()
    }
}
