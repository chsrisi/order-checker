package com.bakingholic.orderchecker.device

import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.api.model.DeviceEnrollRequest
import com.bakingholic.orderchecker.api.model.DeviceEnrollResponse
import com.bakingholic.orderchecker.core.AppInfo
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.net.ConnectionFailure
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.net.errorText
import java.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import kotlin.coroutines.CoroutineContext

/** What was scanned or typed for enrollment (T8.3, P-78). */
data class EnrollTarget(val address: String?, val code: String)

/**
 * `oc-enroll:1:<address>:<code>` from the console's QR, or a bare code typed from its screen
 * (then the current server is used). The address itself contains `:`, so the code is what
 * follows the last one. Anything else (a shipping label scanned by mistake) is null.
 */
fun parseEnrollInput(raw: String): EnrollTarget? {
    val text = raw.trim()
    if (text.startsWith(QR_PREFIX)) {
        val rest = text.removePrefix(QR_PREFIX)
        val cut = rest.lastIndexOf(':')
        if (cut <= 0) return null
        val address = rest.substring(0, cut).trimEnd('/')
        val code = rest.substring(cut + 1)
        if (!(address.startsWith("http://") || address.startsWith("https://"))) return null
        return if (CODE.matches(code)) EnrollTarget(address, code) else null
    }
    return if (CODE.matches(text)) EnrollTarget(null, text) else null
}

/**
 * What the enrollment camera accepts (T23.5, P-325): only the console's QR, `oc-enroll:1:…` with an
 * address and a code. A bare code is typed, never read off a label by the camera.
 */
fun isEnrollQr(raw: String): Boolean = parseEnrollInput(raw)?.address != null

private const val QR_PREFIX = "oc-enroll:1:"
private val CODE = Regex("^[A-Za-z0-9]{4}-?[A-Za-z0-9]{4}$") // 8 characters, as the console shows them

sealed interface EnrollResult {
    data class Enrolled(val deviceId: String) : EnrollResult

    data class Failed(val message: UiText) : EnrollResult
}

/** Where an enrollment's results go; the real ones are the stores and [DeviceConfigSync]. */
interface EnrollTargets {
    suspend fun profile(): ServerProfile

    suspend fun saveProfile(profile: ServerProfile)

    suspend fun saveToken(token: String)

    suspend fun saveRegistration(record: RegistrationRecord)

    /** Fetch and apply the config with the token just saved. */
    suspend fun applyConfig()
}

/**
 * Enrolls this device with a code from the console (T8.3, V2_DEVICE_CONTROL_DELTA DC3–DC5):
 * `POST /v2/device/enroll` to the QR's address (or the current server), signed with the
 * Keystore key over `oc-device:enroll:<code>`. On success the device is approved: the update
 * token and the registration are stored, the QR's address becomes the server when the console
 * pushed no profile, and the config is applied. Then a worker logs in as usual.
 */
class DeviceEnroller(
    private val http: OkHttpClient,
    private val appInfo: AppInfo,
    private val keys: DeviceKeys,
    private val model: String,
    private val androidVersion: String,
    private val targets: EnrollTargets,
    private val io: CoroutineContext = Dispatchers.IO,
) {
    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
    }

    suspend fun enroll(raw: String): EnrollResult {
        val target = parseEnrollInput(raw) ?: return EnrollResult.Failed(UiText.res(R.string.enroll_not_a_code))
        val current = targets.profile()
        val address = target.address ?: current.primary.trimEnd('/')
        val request = withContext(Dispatchers.Default) {
            val signature = keys.sign("oc-device:enroll:${target.code}".toByteArray(Charsets.UTF_8))
            DeviceEnrollRequest(
                code = target.code,
                publicKey = keys.publicKeyBase64(),
                model = model,
                androidVersion = androidVersion,
                appVersionCode = appInfo.versionCode,
                signature = Base64.getEncoder().encodeToString(signature),
            )
        }
        val (code, body) = try {
            post(address, current, json.encodeToString(DeviceEnrollRequest.serializer(), request))
        } catch (e: Exception) {
            if (!ConnectionFailure.isFailure(e)) throw e
            return EnrollResult.Failed(UiText.res(R.string.enroll_unreachable, address))
        }
        if (code !in 200..299) return EnrollResult.Failed(failure(code, body))
        val answer = runCatching { json.decodeFromString(DeviceEnrollResponse.serializer(), body) }
            .getOrElse { return EnrollResult.Failed(UiText.res(R.string.enroll_failed, "bad answer")) }
        targets.saveToken(answer.deviceToken)
        targets.saveRegistration(RegistrationRecord(answer.device.id, answer.device.status, sessionId = ""))
        if (answer.config.serverProfile == null && address != current.primary.trimEnd('/')) {
            // The QR's address answered; without a pushed profile it becomes this device's server.
            targets.saveProfile(current.copy(primary = address))
        }
        targets.applyConfig()
        return EnrollResult.Enrolled(answer.device.id)
    }

    private suspend fun post(address: String, profile: ServerProfile, body: String): Pair<Int, String> = withContext(io) {
        val builder = Request.Builder()
            .url("$address/v2/device/enroll")
            .post(body.toRequestBody("application/json".toMediaType()))
            .header("X-Client-Version", appInfo.clientVersionHeader)
        // The service token only belongs to the profile's own addresses.
        if (address in profile.addresses) profile.accessHeaders.forEach { (k, v) -> builder.header(k, v) }
        http.newCall(builder.build()).execute().use { response ->
            if (ConnectionFailure.isFailure(response)) throw java.io.IOException("HTTP ${response.code}")
            response.code to response.body.string()
        }
    }

    private fun failure(code: Int, body: String): UiText {
        val obj = runCatching { json.parseToJsonElement(body).jsonObject }.getOrNull()
        val errorCode = obj?.get("code")?.jsonPrimitive?.contentOrNull
        return when (errorCode) {
            "enrollment_code_invalid" -> UiText.res(R.string.enroll_code_invalid)
            "too_many_enrollments" -> UiText.res(R.string.enroll_too_many)
            "device_revoked" -> UiText.res(R.string.enroll_revoked)
            else -> errorText(errorCode, emptyMap()) ?: UiText.res(R.string.enroll_failed, "HTTP $code")
        }
    }
}
