package com.bakingholic.orderchecker.net

import com.bakingholic.orderchecker.core.AppInfo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import kotlin.coroutines.CoroutineContext

/**
 * True when one address of [profile] answers `GET /v2/meta` with its own service-token headers
 * (T8.5, P-76). Any HTTP answer counts, as for the address switch (V2_SERVER_ADDRESS §4.2); a
 * connection failure or a Cloudflare block page does not.
 */
suspend fun probeProfile(
    http: OkHttpClient,
    appInfo: AppInfo,
    profile: ServerProfile,
    io: CoroutineContext = Dispatchers.IO,
): Boolean = withContext(io) {
    profile.addresses.any { address ->
        runCatching {
            val request = Request.Builder()
                .url("$address/v2/meta")
                .header("X-Client-Version", appInfo.clientVersionHeader)
                .apply { profile.accessHeaders.forEach { (k, v) -> header(k, v) } }
                .build()
            http.newCall(request).execute().use { !ConnectionFailure.isFailure(it) }
        }.getOrDefault(false)
    }
}
