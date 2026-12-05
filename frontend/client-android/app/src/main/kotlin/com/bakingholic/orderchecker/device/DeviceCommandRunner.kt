package com.bakingholic.orderchecker.device

import com.bakingholic.orderchecker.api.model.DeviceAckRequest
import com.bakingholic.orderchecker.api.model.DeviceCommand
import com.bakingholic.orderchecker.net.ApiClient
import com.bakingholic.orderchecker.net.ApiRequest
import com.bakingholic.orderchecker.updater.UpdateDecision
import java.io.IOException
import java.security.SecureRandom
import java.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json

/** What the runner needs from the updater; [UpdateManager] in the app. */
interface UpdateControl {
    /** Check now, ignoring "Later" on an optional update. Null when no answer (offline). */
    suspend fun checkNow(): UpdateDecision?

    /** Download, verify and start the install (Android asks the person holding the device). */
    suspend fun update()
}

/**
 * Runs commands from the console (T8.4b, V2_DEVICE_CONTROL_DELTA DC6/DC7, P-77): delivered by
 * the device's socket while logged in and by the login-screen poll otherwise, again until
 * acknowledged, so ids already handled are skipped.
 *
 * - `update_now`: check now; with a newer build, wait until no scan is in progress ([busy]),
 *   acknowledge, then start the update (the install replaces the process, so the ack goes first).
 * - `refresh_config`: fetch the pushed settings again ([DeviceConfigSync.sync]).
 */
class DeviceCommandRunner(
    private val api: ApiClient,
    private val keys: DeviceKeys,
    private val registrations: RegistrationStore,
    private val updates: UpdateControl,
    private val config: suspend () -> ConfigOutcome,
    private val nowMillis: () -> Long = System::currentTimeMillis,
    private val idlePollMillis: Long = 2_000,
    private val maxIdleWaitMillis: Long = 30 * 60_000L,
) {
    /** True while a scan is queued or being sent (P-62); set by the screen that owns the queues. */
    @Volatile
    var busy: () -> Boolean = { false }

    private val json = Json { ignoreUnknownKeys = true }
    private val random = SecureRandom()
    private val handled = LinkedHashSet<String>()
    private val mutex = Mutex()

    suspend fun run(commands: List<DeviceCommand>) {
        for (command in commands) {
            val fresh = mutex.withLock { handled.add(command.id).also { trim() } }
            if (fresh) runOne(command)
        }
    }

    private fun trim() {
        while (handled.size > 50) handled.remove(handled.first())
    }

    private suspend fun runOne(command: DeviceCommand) {
        when (command.kind) {
            DeviceCommand.Kind.REFRESH_CONFIG -> when (val outcome = config()) {
                ConfigOutcome.Applied -> ack(command, "done", null)
                ConfigOutcome.ProfileUnreachable -> ack(command, "failed", "profile_unreachable")
                ConfigOutcome.NoToken -> ack(command, "failed", "no_update_token")
                is ConfigOutcome.Failed -> ack(command, "failed", outcome.reason.take(200))
            }
            DeviceCommand.Kind.UPDATE_NOW -> when (val decision = updates.checkNow()) {
                null -> ack(command, "failed", "update_check_failed")
                UpdateDecision.UpToDate -> ack(command, "done", "up_to_date")
                is UpdateDecision.Optional, is UpdateDecision.Required -> {
                    val code = when (decision) {
                        is UpdateDecision.Optional -> decision.release.versionCode
                        is UpdateDecision.Required -> decision.release.versionCode
                        else -> 0
                    }
                    awaitIdle()
                    ack(command, "done", "installing $code")
                    updates.update()
                }
            }
        }
    }

    private suspend fun awaitIdle() {
        val start = nowMillis()
        while (busy() && nowMillis() - start < maxIdleWaitMillis) delay(idlePollMillis)
    }

    /** `<unix seconds>-<32 hex>`, as the backend's nonce pattern wants. */
    private fun nonce(): String {
        val bytes = ByteArray(16).also(random::nextBytes)
        return "${nowMillis() / 1000}-" + bytes.joinToString("") { "%02x".format(it) }
    }

    /** Best effort: unacknowledged, the command is delivered again (and skipped until a restart). */
    internal suspend fun ack(command: DeviceCommand, result: String, detail: String?) {
        val deviceId = registrations.load()?.deviceId ?: return
        val n = nonce()
        val body = withContext(Dispatchers.Default) {
            val signature = keys.sign("oc-device:ack:$deviceId:${command.id}:$n".toByteArray(Charsets.UTF_8))
            json.encodeToString(
                DeviceAckRequest.serializer(),
                DeviceAckRequest(
                    deviceId = deviceId,
                    commandId = command.id,
                    result = if (result == "done") DeviceAckRequest.Result.DONE else DeviceAckRequest.Result.FAILED,
                    detail = detail,
                    nonce = n,
                    signature = Base64.getEncoder().encodeToString(signature),
                ),
            )
        }
        try {
            api.send(ApiRequest("POST", "/v2/device/ack", jsonBody = body))
        } catch (e: IOException) {
            // offline: the command stays on the server; after an app restart it runs once more
        } catch (e: Exception) {
            // an upgrade required (426) or similar: nothing more to do here
        }
    }
}
