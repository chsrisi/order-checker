package com.bakingholic.orderchecker.scan

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.booleanPreferencesKey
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

    private val mapKey = booleanPreferencesKey("warehouse_map")

    /** This device shows the warehouse map when the server allows it (T13.8, P-91). On by default. */
    val mapOnDevice: Flow<Boolean> = dataStore.data.map { it[mapKey] ?: true }

    suspend fun setMapOnDevice(on: Boolean) {
        dataStore.edit { it[mapKey] = on }
    }

    /** How this device scans (T8.5, DC8): the wedge, or the camera (step 23, DC12). */
    val input: Flow<ScanInputKind> = dataStore.data.map { ScanInputKind.parse(it[inputKey]) }

    suspend fun setInput(input: ScanInputKind) {
        dataStore.edit { it[inputKey] = input.name }
    }

    private val beepKey = booleanPreferencesKey("camera_beep")

    /** A short tone on each camera read (step 23, P-322). On by default. */
    val cameraBeep: Flow<Boolean> = dataStore.data.map { it[beepKey] ?: true }

    suspend fun setCameraBeep(on: Boolean) {
        dataStore.edit { it[beepKey] = on }
    }
}
