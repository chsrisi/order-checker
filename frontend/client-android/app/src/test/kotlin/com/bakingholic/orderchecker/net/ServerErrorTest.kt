package com.bakingholic.orderchecker.net

import com.bakingholic.orderchecker.core.en
import com.bakingholic.orderchecker.core.id
import com.bakingholic.orderchecker.ops.ActionResult
import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** T10.4: server error codes shown in the chosen language, `detail` otherwise. */
class ServerErrorTest {
    @Test
    fun parsesDetailCodeAndParams() {
        val error = ServerError.parse(
            """{"detail":"Only 1 of A picked, 3 requested","code":"pick_quantity_exceeded","params":{"sku":"A","picked":"1","requested":"3"}}""",
        )
        assertEquals(ServerError("Only 1 of A picked, 3 requested", "pick_quantity_exceeded", mapOf("sku" to "A", "picked" to "1", "requested" to "3")), error)
    }

    @Test
    fun anOlderServerOrABrokenBodyStillParses() {
        assertEquals(ServerError("Order already completed"), ServerError.parse("""{"detail":"Order already completed"}"""))
        assertEquals(ServerError(null), ServerError.parse("<html>502</html>"))
        assertEquals(ServerError(null), ServerError.parse("[]"))
        // 422 sends a list: kept as its JSON text, as before
        assertTrue(ServerError.parse("""{"detail":[{"msg":"x"}]}""").detail!!.startsWith("[{"))
    }

    @Test
    fun aKnownCodeIsShownInTheChosenLanguage() {
        val failed = ActionResult.Failed(409, "Server words", "task_wrong_location", mapOf("sku" to "A01_001", "location" to "203"))
        assertEquals("Wrong location: A01_001 is at 203.", failed.message.en)
        assertEquals("Lokasi salah: A01_001 ada di 203.", failed.message.id)
        val over = errorText("pick_quantity_exceeded", mapOf("sku" to "A", "picked" to "1", "requested" to "3"))
        assertEquals("Only 1 of A picked, 3 requested.", over.en)
        assertEquals("Baru 1 A yang diambil, diminta 3.", over.id)
    }

    @Test
    fun aClaimConflictNamesTheHolder() { // T12.3
        val held = ActionResult.Failed(409, "Order is already assigned to another operator", "order_claimed_by_other", mapOf("owner" to "bob"))
        assertEquals("bob is working on this order.", held.message.en)
        assertEquals("Pesanan sedang dikerjakan bob.", held.message.id)
        // an older server without the name: its own words
        assertEquals("Order is already assigned to another operator", ActionResult.Failed(409, "Order is already assigned to another operator", "order_claimed_by_other").message.en)
    }

    @Test
    fun anUnknownCodeNoCodeOrAMissingParamShowsDetail() {
        assertEquals("Something new", ActionResult.Failed(409, "Something new", "brand_new_code").message.en)
        assertEquals("Order already completed", ActionResult.Failed(409, "Order already completed").message.en)
        assertEquals("Item 'X' not found", ActionResult.Failed(404, "Item 'X' not found", "item_not_found").message.en)
        assertNull(errorText(null, emptyMap()))
    }

    @Test
    fun loginAndDeviceCodesReuseTheExistingTexts() {
        assertEquals(UiText.res(R.string.login_wrong_password).en, errorText("invalid_credentials", emptyMap()).en)
        assertEquals(UiText.res(R.string.login_device_revoked).en, errorText("device_revoked", emptyMap()).en)
    }

    /** Each code's resource takes exactly its params, in both languages. */
    @Test
    fun everyKnownCodeHasMatchingArgumentsInBothLanguages() {
        for (dir in listOf("values", "values-en")) {
            for (code in KNOWN_ERROR_CODES) {
                val params = errorParams(code)
                val text = errorText(code, params.associateWith { "<$it>" })
                assertTrue("$code has no text", text != null)
                val resolved = if (dir == "values") text.id!! else text.en!!
                params.forEach { assertTrue("$dir: $code does not show $it: $resolved", "<$it>" in resolved) }
                assertTrue("$dir: $code left an argument: $resolved", "%" !in resolved)
            }
        }
    }

    /** The app only translates codes the server documents (docs/API.md "Error codes"). */
    @Test
    fun everyKnownCodeIsDocumented() {
        val api = File("../../../docs/API.md").readText()
        val missing = KNOWN_ERROR_CODES.filter { "`$it`" !in api }
        assertEquals(emptyList<String>(), missing)
    }
}
