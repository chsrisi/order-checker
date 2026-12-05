import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Schemas } from '../api'
import { errorText } from '../lib/errors'

export type LogEntry = Record<string, unknown> & { cursor: string; message?: string; level?: string | null; logger?: string; timestamp?: string; request_id?: string; raw?: boolean }
export type LogFilters = { level: string | null; logger: string; q: string; requestId: string }

const PAGE = 200

/** The query string for [filters] and an optional page cursor. */
export function logQuery(filters: LogFilters, before?: string | null): string {
  const query = new URLSearchParams({ limit: String(PAGE) })
  if (filters.level) query.set('level', filters.level)
  if (filters.logger.trim()) query.set('logger', filters.logger.trim())
  if (filters.q.trim()) query.set('q', filters.q.trim())
  if (filters.requestId.trim()) query.set('request_id', filters.requestId.trim())
  if (before) query.set('before', before)
  return query.toString()
}

/** Dev → Logs (T11.5, DEV_SCOPE_DELTA DQ10-DQ11): the backend log, newest first, masked. */
export const useDevLogs = defineStore('devLogs', () => {
  const filters = ref<LogFilters>({ level: null, logger: '', q: '', requestId: '' })
  const entries = ref<LogEntry[]>([])
  const next = ref<string | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  /** The newest page, or (with [more]) the page after the last one shown. */
  async function load(more = false) {
    loading.value = true
    try {
      const page = await api().get<Schemas['LogPage']>(`/admin/dev/logs?${logQuery(filters.value, more ? next.value : null)}`)
      const rows = page.entries as LogEntry[]
      entries.value = more ? [...entries.value, ...rows] : rows
      next.value = page.next ?? null
      error.value = null
    } catch (e) {
      error.value = errorText(e)
    } finally {
      loading.value = false
    }
  }

  return { filters, entries, next, loading, error, load }
})
