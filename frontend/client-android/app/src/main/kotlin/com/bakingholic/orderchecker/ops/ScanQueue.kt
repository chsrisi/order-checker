package com.bakingholic.orderchecker.ops

import com.bakingholic.orderchecker.core.UiText
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** What became of one scan the queue sent. */
sealed interface QueueOutcome {
    /** Saved: the line goes away. */
    data object Done : QueueOutcome

    /**
     * Not saved: the line turns red and stays until the same value succeeds or is dismissed.
     * [heldBy]: the worker holding the scanned order, so the line can offer a takeover (T12.4).
     */
    data class Failed(val reason: UiText, val heldBy: String? = null) : QueueOutcome

    /** Nothing to redo (an outbound label already recorded): shown grey for a moment. */
    data class Neutral(val reason: UiText) : QueueOutcome
}

sealed interface QueueState {
    /** Waiting its turn. */
    data object Queued : QueueState

    /** Being sent; [note] says what is happening when it takes a second step ("refreshing"). */
    data class Sending(val note: UiText? = null) : QueueState

    data class Failed(val reason: UiText, val heldBy: String? = null) : QueueState

    data class Neutral(val reason: UiText) : QueueState
}

data class QueueLine(val id: Long, val value: String, val state: QueueState) {
    /** Orange: queued or being sent. */
    val waiting: Boolean get() = state is QueueState.Queued || state is QueueState.Sending
}

/**
 * The scans of one screen, sent one at a time in the order they were scanned (SHOPEE_CLAIM_DELTA
 * CQ2, plan P-59–P-61). A scan never waits for the previous one to finish and is never dropped:
 * it gets a line, orange while queued or sending, removed on success, red on failure.
 *
 * A value already waiting is not queued twice. Rescanning a red (or grey) value replaces its line.
 * In memory only: lines still waiting when the app is killed are lost (P-62).
 */
class ScanQueue(
    private val scope: CoroutineScope,
    private val neutralMillis: Long = NEUTRAL_MILLIS,
    private val send: suspend (value: String, note: (UiText) -> Unit) -> QueueOutcome,
) {
    private val _lines = MutableStateFlow<List<QueueLine>>(emptyList())

    /** Newest first. */
    val lines: StateFlow<List<QueueLine>> = _lines
    private val ids = Channel<Long>(Channel.UNLIMITED)
    private var nextId = 0L

    /** How many scans are queued or being sent. */
    val waiting: Int get() = _lines.value.count { it.waiting }

    init {
        scope.launch {
            for (id in ids) process(id)
        }
    }

    /** Queues [value]; false when the same value is already waiting (nothing changes). */
    fun offer(value: String): Boolean {
        var added: QueueLine? = null
        _lines.update { lines ->
            if (lines.any { it.waiting && it.value == value }) return@update lines
            val line = QueueLine(++nextId, value, QueueState.Queued)
            added = line
            listOf(line) + lines.filterNot { it.value == value }
        }
        val line = added ?: return false
        ids.trySend(line.id)
        return true
    }

    /** Removes a red or grey line (the ×). Waiting lines can't be dismissed. */
    fun dismiss(id: Long) = _lines.update { lines -> lines.filterNot { it.id == id && !it.waiting } }

    /** Removes the red or grey line of [value], if any (it was dealt with another way). */
    fun resolve(value: String) = _lines.update { lines -> lines.filterNot { it.value == value && !it.waiting } }

    /** Forgets every line (logout); a scan being sent finishes without a line. */
    fun clear() = _lines.update { emptyList() }

    private fun set(id: Long, state: QueueState) =
        _lines.update { lines -> lines.map { if (it.id == id) it.copy(state = state) else it } }

    private fun remove(id: Long) = _lines.update { lines -> lines.filterNot { it.id == id } }

    private suspend fun process(id: Long) {
        val line = _lines.value.firstOrNull { it.id == id } ?: return // cleared meanwhile
        set(id, QueueState.Sending())
        val outcome = try {
            send(line.value) { note -> set(id, QueueState.Sending(note)) }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            QueueOutcome.Failed(UiText.Raw(e.message ?: e.javaClass.simpleName))
        }
        when (outcome) {
            QueueOutcome.Done -> remove(id)
            is QueueOutcome.Failed -> set(id, QueueState.Failed(outcome.reason, outcome.heldBy))
            is QueueOutcome.Neutral -> {
                set(id, QueueState.Neutral(outcome.reason))
                scope.launch {
                    delay(neutralMillis)
                    _lines.update { lines -> lines.filterNot { it.id == id && it.state is QueueState.Neutral } }
                }
            }
        }
    }

    companion object {
        const val NEUTRAL_MILLIS = 5_000L

        /** Lines shown under the scan field; the rest are only counted. */
        const val SHOWN = 5
    }
}
