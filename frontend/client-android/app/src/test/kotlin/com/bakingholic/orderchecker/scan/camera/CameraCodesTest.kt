package com.bakingholic.orderchecker.scan.camera

import com.bakingholic.orderchecker.scan.ScanInputKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The camera's choice of code and its repeat rule (step 23, T23.2; P-317, P-318). */
class CameraCodesTest {
    private fun code(text: String, top: Float, bottom: Float, left: Float = 0.3f, right: Float = 0.7f) =
        SeenCode(text, CodeFormat.CODE_128, CodeBox(left, top, right, bottom))

    @Test
    fun nothingInViewChoosesNothing() {
        assertNull(chooseAimed(emptyList()))
    }

    @Test
    fun aCodeOffTheLineIsIgnored() {
        // A Shopee regular label: the tracking Code 128 above the line, nothing on it.
        assertNull(chooseAimed(listOf(code("TRACK", 0.1f, 0.3f))))
    }

    @Test
    fun theCodeOnTheLineIsChosen() {
        val sn = code("2512190ABCDEF", 0.45f, 0.55f)
        assertEquals(sn, chooseAimed(listOf(code("TRACK", 0.1f, 0.3f), sn, code("QR", 0.7f, 0.95f))))
    }

    @Test
    fun ofTwoOnTheLineTheOneNearestTheCentreWins() {
        val left = code("LEFT", 0.4f, 0.6f, left = 0.0f, right = 0.3f)
        val middle = code("MIDDLE", 0.42f, 0.58f, left = 0.4f, right = 0.65f)
        assertEquals(middle, chooseAimed(listOf(left, middle)))
    }

    @Test
    fun aBlankCodeNeverCounts() {
        assertNull(chooseAimed(listOf(code(" ", 0.4f, 0.6f))))
    }

    @Test
    fun aThinLinearBoxIsGrownSoTheLineCanHitIt() {
        // zxing reports a 1D code as the rows it read: 2 px tall in a 1000 px frame, 1 px off the line.
        val box = normalizedBox(100, 501, 900, 503, 1000, 1000)
        assertEquals(0.502f, box.centerY, 1e-4f)
        assertEquals(code("X", box.top, box.bottom).text, chooseAimed(listOf(SeenCode("X", CodeFormat.CODE_128, box)))?.text)
    }

    @Test
    fun aRotatedFrameSwapsWidthAndHeight() {
        assertEquals(720 to 1280, upright(1280, 720, 90))
        assertEquals(1280 to 720, upright(1280, 720, 180))
    }

    @Test
    fun aValueIsReadOnceWhileItStaysInView() {
        var now = 0L
        val rule = CameraRepeatRule(clock = { now })
        assertEquals("A", rule.accept("A"))
        repeat(50) {
            now += 100 // 5 s of frames with the code under the line
            assertNull(rule.accept("A"))
        }
    }

    @Test
    fun aValueIsReadAgainOnlyTwoSecondsAfterItLeft() {
        var now = 0L
        val rule = CameraRepeatRule(clock = { now })
        assertEquals("A", rule.accept("A"))
        now = 1_900
        assertNull(rule.accept(null))
        assertNull(rule.accept("A")) // back within 2 s of last seen
        now = 3_901
        assertEquals("A", rule.accept("A"))
    }

    @Test
    fun aDifferentValueIsReadAtOnce() {
        var now = 0L
        val rule = CameraRepeatRule(clock = { now })
        assertEquals("A", rule.accept("A"))
        now = 100
        assertEquals("B", rule.accept("B"))
    }

    @Test
    fun resetReadsTheSameValueAgain() {
        val rule = CameraRepeatRule(clock = { 0L })
        assertEquals("A", rule.accept("A"))
        rule.reset()
        assertEquals("A", rule.accept("A"))
    }

    @Test
    fun cameraIsAScanInput() {
        assertEquals(ScanInputKind.CAMERA, ScanInputKind.parse("camera"))
        assertEquals(ScanInputKind.CAMERA, ScanInputKind.parse("CAMERA"))
        assertEquals(ScanInputKind.WEDGE, ScanInputKind.parse("bluetooth"))
    }
}
