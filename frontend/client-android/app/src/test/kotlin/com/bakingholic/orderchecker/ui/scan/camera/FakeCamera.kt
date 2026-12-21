package com.bakingholic.orderchecker.ui.scan.camera

import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.testTag
import com.bakingholic.orderchecker.scan.camera.CodeBox
import com.bakingholic.orderchecker.scan.camera.CodeFormat
import com.bakingholic.orderchecker.scan.camera.SeenCode

/** Stands in for CameraX and Android's permission. */
internal class FakeCamera {
    var access by mutableStateOf(CameraAccess.GRANTED)
    var asked = 0
    var run: CameraRun? = null

    /** The scanner test's readout as the surface sees it (null on every other screen). */
    var debug: CameraDebug? = null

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
            debug = LocalCameraDebug.current
            Box(modifier.testTag(if (run.running) "fake_camera_running" else "fake_camera_stopped"))
        },
        permission = { permission },
    )

    /** A code under the aiming line, as the decoder reports it. */
    fun sees(text: String) {
        run!!.onCodes(listOf(SeenCode(text, CodeFormat.CODE_128, CodeBox(0.2f, 0.45f, 0.8f, 0.55f))))
    }
}
