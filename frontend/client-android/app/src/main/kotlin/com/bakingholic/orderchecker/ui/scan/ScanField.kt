package com.bakingholic.orderchecker.ui.scan

import androidx.compose.ui.res.stringResource
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import com.bakingholic.orderchecker.core.asString
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.PressInteraction
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.nativeKeyCode
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.key.utf16CodePoint
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.TextFieldValue
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.bakingholic.orderchecker.scan.Scan
import com.bakingholic.orderchecker.scan.ScanEnding
import com.bakingholic.orderchecker.scan.ScanFeedback
import com.bakingholic.orderchecker.scan.ScanGate
import com.bakingholic.orderchecker.scan.ScanSuffix
import com.bakingholic.orderchecker.scan.splitInline
import com.bakingholic.orderchecker.scan.suffixEnding
import com.bakingholic.orderchecker.scan.typedText
import com.bakingholic.orderchecker.scan.ScanInputKind
import com.bakingholic.orderchecker.ui.AppColors
import com.bakingholic.orderchecker.ui.ops.noKeyFocus
import com.bakingholic.orderchecker.ui.scan.camera.CameraFlash
import com.bakingholic.orderchecker.ui.scan.camera.CameraPresentation
import com.bakingholic.orderchecker.ui.scan.camera.CameraSheet
import com.bakingholic.orderchecker.ui.scan.camera.CameraStrip
import com.bakingholic.orderchecker.ui.scan.camera.LocalCameraBeep
import com.bakingholic.orderchecker.ui.scan.camera.LocalScanInput
import android.media.AudioManager
import android.media.ToneGenerator
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.res.painterResource
import kotlinx.coroutines.delay
import android.view.ViewTreeObserver
import androidx.compose.ui.platform.LocalView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

/** State of one [ScanField]; screens keep it to show feedback and take focus back after a dialog. */
@Stable
class ScanFieldState(val gate: ScanGate = ScanGate()) {
    var text by mutableStateOf(TextFieldValue(""))
        internal set
    var feedback by mutableStateOf<ScanFeedback>(ScanFeedback.None)
    internal var focusTick by mutableIntStateOf(0)
    internal val focus = FocusRequester()

    /** The operator chose to type (the "Type" button or a tap): the soft keyboard may stay open. */
    internal var typing by mutableStateOf(false)

    /** Kept text ([ScanField] `keepText`) that the next scan replaces. */
    internal var replaceNext by mutableStateOf(false)

    /** The camera frame's answer to the last camera read (P-322). */
    internal var cameraFlash by mutableStateOf(CameraFlash.NONE)
    internal var flashTick by mutableIntStateOf(0)

    /** The full-screen camera is open ([CameraPresentation.SHEET]). */
    internal var sheetOpen by mutableStateOf(false)

    /** The field's submit for a camera read; a strip placed by the screen ([ScanFieldStrip]) uses it. */
    internal var cameraRead: (String) -> Unit = {}

    internal fun flash(kind: CameraFlash) {
        cameraFlash = kind
        flashTick++
    }

    /** Empties the field and takes the focus back. */
    fun clear() {
        text = TextFieldValue("")
        replaceNext = false
        typing = false
        refocus()
    }

    /** Puts the cursor back into the field (after a dialog, a sheet, or a screen change). */
    fun refocus() {
        focusTick++
    }
}

@Composable
fun rememberScanFieldState(): ScanFieldState = remember { ScanFieldState() }

