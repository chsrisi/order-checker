package com.bakingholic.orderchecker.settings

import com.bakingholic.orderchecker.BuildConfig
import org.junit.Assert.assertFalse
import org.junit.Test

/**
 * A development build never starts at production (CLAUDE.md, environment notes): the debug
 * build's default server is a local backend, the production address belongs to release builds
 * only (`app/build.gradle.kts`).
 */
class DevelopmentServerTest {
    @Test
    fun `the debug build does not default to the production server`() {
        assertFalse(BuildConfig.DEFAULT_SERVER, BuildConfig.DEFAULT_SERVER.contains("192.168.1.50"))
    }
}
