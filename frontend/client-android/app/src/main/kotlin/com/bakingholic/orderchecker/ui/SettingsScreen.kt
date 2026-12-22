package com.bakingholic.orderchecker.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.device.EnrollResult
import com.bakingholic.orderchecker.net.ServerProfile
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.settings.PinGate
import com.bakingholic.orderchecker.ui.scan.ScannerTest
import com.bakingholic.orderchecker.scan.ScanInputKind

/** Hidden settings: PIN first, then the server profile and device information. */
@Composable
fun SettingsScreen(
    pinGate: PinGate,
    profile: ServerProfile,
    appVersion: String,
    deviceInfo: String,
    onSave: (ServerProfile, (String?) -> Unit) -> Unit,
    onCheckUpdate: () -> Unit,
    onClose: () -> Unit,
    scanSuffix: ScanSuffix = ScanSuffix.ENTER,
    onScanSuffixChange: (ScanSuffix) -> Unit = {},
    scanInput: ScanInputKind = ScanInputKind.WEDGE,
    onScanInputChange: (ScanInputKind) -> Unit = {},
    cameraBeep: Boolean = true,
    onCameraBeepChange: (Boolean) -> Unit = {},
    knownWorkers: List<String> = emptyList(),
    onForgetWorker: (String) -> Unit = {},
    onForgetAllWorkers: () -> Unit = {},
    mapOnDevice: Boolean = true,
    onMapOnDeviceChange: (Boolean) -> Unit = {},
    onEnroll: (String, (EnrollResult) -> Unit) -> Unit = { _, _ -> },
) {
    // Saveable: a recreate (a session ending while it is open changes the language) must not
    // ask for the PIN again.
    var unlocked by rememberSaveable { mutableStateOf(false) }
    val saved = stringResource(R.string.settings_saved)
    Column(
        modifier = Modifier.fillMaxWidth().padding(24.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(stringResource(R.string.settings_title), style = AppText.screenTitle)
        if (!unlocked) {
            var pin by remember { mutableStateOf("") }
            var wrong by remember { mutableStateOf(false) }
            if (!pinGate.enabled) Text(stringResource(R.string.settings_disabled))
            OutlinedTextField(
                value = pin,
                onValueChange = { pin = it },
                label = { Text(stringResource(R.string.settings_pin)) },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                modifier = Modifier.testTag("pin"),
            )
            if (wrong) Text(stringResource(R.string.settings_wrong_pin), color = MaterialTheme.colorScheme.error)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { if (pinGate.accepts(pin)) unlocked = true else wrong = true }, modifier = Modifier.testTag("unlock")) {
                    Text(stringResource(R.string.settings_unlock))
                }
                OutlinedButton(onClick = onClose) { Text(stringResource(R.string.action_cancel)) }
            }
            return@Column
        }
        var primary by remember { mutableStateOf(profile.primary) }
        var fallback by remember { mutableStateOf(profile.fallback.orEmpty()) }
        var clientId by remember { mutableStateOf(profile.accessClientId.orEmpty()) }
        var clientSecret by remember { mutableStateOf(profile.accessClientSecret.orEmpty()) }
        var message by remember { mutableStateOf<String?>(null) }
        Text(stringResource(R.string.settings_app_version, appVersion))
        Text(deviceInfo)
        OutlinedTextField(primary, { primary = it }, label = { Text(stringResource(R.string.settings_primary)) }, singleLine = true, modifier = Modifier.fillMaxWidth().testTag("primary"))
        OutlinedTextField(fallback, { fallback = it }, label = { Text(stringResource(R.string.settings_fallback)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(clientId, { clientId = it }, label = { Text(stringResource(R.string.settings_client_id)) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(
            clientSecret,
            { clientSecret = it },
            label = { Text(stringResource(R.string.settings_client_secret)) },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
        )
        message?.let { Text(it) }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                onClick = {
                    val updated = ServerProfile(
                        primary = primary.trim(),
                        fallback = fallback.trim().ifBlank { null },
                        accessClientId = clientId.trim().ifBlank { null },
                        accessClientSecret = clientSecret.trim().ifBlank { null },
                    )
                    onSave(updated) { error -> message = error ?: saved }
                },
                modifier = Modifier.testTag("save_profile"),
            ) { Text(stringResource(R.string.action_save)) }
            OutlinedButton(onClick = onCheckUpdate) { Text(stringResource(R.string.settings_check_update)) }
        }
        EnrollSection(onEnroll)
        ScannerTest(scanSuffix, onScanSuffixChange, scanInput, onScanInputChange, cameraBeep, onCameraBeepChange)
        // T13.8 (P-91): this device's side of the warehouse map; the server's flag decides too.
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.weight(1f)) {
                Text(stringResource(R.string.settings_map), style = AppText.sectionTitle)
                Text(stringResource(R.string.settings_map_hint), style = MaterialTheme.typography.bodySmall)
            }
            Switch(checked = mapOnDevice, onCheckedChange = onMapOnDeviceChange, modifier = Modifier.testTag("settings_map"))
        }
        KnownWorkersSection(knownWorkers, onForgetWorker, onForgetAllWorkers)
        OutlinedButton(onClick = onClose, modifier = Modifier.testTag("close_settings")) { Text(stringResource(R.string.action_close)) }
    }
}
