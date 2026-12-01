package com.bakingholic.orderchecker.core

import org.junit.Assert.assertEquals
import org.junit.Test

class UiTextTest {
    /** Resolves ids to "#id(args)" so the test sees what was asked for. */
    private val strings = object : Strings {
        override fun get(id: Int, args: List<Any>) = "#$id$args"
        override fun quantity(id: Int, count: Int, args: List<Any>) = "#$id/$count$args"
    }

    @Test
    fun `raw text is shown as is`() {
        assertEquals("Order already completed", UiText.Raw("Order already completed").resolve(strings))
    }

    @Test
    fun `resource with arguments, nested text resolved first`() {
        val text = UiText.res(1, "A", UiText.res(2), 3)
        assertEquals("#1[A, #2[], 3]", text.resolve(strings))
    }

    @Test
    fun `plural passes the count`() {
        assertEquals("#5/2[2]", UiText.Plural(5, 2).resolve(strings))
    }

    @Test
    fun `a string message equals its raw form`() {
        assertEquals(
            com.bakingholic.orderchecker.ui.ops.UiMessage(UiText.Raw("x"), isError = true),
            com.bakingholic.orderchecker.ui.ops.UiMessage("x", isError = true),
        )
    }
}
