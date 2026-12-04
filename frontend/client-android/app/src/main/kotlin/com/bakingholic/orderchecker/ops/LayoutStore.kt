package com.bakingholic.orderchecker.ops

import java.io.File
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * The warehouse layout for the Finder map and the location labels (T13.8): fetched from
 * `GET /v2/layout` at most every [maxAgeMillis], kept in [file] so it also works offline. A
 * failed or unreadable answer keeps what is there. Not dropped on logout: it isn't per worker.
 *
 * The whole layout (~21 KB) is fetched, without `If-None-Match`: `ApiRequest` has no headers on
 * this branch (step 8 adds them; switch to the ETag then).
 */
class LayoutStore(
    private val fetch: suspend () -> ActionResult<String>,
    private val file: File?,
    private val clock: () -> Long = System::currentTimeMillis,
    private val maxAgeMillis: Long = 10 * 60_000L,
) {
    private val _index = MutableStateFlow(LocationIndex.EMPTY)
    val index: StateFlow<LocationIndex> = _index
    private val mutex = Mutex()
    private var fetchedAt: Long? = null
    private var fileRead = false

    /** Loads the cached copy first, then asks the server when the copy is old. */
    suspend fun refresh(force: Boolean = false) = mutex.withLock {
        if (!fileRead) {
            fileRead = true
            file?.takeIf { it.exists() }?.let { f -> runCatching { f.readText() }.getOrNull()?.let(::parseLayout)?.let { _index.value = LocationIndex(it) } }
        }
        val last = fetchedAt
        if (!force && last != null && clock() - last < maxAgeMillis) return@withLock
        when (val r = fetch()) {
            is ActionResult.Ok -> {
                fetchedAt = clock()
                val layout = parseLayout(r.value) ?: return@withLock
                _index.value = LocationIndex(layout)
                file?.let { f -> runCatching { f.parentFile?.mkdirs(); f.writeText(r.value) } }
            }
            is ActionResult.Failed -> if (r.code == 404) {
                fetchedAt = clock() // no layout installed: don't ask on every tray
            }
        }
    }
}