/**
 * The input every scanning screen uses (T6.15a, V2_UX §2.1): a focused field that submits on the
 * configured wedge [suffix], clears itself and keeps focus, and does not open the soft keyboard
 * unless asked ("Type" button or a tap on the field). [acceptAnySuffix] is for the scanner test.
 * [keepText] leaves the submitted text in the field (search, SKU) until the next scan replaces it.
 * [refocusAfterScan] returns false when the screen moved focus elsewhere in [onScan].
 * [enabled] false (the screen is saving) keeps the field focused and refuses scans with "scan
 * again": a disabled field would lose the focus, and the wedge's next Enter would press whatever
 * button took it (seen on the device: Outbound's back arrow, losing the scan).
 *
 * On a camera device ([input] `CAMERA`, step 23) the field also reads from the camera, as
 * [camera] asks: a viewfinder strip above it, or a camera button that opens the full-screen
 * sheet. A camera read goes through the same [submit] path (gate, busy refusal, feedback,
 * [keepText], refocus) as a wedge scan, with [ScanEnding.CAMERA]. The wedge and Type keep
 * working there (a Bluetooth scanner). [stripHere] false leaves the strip to the screen
 * ([ScanFieldStrip]), for a field that shares its row with another one.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ScanField(
    state: ScanFieldState,
    suffix: ScanSuffix,
    label: String,
    onScan: (Scan) -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    acceptAnySuffix: Boolean = false,
    keepText: Boolean = false,
    refocusAfterScan: () -> Boolean = { true },
    input: ScanInputKind = LocalScanInput.current,
    camera: CameraPresentation = CameraPresentation.STRIP,
    stripHere: Boolean = true,
) {
    val keyboard = LocalSoftwareKeyboardController.current
    val haptics = LocalHapticFeedback.current
    val onCamera = input == ScanInputKind.CAMERA
    val beepOn = LocalCameraBeep.current
    val tone = remember(onCamera) { if (onCamera) runCatching { ToneGenerator(AudioManager.STREAM_NOTIFICATION, 80) }.getOrNull() else null }
    DisposableEffect(tone) { onDispose { tone?.release() } }

    val interactions = remember { MutableInteractionSource() }

    fun submit(raw: String, ending: ScanEnding, keep: String = "") {
        val shown = if (keepText) raw.trim() else keep
        state.text = TextFieldValue(shown, TextRange(shown.length))
        state.replaceNext = keepText
        state.typing = false
        val accepted = state.gate.accept(raw, busy = !enabled)
        if (accepted != null && ending == ScanEnding.CAMERA) {
            state.flash(CameraFlash.READ)
            haptics.performHapticFeedback(HapticFeedbackType.Confirm)
            if (beepOn) tone?.startTone(ToneGenerator.TONE_PROP_BEEP, 80)
        }
        accepted?.let { onScan(Scan(it, ending)) }
        if (accepted == null && !enabled && raw.isNotBlank()) {
            state.text = TextFieldValue("")
            state.feedback = ScanFeedback.Warning(UiText.res(R.string.scan_still_saving, raw.trim()))
            if (ending == ScanEnding.CAMERA) state.flash(CameraFlash.REFUSED)
        }
        // A screen may move on to another field after a scan (v1: SKU → quantity).
        if (accepted == null || refocusAfterScan()) state.refocus()
    }

    SideEffect { state.cameraRead = { submit(it, ScanEnding.CAMERA) } }
    LaunchedEffect(state.focusTick) { runCatching { state.focus.requestFocus() } }
    LifecycleResumeEffect(Unit) {
        state.refocus()
        onPauseOrDispose { }
    }
    // While scanning the field is read-only: it opens no input session, so the soft keyboard
    // cannot appear (an editable field asks for it on hardware keys, seen on the emulator), and
    // the scanned characters are taken from the key events below. Typing by hand (a tap or the
    // "Type" button) switches to a normal editable field with the keyboard.
    LaunchedEffect(state.typing) {
        if (state.typing) {
            runCatching { state.focus.requestFocus() }
            keyboard?.show()
        }
    }
    LaunchedEffect(interactions) {
        interactions.interactions.collect { if (it is PressInteraction.Press) state.typing = true }
    }
    LaunchedEffect(state.feedback) {
        if (state.feedback is ScanFeedback.Error) haptics.performHapticFeedback(HapticFeedbackType.Reject)
        // The screen refused what the camera read (wrong shape, not found): the frame turns orange.
        if (onCamera && state.cameraFlash == CameraFlash.READ && state.feedback.let { it is ScanFeedback.Warning || it is ScanFeedback.Error }) {
            state.flash(CameraFlash.REFUSED)
        }
    }
    // On a camera device, closing the keyboard (Back) ends typing: the field scans again and the
    // strip comes back. The wedge field keeps its typing mode until a submit, as before.
    val imeVisible = keyboardOpen()
    var imeShown by remember { mutableStateOf(false) }
    LaunchedEffect(imeVisible) {
        if (imeVisible) {
            imeShown = true
        } else if (imeShown) {
            imeShown = false
            if (onCamera) state.typing = false
        }
    }
    LaunchedEffect(state.flashTick) {
        if (state.cameraFlash != CameraFlash.NONE) {
            delay(CAMERA_FLASH_MS)
            state.cameraFlash = CameraFlash.NONE
        }
    }
    if (state.sheetOpen) {
        CameraSheet(
            onRead = { value ->
                state.sheetOpen = false
                submit(value, ScanEnding.CAMERA)
            },
            onClose = {
                state.sheetOpen = false
                state.refocus()
            },
        )
    }

    Column(modifier = modifier) {
        if (onCamera && camera == CameraPresentation.STRIP && stripHere) {
            FieldStrip(state, imeVisible)
        }
        OutlinedTextField(
            value = state.text,
            onValueChange = { value ->
                val (scan, rest) = splitInline(value.text, suffix, acceptAnySuffix)
                if (scan != null) submit(scan.value, scan.ending, rest) else { state.text = value; state.replaceNext = false }
            },
            label = { Text(label) },
            singleLine = true,
            // Never disabled: see [enabled] above.
            readOnly = !state.typing || !enabled,
            interactionSource = interactions,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done, showKeyboardOnFocus = false),
            keyboardActions = KeyboardActions(onDone = { submit(state.text.text, ScanEnding.IME) }),
            trailingIcon = {
                Row {
                    if (onCamera && camera == CameraPresentation.SHEET) {
                        IconButton(onClick = { state.sheetOpen = true }, modifier = Modifier.noKeyFocus().testTag("scan_camera")) {
                            Icon(painterResource(R.drawable.ic_camera), contentDescription = stringResource(R.string.camera_open))
                        }
                    }
                    TextButton(onClick = { state.typing = true }, enabled = enabled) { Text(stringResource(R.string.scan_type)) }
                }
            },
            modifier = Modifier
                .fillMaxWidth()
                .focusRequester(state.focus)
                .onPreviewKeyEvent { event ->
                    val ending = suffixEnding(event.key.nativeKeyCode, suffix, acceptAnySuffix)
                    if (ending == null) {
                        if (state.typing || event.type != KeyEventType.KeyDown) return@onPreviewKeyEvent false
                        val typed = typedText(if (state.replaceNext) "" else state.text.text, event.key.nativeKeyCode, event.utf16CodePoint)
                            ?: return@onPreviewKeyEvent false
                        state.text = TextFieldValue(typed, TextRange(typed.length))
                        state.replaceNext = false
                        return@onPreviewKeyEvent true
                    }
                    // Consume both down and up so the suffix never moves focus or types a character.
                    if (event.type == KeyEventType.KeyDown) submit(state.text.text, ending)
                    true
                }
                .testTag("scan_field"),
        )
        FeedbackLine(state.feedback)
    }
}

/**
 * The camera strip of a [ScanField] called with `stripHere = false`, placed by the screen (above
 * a row that holds the field). Nothing on a wedge device. Reads go through the field's submit.
 */
