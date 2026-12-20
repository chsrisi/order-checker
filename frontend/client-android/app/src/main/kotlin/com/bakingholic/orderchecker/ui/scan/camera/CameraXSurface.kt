package com.bakingholic.orderchecker.ui.scan.camera

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Matrix
import android.net.Uri
import android.provider.Settings
import android.util.Rational
import android.util.Size
import android.view.Surface
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.compose.CameraXViewfinder
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.SurfaceOrientedMeteringPointFactory
import androidx.camera.core.SurfaceRequest
import androidx.camera.core.UseCase
import androidx.camera.core.UseCaseGroup
import androidx.camera.core.ViewPort
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.lifecycle.awaitInstance
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.IntSize
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.bakingholic.orderchecker.scan.camera.ANALYSIS_LONG
import com.bakingholic.orderchecker.scan.camera.ANALYSIS_SHORT
import com.bakingholic.orderchecker.scan.camera.BarcodeDecoder
import com.bakingholic.orderchecker.scan.camera.CAMERA_ZOOM
import com.bakingholic.orderchecker.scan.camera.SeenCode
import com.bakingholic.orderchecker.scan.camera.ZxingDecoder
import com.bakingholic.orderchecker.scan.camera.cameraZoom
import com.bakingholic.orderchecker.scan.camera.frameReport
import com.bakingholic.orderchecker.scan.camera.upright
import java.util.concurrent.TimeUnit
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull

/**
 * The CameraX camera behind a strip or a sheet (P-317): a preview and an analysis at about
 * 1920×1080, cropped alike to what the view shows (a `ViewPort` of the view's shape), so the
 * aiming line is the middle of both, at [CAMERA_ZOOM]. It focuses on the aiming line when it
 * starts and on a tap. Bound to the screen's lifecycle: Android stops it when the app leaves the
 * screen.
 */
@Composable
internal fun CameraXSurface(run: CameraRun, modifier: Modifier) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val rotation = LocalView.current.display?.rotation ?: Surface.ROTATION_0
    val engine = remember { CameraEngine(context) }
    var request by remember { mutableStateOf<SurfaceRequest?>(null) }
    var lastFrame by remember { mutableStateOf<ImageBitmap?>(null) }
    var size by remember { mutableStateOf(IntSize.Zero) }
    val onCodes by rememberUpdatedState(run.onCodes)
    val debug = LocalCameraDebug.current
    val zoom = debug?.zoom ?: CAMERA_ZOOM

    DisposableEffect(engine) { onDispose { engine.close() } }
    LaunchedEffect(run.running, size, rotation) {
        if (!run.running || size.width == 0 || size.height == 0) {
            engine.stop()?.let { lastFrame = it.asImageBitmap() }
            request = null
            return@LaunchedEffect
        }
        lastFrame = null
        engine.start(owner, size, rotation, onRequest = { request = it }, onCodes = { onCodes(it) }, onReport = debug?.let { d -> { d.report = it } })
    }
    LaunchedEffect(run.torch, request) { engine.torch(run.torch) }
    LaunchedEffect(zoom, request) { engine.zoom(zoom) }

    Box(
        modifier
            .onSizeChanged { size = it }
            // A tap focuses on the aiming line again (the label moved nearer or farther).
            .pointerInput(engine) { detectTapGestures { engine.focus() } },
    ) {
        request?.let { CameraXViewfinder(surfaceRequest = it, modifier = Modifier.fillMaxSize()) }
        lastFrame?.let { Image(it, contentDescription = null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize()) }
    }
}

/** One camera session: binds and unbinds the use cases and decodes frames on one thread. */
private class CameraEngine(private val context: Context) {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private val decoder: BarcodeDecoder by lazy { ZxingDecoder() }
    private var provider: ProcessCameraProvider? = null
    private var useCases: List<UseCase> = emptyList()
    private var camera: Camera? = null
    private val grab = AtomicBoolean(false)

    @Volatile private var grabbed: Bitmap? = null

