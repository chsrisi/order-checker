package com.bakingholic.orderchecker.ui

import com.bakingholic.orderchecker.ws.WsClient.State
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ConnectionBannerTest {
    private val grace = CONNECTION_BANNER_GRACE_MILLIS

    private fun kotlinx.coroutines.test.TestScope.run(
        ws: MutableStateFlow<State>,
        home: MutableStateFlow<Boolean>,
        block: (() -> Boolean) -> Unit,
    ) {
        var shown = false
        val job = backgroundScope.launch(UnconfinedTestDispatcher(testScheduler)) {
            connectionBannerVisible(ws, home).collect { shown = it }
        }
        testScheduler.runCurrent()
        block { shown }
        job.cancel()
    }

    @Test
    fun appearsOnlyAfterTheGraceAndHidesWhenConnected() = runTest {
        val ws = MutableStateFlow(State.DISCONNECTED)
        run(ws, MutableStateFlow(true)) { shown ->
            advanceTimeBy(grace - 1); assertFalse(shown())
            advanceTimeBy(2); assertTrue(shown())
            ws.value = State.CONNECTED; testScheduler.runCurrent(); assertFalse(shown())
        }
    }

    @Test
    fun retryCyclesDoNotRestartTheTimer() = runTest {
        val ws = MutableStateFlow(State.DISCONNECTED)
        run(ws, MutableStateFlow(true)) { shown ->
            advanceTimeBy(grace - 2_000)
            ws.value = State.CONNECTING; advanceTimeBy(1_000)
            ws.value = State.DISCONNECTED; advanceTimeBy(1_100)
            assertTrue(shown())
        }
    }

    @Test
    fun neverShownOutsideHomeAndTimerStartsWhenHomeIsReached() = runTest {
        val ws = MutableStateFlow(State.DISCONNECTED)
        val home = MutableStateFlow(false)
        run(ws, home) { shown ->
            advanceTimeBy(grace * 3); assertFalse(shown())
            home.value = true; advanceTimeBy(grace - 1); assertFalse(shown())
            advanceTimeBy(2); assertTrue(shown())
            home.value = false; testScheduler.runCurrent(); assertFalse(shown())
        }
    }
}
