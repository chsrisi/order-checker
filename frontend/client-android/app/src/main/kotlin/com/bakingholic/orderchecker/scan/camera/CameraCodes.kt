package com.bakingholic.orderchecker.scan.camera

import kotlin.math.hypot

/**
 * The codes the camera reads (CAMERA_SCAN_DELTA Q11): everything we and the marketplaces print
 * is QR or Code 128. Adding a format is one entry here and one in [ZxingDecoder].
 */
enum class CodeFormat { QR, CODE_128 }

/**
 * A code's box in the upright frame, each edge as a fraction of the frame (0 = left / top,
 * 1 = right / bottom), so the choice below doesn't depend on the camera's resolution.
 */
data class CodeBox(val left: Float, val top: Float, val right: Float, val bottom: Float) {
    val centerX: Float get() = (left + right) / 2
    val centerY: Float get() = (top + bottom) / 2
}

/** One code found in a frame. */
data class SeenCode(val text: String, val format: CodeFormat, val box: CodeBox)

/**
 * The code under the aiming line (P-317, delta Q8): only a code whose box crosses the horizontal
 * line at [lineY] counts; of several, the one whose centre is nearest the frame's centre. The
 * preview shows the frame centre-cropped, so the frame's centre line is the one drawn on screen.
 * Null when no code crosses the line.
 */
fun chooseAimed(codes: List<SeenCode>, lineY: Float = 0.5f): SeenCode? =
    codes.filter { it.text.isNotBlank() && it.box.top <= lineY && lineY <= it.box.bottom }
        .minByOrNull { hypot(it.box.centerX - 0.5f, it.box.centerY - lineY) }

/**
 * The camera sees the same code in every frame (P-318): a value is read once, then not again
 * while it stays under the line, nor within [holdMs] after it was last seen there. A different
 * value is read at once. [ScanGate][com.bakingholic.orderchecker.scan.ScanGate] still applies
 * after this.
 */
class CameraRepeatRule(
    private val holdMs: Long = 2_000,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    private val lastSeen = HashMap<String, Long>()

    /** Called with the chosen code of each frame (null when none): the value to read, or null. */
    fun accept(value: String?): String? {
        if (value == null) return null
        val now = clock()
        lastSeen.entries.removeAll { now - it.value > holdMs }
        val seen = lastSeen.put(value, now)
        return if (seen == null) value else null
    }

    /** Forgets every value, so the next frame reads again (a sheet opened anew, a resume). */
    fun reset() = lastSeen.clear()
}
