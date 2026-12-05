package com.bakingholic.orderchecker.ui

import com.bakingholic.orderchecker.api.model.ContractRange
import com.bakingholic.orderchecker.api.model.MetaResponse
import org.junit.Assert.assertEquals
import org.junit.Test

/** P-91: the map needs the server's flag and this device's switch. */
class MapShownTest {
    private fun meta(vararg features: Pair<String, Boolean>) =
        MetaResponse("2.0", "production", ContractRange(1, 2), features.toMap(), "2.0", "single")

    @Test
    fun bothMustBeOn() {
        assertEquals(true, mapShown(meta("warehouse_map" to true), onDevice = true))
        assertEquals(false, mapShown(meta("warehouse_map" to true), onDevice = false))
        assertEquals(false, mapShown(meta("warehouse_map" to false), onDevice = true))
        assertEquals(false, mapShown(meta(), onDevice = true)) // an older server
        assertEquals(false, mapShown(null, onDevice = true))
    }
}
