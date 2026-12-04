package com.bakingholic.orderchecker.device

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.first

class DataStoreConfigVersionStore(private val dataStore: DataStore<Preferences>) : ConfigVersionStore {
    private val key = stringPreferencesKey("device_config_version")

    override suspend fun load(): String? = dataStore.data.first()[key]

    override suspend fun save(version: String) {
        dataStore.edit { it[key] = version }
    }
}
