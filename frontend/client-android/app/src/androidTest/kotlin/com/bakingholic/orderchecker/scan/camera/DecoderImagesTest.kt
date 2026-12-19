package com.bakingholic.orderchecker.scan.camera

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
}
