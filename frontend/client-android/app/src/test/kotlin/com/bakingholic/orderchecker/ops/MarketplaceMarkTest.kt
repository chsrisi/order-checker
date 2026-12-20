package com.bakingholic.orderchecker.ops

import com.bakingholic.orderchecker.api.model.ShopeeOrderResponse
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** T18.10: the marketplace mark, with and without the order's `platform`. */
class MarketplaceMarkTest {
    // OpsRepository's settings: a list that fails to decode would show no orders at all.
    private val json = Json { ignoreUnknownKeys = true; explicitNulls = false }

    private fun decode(body: String): List<ShopeeOrderResponse> =
        json.decodeFromString(ListSerializer(ShopeeOrderResponse.serializer()), body)

    @Test
    fun namesTheKnownMarketplaces() {
        assertEquals("Shopee", marketplaceMark("shopee")?.name)
        assertEquals("Tokopedia", marketplaceMark("tokopedia")?.name)
        assertEquals("TikTok Shop", marketplaceMark("tiktok_shop")?.name)
        assertEquals(0xFF03AC0E, marketplaceMark("tokopedia")?.color)
    }

    @Test
    fun showsAnUnfamiliarPlatformAsItCameInGrey() {
        val mark = marketplaceMark("TIKTOK_SHOP_APP")
        assertEquals("TIKTOK_SHOP_APP", mark?.name)
        assertEquals(0xFF8A8A8A, mark?.color)
    }

    @Test
    fun noPlatformNoMark() {
        assertNull(marketplaceMark(null))
        assertNull(marketplaceMark(" "))
    }

    @Test
    fun decodesOrdersWithAndWithoutThePlatform() {
        val orders = decode(
            """[
              {"order_sn":"251120ABCDEFGH","ship_by":"2025-11-21T00:00:00Z","status":"READY_TO_SHIP"},
              {"order_sn":"579000000000000001","platform":"tokopedia","ship_by":"2026-12-13T00:00:00Z",
               "status":"READY_TO_SHIP","shipping_carrier":"Gojek","delivery_option":"Same-day delivery",
               "info":[{"id":1,"tracking_number":"GK-1","live":true}],"future_field":{"x":1}},
              {"order_sn":"579000000000000002","platform":null,"ship_by":"2026-12-13T00:00:00Z","status":"PROCESSED"}
            ]""",
        )
        assertEquals(3, orders.size)
        // An older server leaves the field out: Shopee, as every order was before v3.
        assertEquals("Shopee", marketplaceMark(orders[0].platform)?.name)
        assertEquals("579000000000000001", orders[1].orderSn)
        assertEquals("Tokopedia", marketplaceMark(orders[1].platform)?.name)
        assertEquals("Same-day delivery", orders[1].deliveryOption)
        assertNull(marketplaceMark(orders[2].platform))
    }
}
