package com.bakingholic.orderchecker.ui

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element

/**
 * Indonesian (values/, the default) and English (values-en/) must have the same keys and the
 * same format arguments (V2_LOCALIZATION_DELTA; T10.1). Unit tests run in the module directory.
 */
class StringResourcesTest {
    private val res = File("src/main/res")

    private data class Entry(val kind: String, val text: String)

    private fun load(dir: String): Map<String, Entry> {
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File(res, "$dir/strings.xml"))
        val out = linkedMapOf<String, Entry>()
        val nodes = doc.documentElement.childNodes
        for (i in 0 until nodes.length) {
            val el = nodes.item(i) as? Element ?: continue
            if (el.getAttribute("translatable") == "false") continue
            out[el.getAttribute("name")] = Entry(el.tagName, el.textContent)
        }
        return out
    }

    private val format = Regex("""%(\d+\$)?[-#+ 0,(]*\d*(\.\d+)?[sdfx]""")

    private fun args(text: String) = format.findAll(text).map { it.value }.sorted().toList()

    @Test
    fun `both languages have the same keys`() {
        val id = load("values")
        val en = load("values-en")
        assertEquals("missing in English", emptySet<String>(), id.keys - en.keys)
        assertEquals("missing in Indonesian", emptySet<String>(), en.keys - id.keys)
        id.forEach { (key, entry) -> assertEquals("kind of $key", entry.kind, en.getValue(key).kind) }
    }

    @Test
    fun `both languages use the same format arguments`() {
        val en = load("values-en")
        load("values").forEach { (key, entry) ->
            assertEquals("arguments of $key", args(entry.text), args(en.getValue(key).text))
        }
    }

    @Test
    fun `several arguments are numbered`() {
        (load("values") + load("values-en")).forEach { (key, entry) ->
            val found = args(entry.text)
            if (found.size > 1) assertTrue("$key: use %1\$s, %2\$d …", found.all { it.contains('$') })
        }
    }

    @Test
    fun `Indonesian stays the default`() {
        // A values-in/ or values-id/ folder would make values/ a fallback nobody sees.
        assertFalse(File(res, "values-in").exists())
        assertFalse(File(res, "values-id").exists())
        assertTrue(File(res, "values/strings.xml").readText().contains("""tools:locale="id""""))
    }

    @Test
    fun `Close buttons stay English in both languages`() {
        // V2_LOCALIZATION_DELTA round 2: a button labelled Close is "Close" everywhere.
        assertEquals("Close", load("values").getValue("action_close").text)
        assertEquals("Close", load("values-en").getValue("action_close").text)
    }
}
