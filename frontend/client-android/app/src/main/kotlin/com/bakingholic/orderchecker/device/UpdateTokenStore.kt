package com.bakingholic.orderchecker.device

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import com.bakingholic.orderchecker.auth.AesGcmBox
import java.util.Base64
import kotlinx.coroutines.flow.first

/**
 * The device's update token (T8.2, V2_DEVICE_CONTROL_DELTA DC1, P-69/P-71): sent as
 * `X-Device-Token` on the `/v2/client` routes. Collected from `/v2/device/register` or `/v2/device/state`
 * by asking with `needs_token` while [load] returns null.
 */
interface UpdateTokenStore {
    /** Null when there is none or it can't be read (then the app asks for a new one). */
    suspend fun load(): String?

    suspend fun save(token: String)

    suspend fun clear()
}

/** AES-GCM with its own Keystore key (P-71), kept in a preferences DataStore. */
class EncryptedUpdateTokenStore(
    private val dataStore: DataStore<Preferences>,
    private val box: AesGcmBox,
) : UpdateTokenStore {
    private val key = stringPreferencesKey("update_token")

    override suspend fun load(): String? {
        val stored = dataStore.data.first()[key] ?: return null
        // Unreadable (key lost after a restore): no token, so the next register or poll asks.
        return runCatching { String(box.open(Base64.getDecoder().decode(stored)), Charsets.UTF_8) }.getOrNull()
    }

    override suspend fun save(token: String) {
        val sealed = box.seal(token.toByteArray(Charsets.UTF_8))
        dataStore.edit { it[key] = Base64.getEncoder().encodeToString(sealed) }
    }

    override suspend fun clear() {
        dataStore.edit { it.remove(key) }
    }
}

class InMemoryUpdateTokenStore(private var token: String? = null) : UpdateTokenStore {
    override suspend fun load(): String? = token

    override suspend fun save(token: String) {
        this.token = token
    }

    override suspend fun clear() {
        token = null
    }
}
