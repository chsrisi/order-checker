package com.bakingholic.orderchecker.ops

import java.io.File
import java.nio.file.Files
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The layout cache (T13.8): fetched when old, kept in a file for offline use. */
class LayoutStoreTest {
    private val json = """{"version":2,"locationRule":"exact","floors":[{"index":2,"name":"Lantai 2","grid":{"colX":[0,10],"rowY":[0,10]},"outlines":{"below":[],"right":[]},"regions":[{"id":"L2-203","kind":"cluster","name":"203","cells":[[1,1,1]],"locations":["203"],"label":"L2 Cluster 1"}]}]}"""
    private var now = 0L
    private var calls = 0
    private var answer: ActionResult<LayoutAnswer?> = ActionResult.Ok(LayoutAnswer(json, "\"e1\""))
    private val sent = mutableListOf<String?>()
    private fun store(file: File?) = LayoutStore(fetch = { calls++; sent += it; answer }, file = file, clock = { now })
    private fun tmp() = File(Files.createTempDirectory("layout").toFile(), "warehouse-layout.json")

    @Test
    fun fetchesOnceThenAgainWhenOld() = runBlocking {
        val file = tmp()
        val s = store(file)
        s.refresh()
        assertEquals("L2 Cluster 1", s.index.value.labelOf("203"))
        assertTrue(file.readText().contains("L2-203"))
        now = 5 * 60_000L
        s.refresh()
        assertEquals(1, calls)
        now = 11 * 60_000L
        s.refresh()
        assertEquals(2, calls)
    }

    @Test
    fun offlineUsesTheCachedFile() = runBlocking {
        val file = tmp()
        file.writeText(json)
        answer = ActionResult.Failed(0, "offline")
        val s = store(file)
        s.refresh()
        assertTrue(s.index.value.hasLayout)
        assertEquals("L2 Cluster 1 · 203", s.index.value.displayLocation("203"))
    }

    @Test
    fun aBadAnswerKeepsWhatIsThere() = runBlocking {
        val s = store(null)
        s.refresh()
        answer = ActionResult.Ok(LayoutAnswer("{broken", null))
        s.refresh(force = true)
        assertTrue(s.index.value.hasLayout)
    }

    @Test
    fun noLayoutInstalledIsNotAskedAgainAtOnce() = runBlocking {
        answer = ActionResult.Failed(404, "No warehouse layout installed", "layout_missing")
        val s = store(null)
        s.refresh()
        s.refresh()
        assertEquals(1, calls)
        assertFalse(s.index.value.hasLayout)
    }

    @Test
    fun theETagIsSentAndA304KeepsTheLayout() = runBlocking {
        val file = tmp()
        val s = store(file)
        s.refresh()
        assertEquals(listOf<String?>(null), sent)
        assertEquals("\"e1\"", File(file.path + ".etag").readText())
        answer = ActionResult.Ok(null)
        s.refresh(force = true)
        assertEquals("\"e1\"", sent.last())
        assertTrue(s.index.value.hasLayout)
    }

    @Test
    fun theETagSurvivesARestartWithItsFile() = runBlocking {
        val file = tmp()
        store(file).refresh()
        answer = ActionResult.Ok(null)
        val next = store(file)
        next.refresh()
        assertEquals("\"e1\"", sent.last())
        assertTrue(next.index.value.hasLayout)
    }

    @Test
    fun withoutAUsableCopyTheETagIsNotSent() = runBlocking {
        val file = tmp()
        file.writeText("{broken")
        File(file.path + ".etag").writeText("\"e1\"")
        store(file).refresh()
        assertEquals(listOf<String?>(null), sent)
    }
}
