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
    fun `tags are the resource qualifiers`() {
        assertEquals("id", Language.ID.tag)
        assertEquals("en", Language.EN.tag)
    }
}
