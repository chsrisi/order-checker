package com.bakingholic.orderchecker.scan.camera

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The decoder over the label image set in `assets/labels` (step 23, T23.2; spec F9): every code
 * listed in `expected.tsv` is read with its format and text, nothing else. A decoder swap is
 * measured on the same set. Run on an emulator: `./gradlew connectedDebugAndroidTest`.
 */
@RunWith(AndroidJUnit4::class)
class DecoderImagesTest {
    private val assets = InstrumentationRegistry.getInstrumentation().context.assets
    private val decoder = ZxingDecoder()

    private val expected: Map<String, Set<Pair<CodeFormat, String>>> =
        assets.open("labels/expected.tsv").bufferedReader().readLines()
            .filter { it.isNotBlank() && !it.startsWith("#") }
            .map { it.split('\t') }
            .groupBy({ it[0] }, { CodeFormat.valueOf(it[1]) to it[2] })
            .mapValues { it.value.toSet() }

    private fun read(name: String) =
        assets.open("labels/$name.png").use { decoder.decode(BitmapFactory.decodeStream(it)) }

    @Test
    fun everyImageReadsExactlyItsCodes() {
        assertTrue("no images listed", expected.isNotEmpty())
        for ((name, codes) in expected) {
            assertEquals(name, codes, read(name).map { it.format to it.text }.toSet())
        }
    }

    @Test
    fun theAimingLineTakesTheMiddleCodeOfAShopeeRegularLabel() {
        // The SN's Code 128 is in the middle; the tracking Code 128 and QR are above and below.
        assertEquals("251219ABCDEF12", chooseAimed(read("shopee_regular"))?.text)
    }

    /** [name] as the camera frames it: the label [fraction] of a frame [frameWidth] px across. */
    private fun framed(name: String, frameWidth: Int, fraction: Float): Set<String> {
        val label = assets.open("labels/$name.png").use { BitmapFactory.decodeStream(it) }
        val w = (frameWidth * fraction).toInt()
        val scaled = Bitmap.createScaledBitmap(label, w, label.height * w / label.width, true)
        return decoder.decode(scaled).filter { it.format == CodeFormat.CODE_128 }.map { it.text }.toSet()
    }

    @Test
    fun aWholeLabelInTheAnalysedFrameReadsItsCode128s() {
        // P-317 (2026-12-20): the label held at 70 % of the frame, where the camera focuses.
        // (Its top tracking Code 128 doesn't read even whole, see expected.tsv.)
        assertTrue("251219ABCDEF12" in framed("shopee_regular", ANALYSIS_SHORT, 0.7f))
        // At the old 720 px across the denser SN code doesn't read: the device-day finding.
        assertTrue("251219ABCDEF12" !in framed("shopee_regular", 720, 0.7f))
    }
}
