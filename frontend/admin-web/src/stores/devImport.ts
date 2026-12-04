import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Schemas } from '../api'
import { errorText } from '../lib/errors'

export type ImportReport = Schemas['ImportReport']
export type ImportTarget = 'items' | 'stocks' | 'bom' | 'bom_marketplace' | 'shopee_items' | 'all'
export type ImportMode = 'update' | 'seed'

export const IMPORT_TARGETS: ImportTarget[] = ['items', 'stocks', 'bom', 'bom_marketplace', 'shopee_items', 'all']

/** Apply is offered only for a clean dry run that the server kept (it has an `import_id`). */
export function canApply(report: ImportReport | null): boolean {
  return !!report && !report.applied && !!report.import_id && report.errors.length === 0
}

/**
 * Dev → Import (T11.6, DEV_SCOPE_DELTA DQ7-DQ9, P-53): upload = dry run; Apply names the
 * upload's `import_id`, so the same file, target and mode are applied.
 */
export const useDevImport = defineStore('devImport', () => {
  const report = ref<ImportReport | null>(null)
  const busy = ref(false)
  const error = ref<string | null>(null)

  async function run(work: () => Promise<ImportReport>) {
    busy.value = true
    error.value = null
    try {
      report.value = await work()
    } catch (e) {
      error.value = errorText(e)
    } finally {
      busy.value = false
    }
  }

  function upload(file: File, target: ImportTarget, mode: ImportMode) {
    const form = new FormData()
    form.append('file', file)
    form.append('target', target)
    form.append('mode', mode)
    report.value = null
    return run(() => api().post<ImportReport>('/admin/dev/imports', form))
  }

  function apply(confirm?: string) {
    const id = report.value?.import_id
    if (!id) return Promise.resolve()
    return run(() => api().post<ImportReport>(`/admin/dev/imports/${id}/apply`, confirm ? { confirm } : {}))
  }

  function reset() {
    report.value = null
    error.value = null
  }

  return { report, busy, error, upload, apply, reset }
})
