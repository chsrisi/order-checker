package com.bakingholic.orderchecker.ops

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Layout parsing, the location matchers, labels and typed input (T13.8, P-89, P-90). */
class WarehouseLayoutTest {
    /** Two floors; a 4×3 grid of 10-unit cells each. Sample bins in the A-01 style (fixture). */
    private fun layout(rule: String = "exact") = """
        {"version":2,"locationRule":"$rule","floors":[
          {"index":2,"name":"Lantai 2","grid":{"colX":[0,10,20,30,40],"rowY":[0,10,20,30]},
           "outlines":{"below":[[1,1]],"right":[[1,1]]},
           "regions":[
             {"id":"L2-203","kind":"cluster","name":"203","labelAt":[5,5],"cells":[[1,1,1]],"locations":["203"],"label":"L2 Cluster 1"},
             {"id":"L2-a","kind":"cluster","name":"A","labelAt":[25,5],"cells":[[1,2,3]],"locations":["A-01","A-02"],"label":"L2 Rak A"},
             {"id":"L2-cluster-1","kind":"cluster","name":null,"labelAt":null,"cells":[[3,4,4]],"locations":[],"label":null},
             {"id":"L2-lift","kind":"lift","name":"Lift","labelAt":[35,5],"cells":[[1,4,4]]},
             {"id":"L2-floor","kind":"floor","name":null,"labelAt":null,"cells":[[2,1,4],[3,1,3]]}
           ]},
          {"index":3,"name":"Lantai 3","grid":{"colX":[0,10],"rowY":[0,10]},
           "outlines":{"below":[],"right":[]},
           "regions":[{"id":"L3-301","kind":"cluster","name":"301","labelAt":[5,5],"cells":[[1,1,1]],"locations":["301"],"label":"L3 Cluster 1"}]}
        ],"connectors":{"stairs":[],"lift":["L2-lift"]}}
    """.trimIndent()

    private val index = LocationIndex(parseLayout(layout()))

    @Test
    fun parsesV2AndRefusesAnythingElse() {
        assertEquals(2, parseLayout(layout())!!.floors.size)
        assertNull(parseLayout("""{"version":1,"floors":[]}"""))
        assertNull(parseLayout("not json"))
        assertFalse(LocationIndex.EMPTY.hasLayout)
    }

    @Test
    fun exactMatchIgnoresCaseAndSpaces() {
        assertEquals("L2-203", index.clusterFor(" 203 ")!!.region.id)
        assertEquals("L2-a", index.clusterFor("a-02")!!.region.id)
        assertNull(index.clusterFor("A-01-3"))
        assertNull(index.clusterFor("999"))
        assertNull(index.clusterFor(null))
    }

    @Test
    fun prefixMatchTakesTheLongest() {
        val prefix = LocationIndex(parseLayout(layout("prefix")))
        assertEquals("L2-a", prefix.clusterFor("A-01-3")!!.region.id)
        assertEquals("L2-203", prefix.clusterFor("203-2")!!.region.id)
        assertNull(prefix.clusterFor("20"))
    }

    @Test
    fun labelsShowWithTheIdOrTheIdAlone() {
        assertEquals("L2 Cluster 1 · 203", index.displayLocation("203"))
        assertEquals("999", index.displayLocation("999"))
        assertEquals("203", LocationIndex.EMPTY.displayLocation("203"))
        assertEquals("L2 Cluster 1 · 203, 999, L2 Rak A · A-01", index.displayLocations("203, 999,A-01"))
    }

    @Test
    fun typedInputIdFirstThenLabelElseAsTyped() {
        assertEquals("203", index.fromInput(" 203 "))
        assertEquals("203", index.fromInput("l2   cluster 1"))
        assertEquals("A-01", index.fromInput("L2 RAK A")) // the cluster's first location
        assertEquals("Gudang belakang", index.fromInput(" Gudang belakang "))
        assertEquals("L2 Cluster 1", LocationIndex.EMPTY.fromInput(" L2 Cluster 1 "))
    }

    @Test
    fun aTapFindsTheClusterBeforeTheFloor() {
        val floor = parseLayout(layout())!!.floors[0]
        assertEquals("L2-203", regionAt(floor, 5.0, 5.0)!!.id)
        assertEquals("L2-a", regionAt(floor, 29.0, 9.0)!!.id)
        assertEquals("L2-floor", regionAt(floor, 15.0, 15.0)!!.id)
        assertEquals("L2-lift", regionAt(floor, 35.0, 5.0)!!.id)
        assertNull(regionAt(floor, 45.0, 5.0))
        assertNull(regionAt(floor, -1.0, 5.0))
    }

    @Test
    fun theMapPlanStartsOnTheFloorWithTheMostStock() {
        val plan = mapPlan(index, listOf(TrayLocation("203", 5), TrayLocation("301", 40), TrayLocation("A-01", 1), TrayLocation("101", 9)))
        assertEquals(listOf(3 to 1, 2 to 2), plan.floors.map { it.first.index to it.second })
        assertEquals(setOf("L2-203", "L3-301", "L2-a"), plan.highlighted)
        assertEquals(listOf("101"), plan.notOnMap)
        assertTrue(mapPlan(LocationIndex.EMPTY, listOf(TrayLocation("203", 1))).floors.isEmpty())
    }
}
