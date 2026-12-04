package com.bakingholic.orderchecker.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.core.asString
import com.bakingholic.orderchecker.device.EnrollResult

/**
 * Hidden settings → Enroll by QR (T8.3, DC5/DC12): one field for both the keyboard-wedge
 * scanner (it types the QR text and Enter) and a code typed from the console's screen. The
 * camera reader plugs in here later.
 */
@Composable
fun EnrollSection(onEnroll: (String, (EnrollResult) -> Unit) -> Unit) {
    var input by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf<UiText?>(null) }
    var ok by remember { mutableStateOf(false) }
    fun submit() {
        if (busy || input.isBlank()) return
        busy = true
        result = UiText.res(R.string.enroll_working)
        onEnroll(input) { r ->
            busy = false
            ok = r is EnrollResult.Enrolled
            result = when (r) {
                is EnrollResult.Enrolled -> UiText.res(R.string.enroll_done)
                is EnrollResult.Failed -> r.message
            }
            if (ok) input = ""
        }
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.enroll_title), style = MaterialTheme.typography.titleMedium)
        Text(stringResource(R.string.enroll_hint), style = MaterialTheme.typography.bodySmall)
        OutlinedTextField(
            value = input,
            onValueChange = { input = it },
            label = { Text(stringResource(R.string.enroll_field)) },
            singleLine = true,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { submit() }),
            modifier = Modifier.fillMaxWidth().testTag("enroll_input"),
        )
        OutlinedButton(onClick = { submit() }, enabled = !busy, modifier = Modifier.testTag("enroll")) {
            Text(stringResource(R.string.enroll_action))
        }
        result?.let {
            Text(it.asString(), color = if (ok || busy) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.error)
        }
    }
}
