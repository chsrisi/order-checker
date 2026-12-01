package com.bakingholic.orderchecker.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * No user-visible English literal in the Kotlin sources (T10.2): screen text comes from
 * `strings.xml` in both languages. A literal counts when it contains a letter and is passed to
 * `Text(…)`, a `label` / `title` / `contentDescription`, or a message helper. Symbols such as
 * "✓", "▲", " · " are fine.
 */
class HardcodedTextTest {
    private val sources = File("src/main/kotlin")

    private val patterns = listOf(
        Regex("""\bText\(\s*"[^"]*\p{L}"""),
        Regex("""\b(label|title|contentDescription|text)\s*=\s*"[^"]*\p{L}"""),
        Regex("""\b(say|fail|ScanFeedback\.\w+|UiMessage)\(\s*"[^"]*\p{L}"""),
    )

    private val interpolation = Regex("""\$\{[^}]*\}|\$\w+""")

    /** Lines that may keep a literal, with the reason. */
    private val allowed = listOf<Regex>()

    fun offenders(root: File = sources): List<String> = root.walkTopDown()
        .filter { it.isFile && it.extension == "kt" }
        .flatMap { file ->
            file.readLines().mapIndexedNotNull { i, line ->
                // Interpolations ("${item.sku}", "$qty") are code, not text.
                val code = line.substringBefore("//").replace(interpolation, "")
                if (patterns.any { it.containsMatchIn(code) } && allowed.none { it.containsMatchIn(code) }) {
                    "${file.relativeTo(root)}:${i + 1}: ${line.trim()}"
                } else {
                    null
                }
            }
        }
        .toList()

    @Test
    fun `no hard-coded UI text`() {
        assertEquals("move these to strings.xml (both languages)", emptyList<String>(), offenders())
    }

    @Test
    fun `the check catches a planted literal`() {
        val dir = kotlin.io.path.createTempDirectory("hardcoded").toFile()
        try {
            File(dir, "Planted.kt").writeText(
                """
                fun a() { Text("Hello") }
                fun b() = ScanField(label = "Scan here")
                fun c() { say("Saved.") }
                fun d() { Text("✓ ${'$'}{x}") } // symbols only: fine
                """.trimIndent(),
            )
            assertEquals(3, offenders(dir).size)
        } finally {
            dir.deleteRecursively()
        }
    }
}
