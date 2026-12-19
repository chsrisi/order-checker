package com.bakingholic.orderchecker.ui.scan

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.ui.AppText

/**
 * Hidden-settings section: pick the wedge suffix and see what the scanner actually sends. It
 * accepts any suffix so the device-day check (archive/V2_DEVICE_DAY_TODO §E) can read it off the screen.
 */
@Composable
fun ScannerTest(suffix: ScanSuffix, onSuffixChange: (ScanSuffix) -> Unit) {
    val state = rememberScanFieldState()
    val log = remember { mutableStateListOf<UiText>() }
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
        ScanField(state, suffix, label = stringResource(R.string.scanner_test_field), acceptAnySuffix = true, onScan = { scan ->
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
        log.forEach { Text(it.asString(), style = MaterialTheme.typography.bodySmall) }
    }
}
