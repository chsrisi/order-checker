package com.bakingholic.orderchecker.ui.ops

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.ui.AppText
import com.bakingholic.orderchecker.ui.scan.camera.CoversCamera

/**
 * The scanner app's tray (docs/UX.md §1.1, mobile trays): one item or location opened from a
 * screen. Place it over the screen's content, last in a full-size `Box`: it fills that area, so
 * the shell's top bar (back, title, worker) stays visible, while nothing of the screen (its
 * field, its list) shows. A title row with ✕, then [content], scrolling; no size switch.
 *
 * It is not a modal: nothing in it takes key focus, so the screen's scan field underneath keeps
 * the scanner's keystrokes and a new scan can replace what the tray shows. Back closes it.
 */
@Composable
fun TrayPanel(title: String, onClose: () -> Unit, modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    BackHandler(onBack = onClose)
    // A camera strip under the tray stops while it is shown (step 23, P-320).
    CoversCamera()
    Surface(modifier = modifier.fillMaxSize().testTag("tray")) {
        Column(Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    title,
                    style = AppText.cardTitle,
                    modifier = Modifier.weight(1f).testTag("tray_title"),
                )
                IconButton(onClick = onClose, modifier = Modifier.noKeyFocus().testTag("tray_close")) {
                    Icon(painterResource(R.drawable.ic_close), contentDescription = stringResource(R.string.action_close), modifier = Modifier.size(24.dp))
                }
            }
            HorizontalDivider()
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(top = 8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
                content = content,
            )
        }
    }
}
