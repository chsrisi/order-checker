package com.bakingholic.orderchecker.ops

import com.bakingholic.orderchecker.core.UiText
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The scan queue of Picking and Outbound (T12.2, SHOPEE_CLAIM_DELTA CQ2, P-59–P-61). */
@OptIn(ExperimentalCoroutinesApi::class)
class ScanQueueTest {
    /** A fake server: each send waits until the test answers it. */
    private class Server {
        val sent = mutableListOf<String>()
        val answers = mutableMapOf<String, CompletableDeferred<QueueOutcome>>()
        var inFlight = 0
        var maxInFlight = 0

        suspend fun send(value: String, note: (UiText) -> Unit): QueueOutcome {
            sent += value
            inFlight++
            maxInFlight = maxOf(maxInFlight, inFlight)
            if (value.startsWith("NOTE")) note(UiText.Raw("refreshing"))
            try {
                return answers.getOrPut(value) { CompletableDeferred() }.await()
            } finally {
                inFlight--
            }
        }

        fun answer(value: String, outcome: QueueOutcome) {
            answers.getOrPut(value) { CompletableDeferred() }.complete(outcome)
        }

        fun reset(value: String) {
            answers.remove(value)
        }
    }

    private fun TestScope.queue(server: Server) = ScanQueue(backgroundScope) { v, note -> server.send(v, note) }

    private fun ScanQueue.states() = lines.value.map { it.value to it.state }

    private val failed = QueueOutcome.Failed(UiText.Raw("offline"))

    @Test
    fun scansAreSentOneAtATimeInTheOrderScanned() = runTest {
        val server = Server()
        val q = queue(server)
        listOf("A", "B", "C").forEach { q.offer(it) }
        runCurrent()
        assertEquals(listOf("A"), server.sent)
        assertEquals(listOf("C" to QueueState.Queued, "B" to QueueState.Queued, "A" to QueueState.Sending()), q.states())
        assertEquals(3, q.waiting)

        server.answer("A", QueueOutcome.Done)
        server.answer("B", QueueOutcome.Done)
        server.answer("C", QueueOutcome.Done)
        runCurrent()
        assertEquals(listOf("A", "B", "C"), server.sent)
        assertEquals(1, server.maxInFlight)
        assertTrue(q.lines.value.isEmpty())
        assertEquals(0, q.waiting)
    }

    @Test
    fun aValueAlreadyWaitingIsNotQueuedTwice() = runTest {
        val server = Server()
        val q = queue(server)
        assertTrue(q.offer("A"))
        assertTrue(q.offer("B"))
        runCurrent()
        assertFalse(q.offer("A")) // sending
        assertFalse(q.offer("B")) // queued
        assertEquals(2, q.lines.value.size)
        server.answer("A", QueueOutcome.Done)
        server.answer("B", QueueOutcome.Done)
        runCurrent()
        assertEquals(listOf("A", "B"), server.sent)
    }

    @Test
    fun aFailureStaysRedUntilTheSameValueSucceeds() = runTest {
        val server = Server()
        val q = queue(server)
        q.offer("A")
        server.answer("A", failed)
        runCurrent()
        assertEquals(listOf("A" to QueueState.Failed(UiText.Raw("offline"))), q.states())
        assertEquals(0, q.waiting)

        advanceTimeBy(60_000) // no timer
        assertEquals(1, q.lines.value.size)

        server.reset("A")
        assertTrue(q.offer("A")) // the rescan replaces the red line
        runCurrent()
        assertEquals(listOf("A" to QueueState.Sending()), q.states())
        server.answer("A", QueueOutcome.Done)
        runCurrent()
        assertTrue(q.lines.value.isEmpty())
    }

    @Test
    fun aFailureCanBeDismissedButAWaitingLineCannot() = runTest {
        val server = Server()
        val q = queue(server)
        q.offer("A")
        q.offer("B")
        server.answer("A", failed)
        runCurrent()
        val (b, a) = q.lines.value
        q.dismiss(b.id)
        assertEquals(2, q.lines.value.size)
        q.dismiss(a.id)
        assertEquals(listOf("B"), q.lines.value.map { it.value })
    }

    @Test
    fun aThrowingSendFailsTheLineAndTheQueueGoesOn() = runTest {
        val q = ScanQueue(backgroundScope) { v, _ ->
            if (v == "A") throw IllegalStateException("timeout") else QueueOutcome.Done
        }
        q.offer("A")
        q.offer("B")
        runCurrent()
        assertEquals(listOf("A" to QueueState.Failed(UiText.Raw("timeout"))), q.states())
    }

    @Test
    fun aNeutralLineClearsAfterAMoment() = runTest {
        val server = Server()
        val q = queue(server)
        q.offer("A")
        server.answer("A", QueueOutcome.Neutral(UiText.Raw("A already scanned")))
        runCurrent()
        assertEquals(listOf("A" to QueueState.Neutral(UiText.Raw("A already scanned"))), q.states())
        advanceTimeBy(ScanQueue.NEUTRAL_MILLIS - 1)
        assertEquals(1, q.lines.value.size)
        advanceTimeBy(2)
        assertTrue(q.lines.value.isEmpty())
    }

    @Test
    fun aSecondStepShowsItsNote() = runTest {
        val server = Server()
        val q = queue(server)
        q.offer("NOTE1")
        runCurrent()
        assertEquals(listOf("NOTE1" to QueueState.Sending(UiText.Raw("refreshing"))), q.states())
    }

    @Test
    fun clearForgetsEveryLineAndSkipsWhatWasQueued() = runTest {
        val server = Server()
        val q = queue(server)
        q.offer("A")
        q.offer("B")
        runCurrent()
        q.clear()
        server.answer("A", QueueOutcome.Done)
        runCurrent()
        assertEquals(listOf("A"), server.sent)
        assertTrue(q.lines.value.isEmpty())
    }
}
