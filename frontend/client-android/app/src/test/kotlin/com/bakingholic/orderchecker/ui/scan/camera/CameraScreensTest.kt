package com.bakingholic.orderchecker.ui.scan.camera

import android.view.ViewGroup
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.getBoundsInRoot
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.unit.dp
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import com.bakingholic.orderchecker.appFrame
import com.bakingholic.orderchecker.device.EnrollResult
import com.bakingholic.orderchecker.scan.Scan
import com.bakingholic.orderchecker.scan.ScanEnding
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.ui.EnrollSection
import com.bakingholic.orderchecker.ui.scan.ScanField
import com.bakingholic.orderchecker.ui.scan.ScanFieldState
import com.bakingholic.orderchecker.ui.scan.ScanFieldStrip
import com.bakingholic.orderchecker.ui.scan.ScannerTest
import androidx.compose.ui.test.assertTextEquals
import com.bakingholic.orderchecker.scan.camera.CAMERA_ZOOM
import com.bakingholic.orderchecker.ui.scan.rememberScanFieldState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * Step 23's screens around the scan field (T23.4, T23.5): the hidden settings' scan input and
 * beep, a strip placed by the screen above a row, the frame that keeps a primary action above
 * the soft keyboard, and enrollment by camera. The camera is [FakeCamera].
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [30], application = android.app.Application::class)
class CameraScreensTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    private val camera = FakeCamera()

    private fun exists(tag: String) = compose.onAllNodes(hasTestTag(tag)).fetchSemanticsNodes().isNotEmpty()

    // T23.4: hidden settings → Scanner

    @Test
    fun `the scanner test switches the scan input and shows the beep only on the camera`() {
        val chosen = mutableListOf<ScanInputKind>()
        var input by mutableStateOf(ScanInputKind.WEDGE)
        var beep by mutableStateOf(true)
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host) {
                ScannerTest(ScanSuffix.ENTER, {}, input, { chosen += it; input = it }, beep, { beep = it })
            }
        }
        assertTrue(!exists("camera_beep") && !exists("camera_strip"))
        compose.onNodeWithTag("scan_input_CAMERA").performClick()
        assertEquals(listOf(ScanInputKind.CAMERA), chosen)
        compose.onNodeWithTag("camera_strip").assertExists() // the test field reads from the camera
        compose.onNodeWithTag("camera_beep").performClick()
        compose.runOnIdle { assertEquals(false, beep) }
        compose.onNodeWithTag("scan_input_WEDGE").performClick()
        assertTrue(!exists("camera_beep") && !exists("camera_strip"))
    }

    @Test
    fun `the scanner test gives the camera its zoom and shows each frame's report`() {
        var input by mutableStateOf(ScanInputKind.CAMERA)
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host) {
                ScannerTest(ScanSuffix.ENTER, {}, input, { input = it })
            }
        }
        compose.runOnIdle { assertEquals(CAMERA_ZOOM, camera.debug!!.zoom) }
        compose.onNodeWithTag("camera_zoom_1.5").performClick()
        compose.runOnIdle {
            assertEquals(1.5f, camera.debug!!.zoom)
            camera.debug!!.report = "1080×324 · 40 ms · 1.5×"
        }
        compose.onNodeWithTag("camera_report").assertTextEquals("1080×324 · 40 ms · 1.5×")
        input = ScanInputKind.WEDGE
        compose.runOnIdle { assertTrue(!exists("camera_zoom_2.0") && !exists("camera_report")) }
    }

    @Test
    fun `a strip on a working screen has no readout`() {
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host) {
                ScanField(rememberScanFieldState(), ScanSuffix.ENTER, label = "SKU", input = ScanInputKind.CAMERA, onScan = {})
            }
        }
        compose.runOnIdle { assertEquals(null, camera.debug) }
    }

    // T23.4: Tasks places the strip above its SKU and quantity row (P-320)

    @Test
    fun `a strip placed by the screen reads into its field`() {
        val scans = mutableListOf<Scan>()
        val field = ScanFieldState()
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host, LocalScanInput provides ScanInputKind.CAMERA) {
                Column {
                    ScanFieldStrip(field)
                    Row {
                        ScanField(field, ScanSuffix.ENTER, "SKU", onScan = { scans += it }, stripHere = false, modifier = Modifier.weight(2f))
                        OutlinedTextField("1", {}, modifier = Modifier.weight(1f))
                    }
                }
            }
        }
        assertEquals(1, compose.onAllNodes(hasTestTag("camera_strip")).fetchSemanticsNodes().size)
        compose.runOnIdle { camera.sees("SKU-001") }
        compose.onNodeWithTag("camera_flash_read").assertExists()
        assertEquals(listOf(Scan("SKU-001", ScanEnding.CAMERA)), scans)
    }

    @Test
    fun `a placed strip shows nothing on a wedge device`() {
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host, LocalScanInput provides ScanInputKind.WEDGE) {
                ScanFieldStrip(ScanFieldState())
            }
        }
        assertTrue(!exists("camera_strip"))
    }

    // T23.4: the primary action stays above the open keyboard (edge-to-edge, Android 15+)

    @Test
    fun `the app frame keeps a screen's primary action above the soft keyboard`() {
        compose.setContent {
            Box(Modifier.fillMaxSize().appFrame()) {
                Button(onClick = {}, modifier = Modifier.align(Alignment.BottomCenter).testTag("primary")) { Text("Submit") }
            }
        }
        val rootHeight = compose.onRoot().getBoundsInRoot().bottom
        val keyboard = 300.dp
        compose.runOnUiThread {
            // What Android 15 does for a targetSdk 35+ app: an edge-to-edge window that gets the
            // keyboard as an inset instead of shrinking.
            WindowCompat.setDecorFitsSystemWindows(compose.activity.window, false)
            val view = compose.activity.findViewById<ViewGroup>(android.R.id.content).getChildAt(0)
            val px = (keyboard.value * view.resources.displayMetrics.density).toInt()
            val insets = WindowInsetsCompat.Builder()
                .setInsets(WindowInsetsCompat.Type.ime(), Insets.of(0, 0, 0, px))
                .setVisible(WindowInsetsCompat.Type.ime(), true)
                .build()
            ViewCompat.dispatchApplyWindowInsets(view, insets)
        }
        compose.waitForIdle()
        val bottom = compose.onNodeWithTag("primary").getBoundsInRoot().bottom
        assertTrue("primary action ends at $bottom, keyboard starts at ${rootHeight - keyboard}", bottom <= rootHeight - keyboard)
    }

    // T23.5: enrollment by camera (P-325)

    private val enrolled = mutableListOf<String>()

    private var hasCamera by mutableStateOf(true)

    private fun enroll() {
        compose.setContent {
            CompositionLocalProvider(LocalCameraHost provides camera.host) {
                EnrollSection(onEnroll = { raw, done -> enrolled += raw; done(EnrollResult.Enrolled("d1")) }, hasCamera = hasCamera)
            }
        }
    }

    @Test
    fun `the enrollment camera button shows only on a device with a camera`() {
        hasCamera = false
        enroll()
        assertTrue(!exists("enroll_camera"))
        compose.runOnIdle { hasCamera = true }
        compose.onNodeWithTag("enroll_camera").assertExists()
    }

    @Test
    fun `the enrollment camera refuses a label and takes the console's QR`() {
        enroll()
        compose.onNodeWithTag("enroll_camera").performClick()
        compose.onNodeWithTag("camera_sheet").assertExists()
        compose.runOnIdle { camera.sees("SPXID0123456789") }
        compose.onNodeWithTag("camera_refusal").assertExists() // the sheet stays open with a line
        compose.onNodeWithTag("camera_sheet").assertExists()
        assertTrue(enrolled.isEmpty())
        val qr = "oc-enroll:1:https://api.example.com:ABCD1234"
        compose.runOnIdle { camera.sees(qr) }
        compose.waitForIdle()
        assertTrue(!exists("camera_sheet"))
        assertEquals(listOf(qr), enrolled)
    }
}
