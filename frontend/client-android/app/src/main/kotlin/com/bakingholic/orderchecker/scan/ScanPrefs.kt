package com.bakingholic.orderchecker.scan

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

/** Per-device scanner settings, changed in the hidden settings. */
class ScanPrefs(private val dataStore: DataStore<Preferences>) {
    private val suffixKey = stringPreferencesKey("scan_suffix")
    private val inputKey = stringPreferencesKey("scan_input")

    val suffix: Flow<ScanSuffix> = dataStore.data.map { ScanSuffix.parse(it[suffixKey]) }

    suspend fun setSuffix(suffix: ScanSuffix) {
        dataStore.edit { it[suffixKey] = suffix.name }
    }

    /** How this device scans (T8.5, DC8): only `wedge` exists until the camera reader (DC12). */
    val input: Flow<ScanInputKind> = dataStore.data.map { ScanInputKind.parse(it[inputKey]) }

    suspend fun setInput(input: ScanInputKind) {
        dataStore.edit { it[inputKey] = input.name }
    }
}
