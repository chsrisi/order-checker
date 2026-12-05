package com.bakingholic.orderchecker.core

import org.junit.Assert.assertEquals
import org.junit.Test

class LanguageTest {
    @Test
    fun `default is Indonesian`() {
        assertEquals(Language.ID, Language.DEFAULT)
        assertEquals(Language.ID, Language.parse(null))
        assertEquals(Language.ID, Language.parse("fr"))
        assertEquals(Language.EN, Language.parse("EN"))
    }

    @Test
    fun `a fresh store reads the default`() {
        assertEquals(Language.ID, LanguageStore({ null }, { }).language)
    }

    @Test
    fun `the choice survives a restart`() {
        val disk = mutableMapOf<String, String>()
        LanguageStore({ disk["language"] }, { disk["language"] = it }).language = Language.EN
        // A new store over the same storage, as after the app is closed and opened again.
        assertEquals(Language.EN, LanguageStore({ disk["language"] }, { disk["language"] = it }).language)
    }

    @Test
    fun `the server's tags parse, anything else is Indonesian`() {
        assertEquals(Language.EN, Language.fromTag("en"))
        assertEquals(Language.ID, Language.fromTag("id"))
        assertEquals(Language.ID, Language.fromTag(null))
        assertEquals(Language.ID, Language.fromTag("fr"))
    }

    @Test
    fun `a session start shows the worker's language`() {
        // Password login, approved request and direct switch all report Started.
        assertEquals(Language.EN, languageAfter(SessionChange.Started(Language.EN), shown = Language.ID))
        assertEquals(Language.ID, languageAfter(SessionChange.Started(Language.ID), shown = Language.EN))
    }

    @Test
    fun `a refresh keeps the language on screen`() {
        Language.entries.forEach { shown -> assertEquals(shown, languageAfter(SessionChange.Refreshed, shown)) }
    }

    @Test
    fun `an app restart shows the stored token's language`() {
        // LQ19: a change made elsewhere reached the stored token at its last refresh.
        assertEquals(Language.EN, languageAfter(SessionChange.Restored(Language.EN), shown = Language.ID))
        assertEquals(Language.ID, languageAfter(SessionChange.Restored(Language.ID), shown = Language.EN))
    }

    @Test
    fun `with no worker it is Indonesian`() {
        Language.entries.forEach { shown -> assertEquals(Language.ID, languageAfter(SessionChange.Ended, shown)) }
    }

    @Test
    fun `a saved choice is shown`() {
        assertEquals(Language.EN, languageAfter(SessionChange.Saved(Language.EN), shown = Language.ID))
    }

    @Test
    fun `an in-memory store starts empty or as given`() {
        assertEquals(Language.ID, LanguageStore.inMemory().language)
        val store = LanguageStore.inMemory(Language.EN)
        assertEquals(Language.EN, store.language)
        store.language = Language.ID
        assertEquals(Language.ID, store.language)
    }

    @Test
    fun `tags are the resource qualifiers`() {
        assertEquals("id", Language.ID.tag)
        assertEquals("en", Language.EN.tag)
    }
}
