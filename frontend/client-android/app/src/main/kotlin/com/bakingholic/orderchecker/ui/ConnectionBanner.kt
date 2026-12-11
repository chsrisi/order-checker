package com.bakingholic.orderchecker.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.ws.WsClient
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.transformLatest
import kotlinx.coroutines.delay

/** How long live updates must be down, on Home, before the banner appears (T6.15f, Q3). */
const val CONNECTION_BANNER_GRACE_MILLIS = 5_000L

/**
 * Whether to show the connection banner: true once live updates have been down for [graceMillis]
 * while [onHome]; false at once when they are back or Home is left. The timer keys on "not
 * connected", so the CONNECTING / DISCONNECTED cycle of the retries does not restart it.
 */
fun connectionBannerVisible(
    ws: Flow<WsClient.State>,
    onHome: Flow<Boolean>,
    graceMillis: Long = CONNECTION_BANNER_GRACE_MILLIS,
): Flow<Boolean> = combine(ws, onHome) { state, home -> home && state != WsClient.State.CONNECTED }
    .distinctUntilChanged()
    .transformLatest { down ->
        if (down) {
            delay(graceMillis)
            emit(true)
        } else {
            emit(false)
        }
    }
    .distinctUntilChanged()

/** A slim amber strip, not an error: scanning keeps working, the lists may be stale. */
@Composable
fun ConnectionBanner(visible: Boolean) {
    if (!visible) return
    Surface(color = Color(0xFFFFE0A3), modifier = Modifier.fillMaxWidth().testTag("connection_banner")) {
        Box(Modifier.heightIn(min = 40.dp).padding(horizontal = 12.dp, vertical = 6.dp), contentAlignment = Alignment.CenterStart) {
            Text(
                stringResource(R.string.connection_banner),
                style = MaterialTheme.typography.bodySmall,
                color = Color(0xFF3D2B00),
            )
        }
    }
}