    suspend fun start(
        owner: LifecycleOwner,
        size: IntSize,
        rotation: Int,
        onRequest: (SurfaceRequest) -> Unit,
        onCodes: (List<SeenCode>) -> Unit,
        onReport: ((String) -> Unit)? = null,
    ) {
        val p = provider ?: ProcessCameraProvider.awaitInstance(context).also { provider = it }
        unbind()
        val main = ContextCompat.getMainExecutor(context)
        val preview = Preview.Builder().build().apply { setSurfaceProvider(main) { onRequest(it) } }
        val analysis = ImageAnalysis.Builder()
            .setResolutionSelector(
                ResolutionSelector.Builder()
                    .setResolutionStrategy(ResolutionStrategy(Size(ANALYSIS_LONG, ANALYSIS_SHORT), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER))
                    .build(),
            )
            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
            .build()
        analysis.setAnalyzer(executor) { image ->
            image.use {
                if (grab.getAndSet(false)) grabbed = runCatching { it.uprightBitmap() }.getOrNull()
                val started = System.nanoTime()
                val codes = runCatching { decoder.decode(it) }.getOrDefault(emptyList())
                main.execute { onCodes(codes) }
                if (onReport != null) {
                    val ms = (System.nanoTime() - started) / 1_000_000
                    val (w, h) = upright(it.cropRect.width(), it.cropRect.height(), it.imageInfo.rotationDegrees)
                    val report = frameReport(w, h, ms, camera?.cameraInfo?.zoomState?.value?.zoomRatio ?: 1f, codes)
                    main.execute { onReport(report) }
                }
            }
        }
        val group = UseCaseGroup.Builder()
            .setViewPort(ViewPort.Builder(Rational(size.width, size.height), rotation).build())
            .addUseCase(preview)
            .addUseCase(analysis)
            .build()
        useCases = listOf(preview, analysis)
        camera = runCatching { p.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, group) }.getOrNull()
        focus()
    }

    /** Zooms to [target], or as near as the camera goes. */
    fun zoom(target: Float) {
        val c = camera ?: return
        val state = c.cameraInfo.zoomState.value
        c.cameraControl.setZoomRatio(cameraZoom(target, state?.minZoomRatio, state?.maxZoomRatio))
    }

    /**
     * Focuses (and meters) on the frame's centre, the aiming line, for 3 s; then the camera's
     * own continuous focus takes over again. Cheap autofocus otherwise picks the background.
     */
    fun focus() {
        val c = camera ?: return
        val point = SurfaceOrientedMeteringPointFactory(1f, 1f).createPoint(0.5f, 0.5f)
        val action = FocusMeteringAction.Builder(point, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE)
            .setAutoCancelDuration(3, TimeUnit.SECONDS)
            .build()
        if (c.cameraInfo.isFocusMeteringSupported(action)) c.cameraControl.startFocusAndMetering(action)
    }

    fun torch(on: Boolean) {
        camera?.takeIf { it.cameraInfo.hasFlashUnit() }?.cameraControl?.enableTorch(on)
    }

    /** Stops the camera and returns its last frame, to keep on the screen (P-320). */
    suspend fun stop(): Bitmap? {
        if (useCases.isEmpty()) return null
        grabbed = null
        grab.set(true)
        val frame = withTimeoutOrNull(300) {
            while (grabbed == null) delay(20)
            grabbed
        }
        unbind()
        return frame
    }

    private fun unbind() {
        if (useCases.isNotEmpty()) provider?.unbind(*useCases.toTypedArray())
        useCases = emptyList()
        camera = null
    }

    fun close() {
        unbind()
        executor.shutdown()
    }
}

/** The frame's visible part (the view port's crop), turned upright. */
private fun ImageProxy.uprightBitmap(): Bitmap {
    val full = toBitmap()
    val c = cropRect
    val matrix = Matrix().apply { postRotate(imageInfo.rotationDegrees.toFloat()) }
    return Bitmap.createBitmap(full, c.left, c.top, c.width(), c.height(), matrix, true)
}

/** The camera permission through Android's dialog (P-323). */
private class AndroidCameraPermission(private val context: Context) : CameraPermission {
    /** Set by [rememberCameraPermission] to the composition's launcher. */
    var launch: () -> Unit = {}

    override var access by mutableStateOf(initial(context))

    fun refresh() {
        if (granted(context)) access = CameraAccess.GRANTED
    }

    fun answered(ok: Boolean) {
        asked = true
        access = if (ok) CameraAccess.GRANTED else CameraAccess.DENIED
    }

    override fun ask() = launch()

    override fun openSettings() {
        context.startActivity(
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }

    companion object {
        /** Asked once since the app started: later views show the refusal instead of asking again. */
        private var asked = false

        fun granted(context: Context) =
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

        fun initial(context: Context) = when {
            granted(context) -> CameraAccess.GRANTED
            asked -> CameraAccess.DENIED
            else -> CameraAccess.ASK
        }
    }
}

@Composable
internal fun rememberCameraPermission(): CameraPermission {
    val context = LocalContext.current
    val permission = remember(context) { AndroidCameraPermission(context) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { permission.answered(it) }
    permission.launch = { launcher.launch(Manifest.permission.CAMERA) }
    // Back from Android's settings with the permission turned on.
    LifecycleResumeEffect(permission) {
        permission.refresh()
        onPauseOrDispose { }
    }
    return permission
}
