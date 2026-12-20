package com.bakingholic.orderchecker.ui.ops

import androidx.activity.ComponentActivity
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.getBoundsInRoot
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.unit.dp
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * The scanner app's tray (docs/UX.md §1.1, mobile trays): it covers the screen under the shell's
 * top bar, has a title row with ✕ and no size switch, closes on ✕ and Back, and never takes the
 * key focus from the screen's scan field.
 */
@RunWith(RobolectricTestRunner::class)
// API 30: the Newland MT67 runs Android 11. A plain Application: the app's own starts the updater.
@Config(sdk = [30], application = android.app.Application::class)
class TrayPanelTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    /** A shell bar over a screen with a field, and the tray over that screen while [open]. */
    private fun shell(onClose: () -> Unit = {}, open: () -> Boolean = { true }) {
        compose.setContent {
            Column(Modifier.fillMaxSize()) {
                Text("Cari barang", modifier = Modifier.fillMaxWidth().testTag("shell_bar"))
                Box(Modifier.fillMaxSize()) {
                    val focus = remember { FocusRequester() }
                    var text by remember { mutableStateOf("") }
                    BasicTextField(text, { text = it }, modifier = Modifier.focusRequester(focus).testTag("field"))
                    LaunchedEffect(Unit) { focus.requestFocus() }
                    if (open()) {
                        TrayPanel(title = "Synthetic flour 1 kg", onClose = onClose) {
                            Text("📍 L2 Cluster 8 · 201", modifier = Modifier.noKeyFocus().clickable {}.testTag("tray_line"))
                        }
                    }
                }
            }
        }
    }

    @Test
    fun shows_its_title_and_content_with_a_close_button_and_no_size_switch() {
        shell()
        compose.onNodeWithTag("tray_title").assertExists()
        compose.onNodeWithText("Synthetic flour 1 kg").assertExists()
        compose.onNodeWithText("📍 L2 Cluster 8 · 201").assertExists()
        compose.onNodeWithTag("tray_close").assertExists()
        for (label in listOf("Perbesar", "Perkecil", "Expand", "Collapse")) compose.onNodeWithText(label).assertDoesNotExist()
    }

    @Test
    fun the_close_button_closes_it() {
        var closed by mutableIntStateOf(0)
        shell(onClose = { closed++ }, open = { closed == 0 })
        compose.onNodeWithTag("tray_close").performClick()
        compose.waitForIdle()
        assertEquals(1, closed)
        compose.onNodeWithTag("tray").assertDoesNotExist()
    }

    @Test
    fun back_closes_it() {
        var closed by mutableIntStateOf(0)
        shell(onClose = { closed++ }, open = { closed == 0 })
        compose.runOnUiThread { compose.activity.onBackPressedDispatcher.onBackPressed() }
        compose.waitForIdle()
        assertEquals(1, closed)
        compose.onNodeWithTag("tray").assertDoesNotExist()
    }

    @Test
    fun the_shell_top_bar_stays_above_it() {
        shell()
        val bar = compose.onNodeWithTag("shell_bar").getBoundsInRoot()
        val tray = compose.onNodeWithTag("tray").getBoundsInRoot()
        assertTrue("the tray starts under the bar", tray.top >= bar.bottom)
        assertTrue("the bar has height", bar.bottom > 0.dp)
    }

    @Test
    fun the_scan_field_under_it_keeps_the_focus() {
        shell()
        compose.onNodeWithTag("field").assertIsFocused()
        compose.onNodeWithTag("tray_line").performClick()
        compose.onNodeWithTag("field").assertIsFocused()
    }
}
