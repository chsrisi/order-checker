package com.bakingholic.orderchecker.ui

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The app's style rules (docs/CODE_RULES.md §2.4): colours and text sizes come from
 * `ui/AppStyle.kt` (or `MaterialTheme`), so the same role looks the same on every screen. A
 * literal `Color(0x…)` or `fontSize =` anywhere else is an offender.
 */
class StyleRulesTest {
    private val sources = File("src/main/kotlin")

    private val patterns = listOf(Regex("""\bColor\(0x"""), Regex("""\bfontSize\s*="""))

    /** Files that may keep literals, with the reason. */
    private val allowed = mapOf(
        "AppStyle.kt" to "the one place they are defined",
        "FloorMap.kt" to "the warehouse map is a drawing: its own palette and label sizes on a canvas",
    )

    fun offenders(root: File = sources): List<String> = root.walkTopDown()
        .filter { it.isFile && it.extension == "kt" && it.name !in allowed }
        .flatMap { file ->
            file.readLines().mapIndexedNotNull { i, line ->
                val code = line.substringBefore("//")
                if (patterns.any { it.containsMatchIn(code) }) "${file.relativeTo(root)}:${i + 1}: ${line.trim()}" else null
            }
        }
        .toList()

    @Test
    fun `no literal colours or text sizes outside AppStyle`() {
        assertEquals("use AppColors / AppText (ui/AppStyle.kt)", emptyList<String>(), offenders())
    }

    @Test
    fun `the check catches a planted literal`() {
        val dir = kotlin.io.path.createTempDirectory("style").toFile()
        try {
            File(dir, "Planted.kt").writeText(
                """
                private val green = Color(0xFF2E7D32)
                fun a() { Text("x", fontSize = 22.sp) }
                fun b() { Text("x", color = AppColors.ok) }
                """.trimIndent(),
            )
            assertEquals(2, offenders(dir).size)
        } finally {
            dir.deleteRecursively()
        }
    }
}
