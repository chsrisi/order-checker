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
 * Each check sends the last ETag as `If-None-Match`, so an unchanged layout costs a 304, not the
 * ~21 KB; the ETag is kept next to the file (`<file>.etag`).
 */
/** A layout answer: the JSON text and its ETag. */
data class LayoutAnswer(val text: String, val etag: String?)

class LayoutStore(
    /** The layout, given the last ETag; `Ok(null)` = unchanged (304). */
    private val fetch: suspend (etag: String?) -> ActionResult<LayoutAnswer?>,
    private val file: File?,
    private val clock: () -> Long = System::currentTimeMillis,
    private val maxAgeMillis: Long = 10 * 60_000L,
) {
    private val _index = MutableStateFlow(LocationIndex.EMPTY)
    val index: StateFlow<LocationIndex> = _index
    private val mutex = Mutex()
    private var fetchedAt: Long? = null
    private var fileRead = false
    private var etag: String? = null
    private val etagFile: File? get() = file?.let { File(it.path + ".etag") }

    /** Loads the cached copy first, then asks the server when the copy is old. */
    suspend fun refresh(force: Boolean = false) = mutex.withLock {
        if (!fileRead) {
            fileRead = true
            val cached = file?.takeIf { it.exists() }?.let { f -> runCatching { f.readText() }.getOrNull()?.let(::parseLayout) }
            if (cached != null) {
                _index.value = LocationIndex(cached)
                // Only a usable copy may claim its ETag; otherwise a 304 would leave nothing.
                etag = etagFile?.takeIf { it.exists() }?.let { runCatching { it.readText().trim() }.getOrNull() }?.ifEmpty { null }
            }
        }
        val last = fetchedAt
        if (!force && last != null && clock() - last < maxAgeMillis) return@withLock
        when (val r = fetch(etag.takeIf { _index.value.hasLayout })) {
            is ActionResult.Ok -> {
                fetchedAt = clock()
                val answer = r.value ?: return@withLock // 304: what we have is current
                val layout = parseLayout(answer.text) ?: return@withLock
                _index.value = LocationIndex(layout)
                etag = answer.etag
                file?.let { f ->
                    runCatching {
                        f.parentFile?.mkdirs()
                        f.writeText(answer.text)
                        etagFile?.writeText(answer.etag.orEmpty())
                    }
                }
            }
            is ActionResult.Failed -> if (r.code == 404) {
                fetchedAt = clock() // no layout installed: don't ask on every tray
            }
        }
    }
}
