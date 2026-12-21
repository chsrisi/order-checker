package com.bakingholic.orderchecker.ui.scan

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.Switch
import androidx.compose.ui.Alignment
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.core.asString
import com.bakingholic.orderchecker.scan.ScanEnding
import com.bakingholic.orderchecker.scan.ScanFeedback
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.ui.AppText
import com.bakingholic.orderchecker.ui.scan.camera.CameraDebug
import com.bakingholic.orderchecker.ui.scan.camera.LocalCameraDebug

/**
 * Hidden-settings section: pick the wedge suffix and see what the scanner actually sends. It
 * accepts any suffix so the device-day check (archive/V2_DEVICE_DAY_TODO §E) can read it off the screen.
 * Step 23 adds the scan input (scanner or camera, P-324) and, on the camera, the beep (P-322);
 * the test field then reads from the camera strip, with a zoom choice and a line about each
 * analysed frame (size, decode time, zoom, every code found and whether it crosses the aiming
 * line), to tune P-317 on the device.
 */
@Composable
fun ScannerTest(
    suffix: ScanSuffix,
    onSuffixChange: (ScanSuffix) -> Unit,
    input: ScanInputKind = ScanInputKind.WEDGE,
    onInputChange: (ScanInputKind) -> Unit = {},
    beep: Boolean = true,
    onBeepChange: (Boolean) -> Unit = {},
) {
    val state = rememberScanFieldState()
    val log = remember { mutableStateListOf<UiText>() }
    val debug = remember { CameraDebug() }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.scanner_title), style = AppText.sectionTitle)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.scanner_suffix))
            ScanSuffix.entries.forEach { option ->
                FilterChip(
                    selected = option == suffix,
                    onClick = { onSuffixChange(option) },
                    label = { Text(option.label) },
                    modifier = Modifier.testTag("suffix_${option.name}"),
                )
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.scanner_input))
            ScanInputKind.entries.forEach { option ->
                FilterChip(
                    selected = option == input,
                    onClick = { onInputChange(option) },
                    label = { Text(stringResource(option.label())) },
                    modifier = Modifier.testTag("scan_input_${option.name}"),
                )
            }
        }
        if (input == ScanInputKind.CAMERA) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text(stringResource(R.string.scanner_camera_beep), modifier = Modifier.weight(1f))
                Switch(checked = beep, onCheckedChange = onBeepChange, modifier = Modifier.testTag("camera_beep"))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(stringResource(R.string.scanner_camera_zoom))
                CAMERA_ZOOM_CHOICES.forEach { z ->
                    FilterChip(
                        selected = z == debug.zoom,
                        onClick = { debug.zoom = z },
                        label = { Text("${z}×") },
                        modifier = Modifier.testTag("camera_zoom_$z"),
                    )
                }
            }
        }
        CompositionLocalProvider(LocalCameraDebug provides debug.takeIf { input == ScanInputKind.CAMERA }) {
            ScanField(state, suffix, input = input, label = stringResource(R.string.scanner_test_field), acceptAnySuffix = true, onScan = { scan ->
                val matches = when (scan.ending) {
                    ScanEnding.ENTER, ScanEnding.INLINE_NEWLINE -> suffix == ScanSuffix.ENTER
                    ScanEnding.TAB, ScanEnding.INLINE_TAB -> suffix == ScanSuffix.TAB
                    ScanEnding.IME, ScanEnding.CAMERA -> true
                }
                log.add(0, UiText.res(R.string.scan_log, scan.value, scan.value.length, UiText.res(scan.ending.label)))
                if (log.size > 5) log.removeAt(log.lastIndex)
                state.feedback = if (matches) {
                    ScanFeedback.Ok(UiText.res(R.string.scan_read, scan.value))
                } else {
                    ScanFeedback.Warning(UiText.res(R.string.scan_mismatch, UiText.res(scan.ending.label), suffix.label))
                }
            })
        }
        if (input == ScanInputKind.CAMERA) {
            debug.report?.let { Text(it, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("camera_report")) }
        }
        log.forEach { Text(it.asString(), style = MaterialTheme.typography.bodySmall) }
    }
}

/** The zooms the scanner test offers (the camera's default is `CAMERA_ZOOM`). */
private val CAMERA_ZOOM_CHOICES = listOf(1f, 1.5f, 2f, 3f)

private fun ScanInputKind.label(): Int = when (this) {
    ScanInputKind.WEDGE -> R.string.scanner_input_wedge
    ScanInputKind.CAMERA -> R.string.scanner_input_camera
}
