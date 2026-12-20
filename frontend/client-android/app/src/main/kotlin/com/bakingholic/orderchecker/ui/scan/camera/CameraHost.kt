package com.bakingholic.orderchecker.ui.scan.camera

import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.scan.camera.CAMERA_ZOOM
import com.bakingholic.orderchecker.scan.camera.SeenCode

/**
 * How a [com.bakingholic.orderchecker.ui.scan.ScanField] shows the camera on a camera device
 * (step 23, P-319): a viewfinder strip above the field, or a camera button that opens a full
 * screen sheet. On a wedge device the field is exactly as before.
 */
enum class CameraPresentation { STRIP, SHEET }

/** Whether the app may use the camera (P-323). */
enum class CameraAccess {
    /** Not granted, not refused yet: the view asks when it first opens. */
    ASK,
    GRANTED,

    /** Refused: *Camera not allowed* and a button to the app's Android settings. */
    DENIED,
}

/** The camera permission as the views see it. */
@Stable
interface CameraPermission {
    val access: CameraAccess

    /** Shows Android's permission dialog. */
    fun ask()

    /** Opens the app's page in Android's settings, where a refused permission is turned back on. */
    fun openSettings()
}

/**
 * One request to the camera: run it while [running], with the torch on while [torch], and pass
 * every analysed frame's codes to [onCodes] (main thread). While not running the surface keeps
 * the last frame it showed.
 */
class CameraRun(val running: Boolean, val torch: Boolean, val onCodes: (List<SeenCode>) -> Unit)

/**
 * The Android side of the camera views: the camera surface and the permission. The app uses
 * CameraX ([CameraHost.Real]); the Compose UI tests swap in a fake, since Robolectric has no
 * camera.
 */
class CameraHost(
    val surface: @Composable (run: CameraRun, modifier: Modifier) -> Unit,
    val permission: @Composable () -> CameraPermission,
) {
    companion object {
        val Real = CameraHost(
            surface = { run, modifier -> CameraXSurface(run, modifier) },
            permission = { rememberCameraPermission() },
        )
    }
}

val LocalCameraHost = staticCompositionLocalOf { CameraHost.Real }

/**
 * The hidden scanner test's camera readout (P-317): while provided, the camera uses [zoom] and
 * writes [report] (`frameReport`) for each analysed frame. Elsewhere it is null.
 */
@Stable
class CameraDebug {
    var zoom by mutableFloatStateOf(CAMERA_ZOOM)
    var report by mutableStateOf<String?>(null)
}

val LocalCameraDebug = staticCompositionLocalOf<CameraDebug?> { null }

/** This device's scan input (hidden settings or pushed from the console, P-324). */
val LocalScanInput = compositionLocalOf { ScanInputKind.WEDGE }

/** *Camera beep* (hidden settings, P-322): a short tone on each camera read. On by default. */
val LocalCameraBeep = compositionLocalOf { true }

/**
 * Things over the screen that hide a strip (P-320): a [com.bakingholic.orderchecker.ui.ops.TrayPanel]
 * registers here with [CoversCamera], and the strip stops its camera while any is shown.
 */
@Stable
class CameraCovers {
    var count by mutableIntStateOf(0)
        private set

    val covered: Boolean get() = count > 0

    internal fun add() {
        count++
    }

    internal fun remove() {
        count--
    }
}

val LocalCameraCovers = staticCompositionLocalOf { CameraCovers() }

/** Call from a composable that covers the screen (a tray): strips stop their camera while it is shown. */
@Composable
fun CoversCamera() {
    val covers = LocalCameraCovers.current
    DisposableEffect(covers) {
        covers.add()
        onDispose { covers.remove() }
    }
}
