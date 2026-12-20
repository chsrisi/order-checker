import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Schemas } from '../api'

export type Account = Schemas['AccountResponse']

/** A permission of `src/permissions.py` (`Perm`). */
export type Permission = 'console' | 'shopee.ip' | 'shopee.credentials' | 'orders.work' | 'admins.manage' | 'audit.read' | 'logs.read' | 'warehouse.import' | 'labels.print' | 'marketplace.alerts'

/**
 * The logged-in account's permissions (T11.2, P-49), from `GET /admin/me` at every session start.
 * Pages and actions are shown by permission, never by role name. Until it has loaded, nothing
 * beyond `console` (implied by being logged in) is assumed.
 */
export const useAccount = defineStore('account', () => {
  const permissions = ref<ReadonlySet<string>>(new Set())
  const loaded = ref(false)

  async function load() {
    try {
      const me = await api().get<Account>('/admin/me')
      permissions.value = new Set(me.permissions)
      loaded.value = true
    } catch {
      // keeps what it had; a later session start tries again
    }
  }

  function clear() {
    permissions.value = new Set()
    loaded.value = false
  }

  function can(permission: Permission): boolean {
    return permissions.value.has(permission)
  }

  return { permissions, loaded, load, clear, can }
})
