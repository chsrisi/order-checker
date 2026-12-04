package com.bakingholic.orderchecker.ops

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The Finder tray's content from the stock snapshot (T13.4, P-82, P-83). */
class FinderLogicTest {
    private val stocks = listOf(
        StockRow(1, "SKU-0012", 36, "203", "Ceramic mug"),
        StockRow(2, "SKU-0031", 12, "203 ", "Coaster set"),
        StockRow(3, "SKU-0031", 30, "210", "Coaster set"),
        StockRow(4, "sku-0031", 2, null, "Coaster set"),
        StockRow(5, "SKU-0040", 0, "203", "Teapot"),
        StockRow(6, "SKU-0050", 0, null, "Whisk"),
        StockRow(7, "SKU-0060", -1, "301", "Sieve"),
    )

    @Test
    fun oneLocation() {
        val s = itemStock(stocks, "SKU-0012")
        assertEquals(listOf(TrayLocation("203", 36)), s.locations)
        assertEquals("Ceramic mug", s.name)
        assertEquals(36, s.total)
        assertFalse(s.unrecorded)
    }

    @Test
    fun severalLocationsMostStockFirstPlusUnlocated() {
        val s = itemStock(stocks, "SKU-0031")
        assertEquals(listOf(TrayLocation("210", 30), TrayLocation("203", 12)), s.locations)
        assertEquals(2, s.unlocated)
        assertEquals(44, s.total)
    }

    @Test
    fun rowsAtZeroMeanNothingRecorded() {
        assertTrue(itemStock(stocks, "SKU-0040").unrecorded)
        assertTrue(itemStock(stocks, "SKU-0050").unrecorded)
        val none = itemStock(stocks, "NOPE", "Fallback")
        assertTrue(none.unrecorded)
        assertEquals("Fallback", none.name)
    }

    @Test
    fun aNegativeRowIsStillShown() {
        assertEquals(listOf(TrayLocation("301", -1)), itemStock(stocks, "SKU-0060").locations)
    }

    @Test
    fun anAssembledItemListsItsPartsWithTheirStock() {
        val parts = partsStock(stocks, listOf(Triple("SKU-0012", "Ceramic mug", 2), Triple("SKU-0050", "Whisk", 1)))
        assertEquals(2, parts[0].perItem)
        assertEquals(listOf(TrayLocation("203", 36)), parts[0].stock.locations)
        assertTrue(parts[1].stock.unrecorded)
    }

    @Test
    fun aLocationMatchesExactlyIgnoringCaseAndSpaces() {
        assertEquals("203", matchLocation(stocks, " 203 "))
        assertEquals("210", matchLocation(stocks, "210"))
        assertNull(matchLocation(stocks, "20"))
        assertNull(matchLocation(stocks, "SKU-0012"))
        assertNull(matchLocation(stocks, ""))
        assertEquals("A-01", matchLocation(listOf(StockRow(1, "X", 1, "A-01")), "a-01"))
    }

    @Test
    fun whatIsKeptAtALocation() {
        val here = itemsAt(stocks, "203")
        assertEquals(listOf("SKU-0012", "SKU-0031"), here.map { it.sku }) // teapot at 0 left out
        assertEquals(12, here[1].total)
    }
}
