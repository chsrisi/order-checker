package com.bakingholic.orderchecker.device

import com.bakingholic.orderchecker.api.model.DeviceConfigResponse
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ApiRequest
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.net.UpgradeRequiredException
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import java.io.IOException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.Json

/** What one config sync did (T8.5). [ProfileUnreachable] is reported to the admin in T8.4b. */
sealed interface ConfigOutcome {
    data object Applied : ConfigOutcome

    /** No update token yet: nothing to fetch with (the next register or poll gets one). */
    data object NoToken : ConfigOutcome

    /** Everything else applied; the pushed server profile was kept out because it did not answer. */
    data object ProfileUnreachable : ConfigOutcome

    data class Failed(val reason: String) : ConfigOutcome
}

/** Where pushed settings go; the real ones are the profile store and the scan prefs. */
interface ConfigTarget {
    suspend fun profile(): ServerProfile

    suspend fun saveProfile(profile: ServerProfile)

    suspend fun setScanSuffix(suffix: ScanSuffix)

    suspend fun setScanInput(input: ScanInputKind)

    /** The Finder map on this device (T13.8, P-91). */
    suspend fun setMapOnDevice(on: Boolean) {}
}

/** The version of the config this device applied last (P-75). */
interface ConfigVersionStore {
    suspend fun load(): String?

    suspend fun save(version: String)
}

class InMemoryConfigVersionStore(private var version: String? = null) : ConfigVersionStore {
    override suspend fun load(): String? = version

    override suspend fun save(version: String) {
        this.version = version
    }
}

/**
 * Fetches `GET /v2/device/config` with the update token and applies it (T8.5,
 * V2_DEVICE_CONTROL_DELTA DC8, P-73–P-76). Only keys the server sets are applied; the rest stay
 * as they are. A pushed server profile is applied only after one of its addresses answers
 * ([probe]); applying it never logs anyone out (tokens do not depend on the host).
 */
class DeviceConfigSync(
    private val api: ApiClient,
    private val tokens: UpdateTokenStore,
    private val versions: ConfigVersionStore,
    private val target: ConfigTarget,
    private val probe: suspend (ServerProfile) -> Boolean,
) {
    // An enum value this build doesn't know (e.g. a later `camera`) reads as "not pushed".
    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
    }
    private val mutex = Mutex()

    /** A register or state answer carried [version]: sync when it differs from the applied one. */
    suspend fun onVersion(version: String?) {
        if (version == null || version == versions.load()) return
        sync()
    }

    /** Fetch and apply now (app start, `refresh_config`). */
    suspend fun sync(): ConfigOutcome = mutex.withLock {
        val token = tokens.load() ?: return@withLock ConfigOutcome.NoToken
        val response = try {
            api.send(ApiRequest("GET", "/v2/device/config", headers = mapOf("X-Device-Token" to token)))
        } catch (e: IOException) {
            return@withLock ConfigOutcome.Failed(e.message ?: "offline")
        } catch (e: UpgradeRequiredException) {
            return@withLock ConfigOutcome.Failed("upgrade required")
        }
        if (response.code == 401) {
            tokens.clear() // revoked, or the server forgot it: ask for a new one at the next register or poll
            return@withLock ConfigOutcome.NoToken
        }
        if (!response.isSuccessful) return@withLock ConfigOutcome.Failed("HTTP ${response.code}")
        val config = runCatching { json.decodeFromString(DeviceConfigResponse.serializer(), response.body) }
            .getOrElse { return@withLock ConfigOutcome.Failed("bad answer") }
        apply(config)
    }

    private suspend fun apply(config: DeviceConfigResponse): ConfigOutcome {
        config.scanSuffix?.let { target.setScanSuffix(ScanSuffix.parse(it.value.uppercase())) }
        config.scanInput?.let { target.setScanInput(ScanInputKind.parse(it.value)) }
        config.warehouseMap?.let { target.setMapOnDevice(it) }
        var outcome: ConfigOutcome = ConfigOutcome.Applied
        config.serverProfile?.let { pushed ->
            val current = target.profile()
            val next = ServerProfile(
                primary = pushed.primary,
                fallback = pushed.fallback,
                // P-74: from the server's settings; none there keeps what was typed on the device.
                accessClientId = pushed.accessClientId ?: current.accessClientId,
                accessClientSecret = pushed.accessClientSecret ?: current.accessClientSecret,
            )
            if (next != current) {
                if (next.isValid() && probe(next)) target.saveProfile(next) else outcome = ConfigOutcome.ProfileUnreachable
            }
        }
        // Remember the version even when the profile was kept out, so a dead address is not
        // probed on every poll; `refresh_config` (T8.4b) or the next change tries again.
        versions.save(config.version)
        return outcome
    }
}
