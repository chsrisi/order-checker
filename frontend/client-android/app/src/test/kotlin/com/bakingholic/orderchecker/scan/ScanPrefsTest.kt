package com.bakingholic.orderchecker.scan

import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import java.io.File
import java.nio.file.Files
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Test

/** The hidden settings' scan input and camera beep (step 23, T23.4; P-322, P-324) are stored. */
class ScanPrefsTest {
    private fun withPrefs(block: suspend (ScanPrefs, () -> ScanPrefs) -> Unit) = runBlocking {
        val dir = Files.createTempDirectory("scanprefs").toFile()
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
        val store = PreferenceDataStoreFactory.create(scope = scope) { File(dir, "settings.preferences_pb") }
        block(ScanPrefs(store)) { ScanPrefs(store) }
        scope.cancel()
    }

    @Test
    fun defaultsAreTheWedgeAndTheBeepOn() = withPrefs { prefs, _ ->
        assertEquals(ScanInputKind.WEDGE, prefs.input.first())
        assertEquals(true, prefs.cameraBeep.first())
    }

    @Test
    fun scanInputAndBeepAreKept() = withPrefs { prefs, again ->
        prefs.setInput(ScanInputKind.CAMERA)
        prefs.setCameraBeep(false)
        assertEquals(ScanInputKind.CAMERA, again().input.first())
        assertEquals(false, again().cameraBeep.first())
        prefs.setInput(ScanInputKind.WEDGE)
        prefs.setCameraBeep(true)
        assertEquals(ScanInputKind.WEDGE, again().input.first())
        assertEquals(true, again().cameraBeep.first())
    }
}