@Composable
fun ScanFieldStrip(state: ScanFieldState, modifier: Modifier = Modifier, input: ScanInputKind = LocalScanInput.current) {
    if (input != ScanInputKind.CAMERA) return
    FieldStrip(state, keyboardOpen(), modifier)
}

@Composable
private fun FieldStrip(state: ScanFieldState, imeVisible: Boolean, modifier: Modifier = Modifier) {
    CameraStrip(
        onRead = { state.cameraRead(it) },
        flash = state.cameraFlash,
        // The soft keyboard is open (or about to be): the strip folds and its camera stops.
        folded = state.typing || imeVisible,
        modifier = modifier,
    )
}

/**
 * Whether the soft keyboard is open. Compose's `WindowInsets.isImeVisible` stays false in a window
 * that fits the system windows (this activity on API 30, the MT67), so the window's own insets are
 * read on every layout too; with `adjustResize` the keyboard always causes one.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun keyboardOpen(): Boolean {
    val view = LocalView.current
    var open by remember { mutableStateOf(false) }
    DisposableEffect(view) {
        val listener = ViewTreeObserver.OnGlobalLayoutListener {
            open = ViewCompat.getRootWindowInsets(view)?.isVisible(WindowInsetsCompat.Type.ime()) == true
        }
        view.viewTreeObserver.addOnGlobalLayoutListener(listener)
        onDispose { view.viewTreeObserver.removeOnGlobalLayoutListener(listener) }
    }
    return open || WindowInsets.isImeVisible
}

/** How long the camera frame shows a read's colour (P-322). */
private const val CAMERA_FLASH_MS = 400L

@Composable
private fun FeedbackLine(feedback: ScanFeedback) {
    val (text, color) = when (feedback) {
        ScanFeedback.None -> return
        is ScanFeedback.Ok -> "✓ ${feedback.message.asString()}" to AppColors.ok
        is ScanFeedback.Warning -> "! ${feedback.message.asString()}" to AppColors.warning
        is ScanFeedback.Error -> "✕ ${feedback.message.asString()}" to MaterialTheme.colorScheme.error
    }
    Text(text, color = color, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.testTag("scan_feedback"))
}
