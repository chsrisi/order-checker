package com.bakingholic.orderchecker.ui.scan.camera

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import com.bakingholic.orderchecker.scan.Scan
import com.bakingholic.orderchecker.scan.ScanEnding
import com.bakingholic.orderchecker.scan.ScanFeedback
import com.bakingholic.orderchecker.scan.ScanGate
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.scan.camera.CodeBox
import com.bakingholic.orderchecker.scan.camera.CodeFormat
import com.bakingholic.orderchecker.scan.camera.SeenCode
import com.bakingholic.orderchecker.ui.ops.TrayPanel
import com.bakingholic.orderchecker.ui.scan.ScanField
import com.bakingholic.orderchecker.ui.scan.ScanFieldState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * The camera views on a camera device (step 23, T23.3; P-319–P-323), with a fake camera: the
 * strip runs, folds, pauses and stops as P-320 says, the sheet closes on a read or ✕, a refused
 * camera shows its state, and a camera read goes through the scan field's own gate.
 */
@RunWith(RobolectricTestRunner::class)
// API 30 like the MT67; a plain Application: the app's own starts the updater.
@Config(sdk = [30], application = android.app.Application::class)
class CameraViewsTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    /** Stands in for CameraX and Android's permission. */
    private class FakeCamera {
        var access by mutableStateOf(CameraAccess.GRANTED)
        var asked = 0
        var run: CameraRun? = null

        val permission = object : CameraPermission {
            override val access: CameraAccess get() = this@FakeCamera.access
            override fun ask() {
                asked++
            }
            override fun openSettings() {}
        }

        val host = CameraHost(
            surface = { run, modifier ->
                this.run = run
                Box(modifier.testTag(if (run.running) "fake_camera_running" else "fake_camera_stopped"))
            },
            permission = { permission },
        )

        /** A code under the aiming line, as the decoder reports it. */
        fun sees(text: String) {
            run!!.onCodes(listOf(SeenCode(text, CodeFormat.CODE_128, CodeBox(0.2f, 0.45f, 0.8f, 0.55f))))
        }
    }

    private val camera = FakeCamera()
    private val scans = mutableListOf<Scan>()
    private var now = 0L
    private val field = ScanFieldState(ScanGate(clock = { now }))

    private fun screen(
        input: ScanInputKind = ScanInputKind.CAMERA,
        presentation: CameraPresentation = CameraPresentation.STRIP,
        enabled: () -> Boolean = { true },
        over: @Composable () -> Unit = {},
    ) {
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host) {
                Box(Modifier.fillMaxSize()) {
                    ScanField(
                        state = field,
                        suffix = ScanSuffix.ENTER,
                        label = "Scan",
                        onScan = { scans += it },
                        enabled = enabled(),
                        input = input,
                        camera = presentation,
                    )
                    over()
                }
            }
        }
    }

    private fun exists(tag: String) = compose.onAllNodes(androidx.compose.ui.test.hasTestTag(tag)).fetchSemanticsNodes().isNotEmpty()

    @Test
    fun `a wedge field shows no camera`() {
        screen(input = ScanInputKind.WEDGE)
        assertTrue(exists("scan_field"))
        assertTrue(!exists("camera_strip") && !exists("scan_camera"))
    }

    @Test
    fun `the strip runs and a read is submitted as a camera scan`() {
        screen()
        compose.onNodeWithTag("fake_camera_running").assertExists()
        compose.onNodeWithTag("camera_aiming_line").assertExists()
        compose.runOnIdle { camera.sees("SPXID0123456789") }
        compose.onNodeWithTag("camera_flash_read").assertExists()
        assertEquals(listOf(Scan("SPXID0123456789", ScanEnding.CAMERA)), scans)
    }

    @Test
    fun `a label kept in view is read once`() {
        screen()
        compose.runOnIdle {
            camera.sees("251219ABCDEF12")
            now += 1_000
            camera.sees("251219ABCDEF12")
        }
        assertEquals(1, scans.size)
    }

    @Test
    fun `the strip folds while the keyboard is open`() {
        screen()
        compose.onNodeWithTag("camera_strip").assertExists()
        compose.onNodeWithTag("scan_field").performClick() // a tap types: the soft keyboard opens
        compose.onNodeWithTag("camera_strip").assertDoesNotExist()
    }

    @Test
    fun `the strip stops under a tray and runs again when it closes`() {
        var open by mutableStateOf(true)
        screen(over = { if (open) TrayPanel(title = "Synthetic flour 1 kg", onClose = { open = false }) { Text("📍 201") } })
        compose.onNodeWithTag("fake_camera_stopped").assertExists()
        compose.onNodeWithTag("tray_close").performClick()
        compose.onNodeWithTag("fake_camera_running").assertExists()
    }

    @Test
    fun `the strip pauses after 20 s without a read and a tap resumes it`() {
        screen()
        compose.mainClock.autoAdvance = false
        compose.mainClock.advanceTimeBy(CAMERA_IDLE_MS - 1_000)
        compose.onNodeWithTag("fake_camera_running").assertExists()
        compose.mainClock.advanceTimeBy(2_000)
        compose.onNodeWithTag("camera_tap_to_scan").assertExists()
        compose.onNodeWithTag("fake_camera_stopped").assertExists()
        compose.mainClock.autoAdvance = true
        compose.onNodeWithTag("camera_tap_to_scan").performClick()
        compose.onNodeWithTag("fake_camera_running").assertExists()
    }

    @Test
    fun `a refused camera shows why, and the field still types`() {
        camera.access = CameraAccess.DENIED
        screen()
        compose.onNodeWithTag("camera_denied").assertExists()
        compose.onNodeWithTag("camera_settings").assertExists()
        compose.onNodeWithTag("scan_field").assertExists()
        assertTrue(!exists("fake_camera_running"))
    }

    @Test
    fun `the camera is asked for when the strip first opens`() {
        camera.access = CameraAccess.ASK
        screen()
        compose.onNodeWithTag("camera_ask").assertExists()
        compose.runOnIdle { assertEquals(1, camera.asked) }
    }

    @Test
    fun `the sheet closes on a read and submits it`() {
        screen(presentation = CameraPresentation.SHEET)
        assertTrue(!exists("camera_strip"))
        compose.onNodeWithTag("scan_camera").performClick()
        compose.onNodeWithTag("camera_sheet").assertExists()
        compose.runOnIdle { camera.sees("ITEM-0042") }
        compose.onNodeWithTag("camera_sheet").assertDoesNotExist()
        assertEquals(listOf(Scan("ITEM-0042", ScanEnding.CAMERA)), scans)
    }

    @Test
    fun `the sheet closes on the close button without a read`() {
        screen(presentation = CameraPresentation.SHEET)
        compose.onNodeWithTag("scan_camera").performClick()
        compose.onNodeWithTag("camera_close").performClick()
        compose.onNodeWithTag("camera_sheet").assertDoesNotExist()
        assertTrue(scans.isEmpty())
    }

    @Test
    fun `a camera read while saving is refused like a wedge scan`() {
        screen(enabled = { false })
        compose.runOnIdle { camera.sees("SPXID0123456789") }
        compose.onNodeWithTag("camera_flash_refused").assertExists()
        compose.runOnIdle {
            assertTrue(scans.isEmpty())
            assertTrue(field.feedback is ScanFeedback.Warning)
        }
    }

    @Test
    fun `camera reads pass the field's gate`() {
        screen(presentation = CameraPresentation.SHEET)
        fun readInSheet(value: String) {
            compose.onNodeWithTag("scan_camera").performClick()
            compose.runOnIdle { camera.sees(value) }
            compose.onNodeWithTag("camera_sheet").assertDoesNotExist()
        }
        readInSheet("SPX1")
        now += 100 // the same value again within the gate's 300 ms: a double read, dropped
        readInSheet("SPX1")
        now += 1_000 // later: a real rescan
        readInSheet("SPX1")
        assertEquals(2, scans.size)
    }
}
