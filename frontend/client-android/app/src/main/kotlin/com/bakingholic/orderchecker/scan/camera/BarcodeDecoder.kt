package com.bakingholic.orderchecker.scan.camera

import android.graphics.Bitmap
import androidx.camera.core.ImageProxy
import zxingcpp.BarcodeReader

/**
 * Turns a camera frame into the codes in it (spec F2): the one class to swap if another decoder
 * reads better on the device day (spec F1). Boxes are fractions of the upright frame.
 */
interface BarcodeDecoder {
    fun decode(frame: ImageProxy): List<SeenCode>
}

/** CameraX + zxing-cpp (DC14, delta Q2): QR and Code 128 only (delta Q11). */
class ZxingDecoder : BarcodeDecoder {
    private val reader = BarcodeReader(
        BarcodeReader.Options(
            formats = setOf(BarcodeReader.Format.QR_CODE, BarcodeReader.Format.CODE_128),
            // A label at an angle in a hand: worth the time on QR and Code 128 only.
            tryRotate = true,
        ),
    )

    override fun decode(frame: ImageProxy): List<SeenCode> {
        val crop = frame.cropRect
        val (w, h) = upright(crop.width(), crop.height(), frame.imageInfo.rotationDegrees)
        return reader.read(frame).mapNotNull { it.toSeen(w, h) }
    }

    /** The same decoding over a still image (the decoder's image test, spec F9). */
    fun decode(bitmap: Bitmap): List<SeenCode> =
        reader.read(bitmap).mapNotNull { it.toSeen(bitmap.width, bitmap.height) }

    private fun BarcodeReader.Result.toSeen(width: Int, height: Int): SeenCode? {
        val value = text ?: return null
        val kind = when (format) {
            BarcodeReader.Format.QR_CODE, BarcodeReader.Format.QR_CODE_MODEL_1,
            BarcodeReader.Format.QR_CODE_MODEL_2 -> CodeFormat.QR
            BarcodeReader.Format.CODE_128 -> CodeFormat.CODE_128
            else -> return null
        }
        val p = position
        val xs = listOf(p.topLeft.x, p.topRight.x, p.bottomRight.x, p.bottomLeft.x)
        val ys = listOf(p.topLeft.y, p.topRight.y, p.bottomRight.y, p.bottomLeft.y)
        return SeenCode(value, kind, normalizedBox(xs.min(), ys.min(), xs.max(), ys.max(), width, height))
    }
}

/** A crop's width and height once turned upright by the frame's rotation. */
fun upright(width: Int, height: Int, rotationDegrees: Int): Pair<Int, Int> =
    if (rotationDegrees % 180 != 0) height to width else width to height

/**
 * A pixel box as fractions of the frame. A 1D code's box can be a few pixels tall (zxing reports
 * the scan lines it read), so it is grown to at least [minHeight] of the frame around its centre:
 * otherwise a Code 128 under the aiming line could miss it by a pixel.
 */
fun normalizedBox(left: Int, top: Int, right: Int, bottom: Int, width: Int, height: Int, minHeight: Float = 0.04f): CodeBox {
    val w = width.coerceAtLeast(1).toFloat()
    val h = height.coerceAtLeast(1).toFloat()
    var t = top / h
    var b = bottom / h
    if (b - t < minHeight) {
        val c = (t + b) / 2
        t = c - minHeight / 2
        b = c + minHeight / 2
    }
    return CodeBox(left / w, t, right / w, b)
}
