package com.bakingholic.orderchecker.ui.scan.camera

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconToggleButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.core.asString
import com.bakingholic.orderchecker.scan.camera.CameraRepeatRule
import com.bakingholic.orderchecker.scan.camera.chooseAimed
import com.bakingholic.orderchecker.ui.AppColors
import com.bakingholic.orderchecker.ui.AppText
import com.bakingholic.orderchecker.ui.ops.noKeyFocus
import kotlinx.coroutines.delay

/** How the frame answers a camera read (P-322): green when taken, orange when refused. */
enum class CameraFlash { NONE, READ, REFUSED }

/** The strip's idle pause (delta Q7): the camera stops after this long without a read. */
const val CAMERA_IDLE_MS = 20_000L

/**
 * The viewfinder strip above a scan field (P-320): 30 % of the screen's height (at least 160 dp),
 * the aiming line across its middle, torch and pause buttons. A code under the line is passed to
 * [onRead] once (spec F2: not again while it stays in view, nor within 2 s). The camera stops
 * after [idleMs] without a read and the strip keeps its last frame with *Tap to scan*; it also
 * stops while [folded] (the soft keyboard is open: the strip isn't drawn), while a tray or a
 * dialog covers the screen, and while the app isn't resumed.
 */
@Composable
fun CameraStrip(
    onRead: (String) -> Unit,
    flash: CameraFlash,
    folded: Boolean,
    modifier: Modifier = Modifier,
    idleMs: Long = CAMERA_IDLE_MS,
) {
    if (folded) return
    val host = LocalCameraHost.current
    val permission = host.permission()
    val covered = LocalCameraCovers.current.covered
    // A dialog is its own window: the screen's window loses the focus while one is open.
    val windowFocused = LocalWindowInfo.current.isWindowFocused
    var resumed by remember { mutableStateOf(false) }
    LifecycleResumeEffect(Unit) {
        resumed = true
        onPauseOrDispose { resumed = false }
    }
    var paused by remember { mutableStateOf(false) }
    var torch by remember { mutableStateOf(false) }
    var reads by remember { mutableIntStateOf(0) }
    val rule = remember { CameraRepeatRule() }
    val read by rememberUpdatedState(onRead)
    val granted = permission.access == CameraAccess.GRANTED
    val running = granted && !paused && !covered && windowFocused && resumed

    LaunchedEffect(Unit) { if (permission.access == CameraAccess.ASK) permission.ask() }
    LaunchedEffect(running, reads) {
        if (running) {
            delay(idleMs)
            paused = true
            torch = false
        }
    }

    val window = LocalWindowInfo.current.containerSize.height
    val height = with(LocalDensity.current) { (window * 0.3f).toDp() }.coerceAtLeast(160.dp)
    CameraFrame(flash, modifier.fillMaxWidth().height(height).testTag("camera_strip")) {
        if (!granted) {
            AccessPanel(permission)
            return@CameraFrame
        }
        host.surface(
            CameraRun(running = running, torch = torch && running) { codes ->
                rule.accept(chooseAimed(codes)?.text)?.let {
                    reads++
                    read(it)
                }
            },
            Modifier.fillMaxSize(),
        )
        AimingLine()
        if (paused) {
            Box(
                Modifier
                    .fillMaxSize()
                    .background(AppColors.cameraScrim)
                    .noKeyFocus()
                    .clickable {
                        rule.reset()
                        paused = false
                    }
                    .testTag("camera_tap_to_scan"),
                contentAlignment = Alignment.Center,
            ) { Text(stringResource(R.string.camera_tap_to_scan), color = AppColors.onCamera, style = AppText.cardTitle) }
        } else {
            Row(Modifier.align(Alignment.TopEnd).padding(4.dp)) {
                TorchButton(torch) { torch = it }
                IconButton(onClick = { paused = true; torch = false }, modifier = Modifier.noKeyFocus().testTag("camera_pause")) {
                    Icon(painterResource(R.drawable.ic_pause), contentDescription = stringResource(R.string.camera_pause), tint = AppColors.onCamera)
                }
            }
        }
    }
}

/**
 * The full-screen camera (P-321), opened from a field's camera button. The first code under the
 * aiming line goes to [onRead], which closes it; ✕ or Back calls [onClose] without a read.
 * [check] refuses a value with a line and keeps the sheet open (enrollment, P-325).
 */
