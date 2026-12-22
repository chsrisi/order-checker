package com.bakingholic.orderchecker.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.bakingholic.orderchecker.ops.LineState
import com.bakingholic.orderchecker.ops.OrderState

/**
 * The scanner app's colours and text styles (docs/CODE_RULES.md §2.4): one name per role, so
 * the same thing looks the same on every screen. Use these, or `MaterialTheme`, never a literal
 * `Color(0x…)` or `fontSize` in a screen.
 */
object AppColors {
    /** Done: saved, picked exactly, a count that matched. */
    val ok = Color(0xFF2E7D32)

    /** Partly done or in progress; a warning under the scan field. */
    val warning = Color(0xFFB26A00)

    /** The scanning accent: the Submit button, and a scan still queued. */
    val accent = Color(0xFFB45309)

    /** A neutral line (a label already scanned). */
    val muted = Color(0xFF616161)

    /** The connection banner: a notice, not an error. */
    val bannerBackground = Color(0xFFFFE0A3)
    val bannerText = Color(0xFF3D2B00)

    /** The camera views (step 23): the frame behind the picture, a dimmed picture, and what sits on it. */
    val cameraBackground = Color(0xFF000000)
    val cameraScrim = Color(0x99000000)
    val onCamera = Color(0xFFFFFFFF)

    /** The torch button while the torch is on. */
    val torchOn = Color(0xFFFFD54F)
}

/** An order's picking state, as Picking and Tasks colour it (the console's `ORDER_STATE_TAG`). */
@Composable
fun orderStateColor(state: OrderState): Color = when (state) {
    OrderState.DONE -> AppColors.ok
    OrderState.PARTIAL -> AppColors.warning
    OrderState.EXTRA -> MaterialTheme.colorScheme.error
    OrderState.NOT_STARTED -> MaterialTheme.colorScheme.onSurfaceVariant
}

/** One line's picked / required (the console's `LINE_STATE_TAG`). */
@Composable
fun lineStateColor(state: LineState): Color = when (state) {
    LineState.DONE -> AppColors.ok
    LineState.PARTIAL -> AppColors.warning
    LineState.OVER -> MaterialTheme.colorScheme.error
    LineState.NONE -> MaterialTheme.colorScheme.onSurfaceVariant
}

/** Text roles. A screen picks the role, not a size. */
object AppText {
    /** A screen's own heading (Settings, the login wait). */
    val screenTitle: TextStyle @Composable get() = MaterialTheme.typography.headlineSmall

    /** A section of a screen (Enroll, Known workers, the scanner test). */
    val sectionTitle: TextStyle @Composable get() = MaterialTheme.typography.titleMedium

    /** The head of a card or a tray: an order code, a task, the tray's title row. */
    val cardTitle: TextStyle @Composable get() = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.SemiBold)

    /** A SKU, a sub-heading, a total. */
    val label: TextStyle @Composable get() = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.SemiBold)

    /** Secondary lines: an item's name under its SKU, hints, quantities per item. */
    val note: TextStyle @Composable get() = MaterialTheme.typography.bodySmall

    /** A Home menu button (sized to be read at arm's length on the MT67). */
    val homeButton = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
}
