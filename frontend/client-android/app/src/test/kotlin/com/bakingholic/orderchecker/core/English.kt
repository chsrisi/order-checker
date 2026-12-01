package com.bakingholic.orderchecker.core

import com.bakingholic.orderchecker.R
import java.io.File
import java.util.Locale
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Element

/**
 * Resolves [UiText] against `values-en/strings.xml` in unit tests, so assertions read as the
 * English text an operator would see (T10.2). Ids map to names through the generated R class.
 */
object English : Strings {
    private val names: Map<Int, String> =
        R.string::class.java.fields.associate { it.getInt(null) to it.name }

    private val texts: Map<String, String> = run {
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder()
            .parse(File("src/main/res/values-en/strings.xml"))
        val nodes = doc.documentElement.getElementsByTagName("string")
        (0 until nodes.length).associate { i ->
            val el = nodes.item(i) as Element
            el.getAttribute("name") to el.textContent.replace("\\'", "'").replace("\\\"", "\"").replace("\\n", "\n")
        }
    }

    override fun get(id: Int, args: List<Any>): String {
        val text = texts[names[id]] ?: error("no English string for id $id (${names[id]})")
        return if (args.isEmpty()) text else String.format(Locale.ROOT, text, *args.toTypedArray())
    }

    override fun quantity(id: Int, count: Int, args: List<Any>): String = error("no plurals yet")
}

/** The English text of a [UiText]; null stays null. */
val UiText?.en: String? get() = this?.resolve(English)