@Composable
fun CameraSheet(onRead: (String) -> Unit, onClose: () -> Unit, check: (String) -> UiText? = { null }) {
    Dialog(onDismissRequest = onClose, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        val host = LocalCameraHost.current
        val permission = host.permission()
        var torch by remember { mutableStateOf(false) }
        var done by remember { mutableStateOf(false) }
        var refusal by remember { mutableStateOf<UiText?>(null) }
        var refused by remember { mutableStateOf<String?>(null) }
        val read by rememberUpdatedState(onRead)
        LaunchedEffect(Unit) { if (permission.access == CameraAccess.ASK) permission.ask() }
        CameraFrame(if (refusal != null) CameraFlash.REFUSED else CameraFlash.NONE, Modifier.fillMaxSize().testTag("camera_sheet")) {
            if (permission.access == CameraAccess.GRANTED) {
                host.surface(
                    CameraRun(running = !done, torch = torch) { codes ->
                        val value = chooseAimed(codes)?.text ?: return@CameraRun
                        if (done || value == refused) return@CameraRun
                        val why = check(value)
                        if (why != null) {
                            refused = value
                            refusal = why
                        } else {
                            done = true
                            read(value)
                        }
                    },
                    Modifier.fillMaxSize(),
                )
                AimingLine()
            } else {
                AccessPanel(permission)
            }
            Row(Modifier.align(Alignment.TopEnd).safeDrawingPadding().padding(4.dp)) {
                if (permission.access == CameraAccess.GRANTED) TorchButton(torch) { torch = it }
                IconButton(onClick = onClose, modifier = Modifier.testTag("camera_close")) {
                    Icon(painterResource(R.drawable.ic_close), contentDescription = stringResource(R.string.action_close), tint = AppColors.onCamera)
                }
            }
            refusal?.let {
                Text(
                    it.asString(),
                    color = AppColors.onCamera,
                    style = AppText.label,
                    textAlign = TextAlign.Center,
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .safeDrawingPadding()
                        .fillMaxWidth()
                        .background(AppColors.cameraScrim)
                        .padding(12.dp)
                        .testTag("camera_refusal"),
                )
            }
        }
    }
}

/** The camera's dark frame, with a coloured edge while [flash] is shown. */
@Composable
private fun CameraFrame(flash: CameraFlash, modifier: Modifier, content: @Composable BoxScope.() -> Unit) {
    val edge = when (flash) {
        CameraFlash.NONE -> null
        CameraFlash.READ -> AppColors.ok
        CameraFlash.REFUSED -> AppColors.warning
    }
    Box(modifier.background(AppColors.cameraBackground)) {
        content()
        if (edge != null) Box(Modifier.matchParentSize().border(4.dp, edge).testTag("camera_flash_${flash.name.lowercase()}"))
    }
}

/** The aiming line (delta Q8): a code counts only if its box crosses it. */
@Composable
private fun BoxScope.AimingLine() {
    Box(
        Modifier
            .align(Alignment.Center)
            .fillMaxWidth()
            .padding(horizontal = 12.dp)
            .height(2.dp)
            .background(MaterialTheme.colorScheme.error)
            .testTag("camera_aiming_line"),
    )
}

@Composable
private fun TorchButton(on: Boolean, onChange: (Boolean) -> Unit) {
    IconToggleButton(checked = on, onCheckedChange = onChange, modifier = Modifier.noKeyFocus().testTag("camera_torch")) {
        Icon(
            painterResource(R.drawable.ic_flashlight),
            contentDescription = stringResource(R.string.camera_torch),
            tint = if (on) AppColors.torchOn else AppColors.onCamera,
        )
    }
}

/** Asking for the camera, or refused (P-323): Type still works under it. */
@Composable
private fun BoxScope.AccessPanel(permission: CameraPermission) {
    val denied = permission.access == CameraAccess.DENIED
    Column(
        Modifier.align(Alignment.Center).padding(12.dp).testTag(if (denied) "camera_denied" else "camera_ask"),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(painterResource(R.drawable.ic_camera), contentDescription = null, tint = AppColors.onCamera, modifier = Modifier.size(32.dp))
        Text(
            stringResource(if (denied) R.string.camera_denied else R.string.camera_why),
            color = AppColors.onCamera,
            style = AppText.label,
            textAlign = TextAlign.Center,
        )
        if (denied) {
            Button(onClick = permission::openSettings, modifier = Modifier.noKeyFocus().testTag("camera_settings")) { Text(stringResource(R.string.camera_open_settings)) }
        } else {
            Button(onClick = permission::ask, modifier = Modifier.noKeyFocus().testTag("camera_allow")) { Text(stringResource(R.string.camera_allow)) }
        }
    }
}
