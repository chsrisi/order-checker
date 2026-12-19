package com.bakingholic.orderchecker.ui

import androidx.activity.ComponentActivity
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import com.bakingholic.orderchecker.ops.LineState
import com.bakingholic.orderchecker.ops.OrderState
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * One colour per picking state on every screen (CODE_RULES §2.4): Picking and Tasks both use
 * `orderStateColor` / `lineStateColor`. Tasks drew a picked order grey before, Picking green.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [30], application = android.app.Application::class)
class StateColorsTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    @Test
    fun `order and line states map to the same colours`() {
        val seen = mutableMapOf<String, Color>()
        var error = Color.Unspecified
        var neutral = Color.Unspecified
        compose.setContent {
            MaterialTheme {
                error = MaterialTheme.colorScheme.error
                neutral = MaterialTheme.colorScheme.onSurfaceVariant
                OrderState.entries.forEach { seen["order ${it.name}"] = orderStateColor(it) }
                LineState.entries.forEach { seen["line ${it.name}"] = lineStateColor(it) }
            }
        }
        compose.waitForIdle()
        assertEquals(AppColors.ok, seen["order DONE"])
        assertEquals(AppColors.ok, seen["line DONE"])
        assertEquals(AppColors.warning, seen["order PARTIAL"])
        assertEquals(AppColors.warning, seen["line PARTIAL"])
        assertEquals(error, seen["order EXTRA"])
        assertEquals(error, seen["line OVER"])
        assertEquals(neutral, seen["order NOT_STARTED"])
        assertEquals(neutral, seen["line NONE"])
    }
}
