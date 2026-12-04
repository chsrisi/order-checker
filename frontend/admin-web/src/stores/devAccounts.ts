import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Schemas } from '../api'
import { errorText } from '../lib/errors'

export type ConsoleAccount = Schemas['UserResponse']
export type AuditEntry = Schemas['AuditEntry']

const account = (name: string) => `/admin/dev/accounts/${encodeURIComponent(name)}`
const PAGE = 50

/** Dev → Accounts and Dev → Audit (T11.3, DEV_SCOPE_DELTA DQ2-DQ4, DQ13). */
export const useDevAccounts = defineStore('devAccounts', () => {
  const list = ref<ConsoleAccount[]>([])
  const error = ref<string | null>(null)
  const audit = ref<AuditEntry[]>([])
  const auditEnd = ref(false)
  const auditError = ref<string | null>(null)

  async function load() {
    try {
      list.value = await api().get<ConsoleAccount[]>('/admin/dev/accounts')
      error.value = null
    } catch (e) {
      error.value = errorText(e)
    }
  }

  async function create(username: string, password: string) {
    await api().post('/admin/dev/accounts', { username, password })
    await load()
  }

  async function resetPassword(username: string, password: string) {
    await api().post(`${account(username)}/password`, { password })
  }

  async function remove(username: string) {
    await api().delete(account(username))
    list.value = list.value.filter((a) => a.username !== username)
  }

  /** The newest page, or (with [more]) the page before the last row shown. */
  async function loadAudit(more = false) {
    const before = more ? audit.value.at(-1)?.id : undefined
    try {
      const page = await api().get<AuditEntry[]>(`/admin/dev/audit?limit=${PAGE}${before ? `&before=${before}` : ''}`)
      audit.value = more ? [...audit.value, ...page] : page
      auditEnd.value = page.length < PAGE
      auditError.value = null
    } catch (e) {
      auditError.value = errorText(e)
    }
  }

  return { list, error, audit, auditEnd, auditError, load, create, resetPassword, remove, loadAudit }
})
