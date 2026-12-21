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

/**
 * The analysed frame's size (P-317, raised from 1280×720 on 2026-12-20): upright on a phone the
 * frame is [ANALYSIS_SHORT] px across. A tracking number's Code 128 needs about 2 px per bar, so
 * at 720 px across it had to fill most of the frame, closer than the itel's camera focuses; QR
 * read and Code 128 didn't.
 */
const val ANALYSIS_LONG = 1920
const val ANALYSIS_SHORT = 1080

/**
 * The camera's zoom (P-317): the ISP crops the sensor, so 2× doubles the pixels on each bar and
 * the label can be held twice as far, where the camera focuses. The hidden scanner test can try
 * other values on the device.
 */
const val CAMERA_ZOOM = 2f

/** [target] within what the camera can do; 1× when it reports nothing. */
fun cameraZoom(target: Float, min: Float?, max: Float?): Float =
    if (min == null || max == null || max < min) 1f else target.coerceIn(min, max)

/**
 * The hidden scanner test's line about one analysed frame: its upright size, the decode time,
 * the zoom, then every code found, its vertical span and whether it crosses the aiming line (a
 * code found but not under the line isn't read).
 */
fun frameReport(width: Int, height: Int, decodeMs: Long, zoom: Float, codes: List<SeenCode>, lineY: Float = 0.5f): String =
    buildString {
        append("${width}×$height · $decodeMs ms · ${"%.1f".format(java.util.Locale.ROOT, zoom)}×")
        if (codes.isEmpty()) append("\n—")
        codes.forEach {
            val onLine = it.box.top <= lineY && lineY <= it.box.bottom
            append("\n${it.format.name} ${it.text} · ")
            append("%.2f–%.2f".format(java.util.Locale.ROOT, it.box.top, it.box.bottom))
            append(if (onLine) " · on the line" else " · off the line")
        }
    }
