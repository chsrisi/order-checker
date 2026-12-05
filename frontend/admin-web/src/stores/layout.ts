import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '../api'
import { ApiError } from '../api/http'
import { labelIndex, type Layout } from '../lib/locations'

/** Revalidate at most this often; the layout changes rarely (a file copy on the server). */
const FRESH_MS = 5 * 60_000

/**
 * The warehouse layout, for location labels (T13.7, MQ11d). Read from `GET /v2/layout` with its
 * ETag: a later `ensure()` costs a 304 when nothing changed. Without a layout (none installed,
 * invalid, offline) the console simply shows ids.
 */
export const useLayout = defineStore('layout', () => {
  const layout = ref<Layout | null>(null)
  const etag = ref<string | null>(null)
  let checkedAt = 0
  let pending: Promise<void> | null = null

  async function load() {
    checkedAt = Date.now()
    try {
      const response = await api().send('GET', '/v2/layout', undefined, etag.value ? { 'If-None-Match': etag.value } : {})
      layout.value = (await response.json()) as Layout
      etag.value = response.headers.get('ETag')
    } catch (e) {
      if (e instanceof ApiError && e.status === 304) return // unchanged
      // 404 / 503 / offline: keep what we had (or nothing); labels are a convenience
    }
  }

  /** Loads once, then revalidates when older than a few minutes. */
  function ensure(now = Date.now()): Promise<void> {
    if (pending) return pending
    if (layout.value && now - checkedAt < FRESH_MS) return Promise.resolve()
    pending = load().finally(() => (pending = null))
    return pending
  }

  const index = computed(() => labelIndex(layout.value))

  return { layout, etag, index, ensure, load }
})
