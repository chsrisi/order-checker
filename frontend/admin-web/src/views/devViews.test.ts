import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type Component } from 'vue'
import { createPinia } from 'pinia'
import { NDialogProvider, NMessageProvider } from 'naive-ui'

/**
 * The Dev pages on a phone (acceptance 2026-12-05): their tables squeezed every column to a
 * letter wide (Accounts, Audit) or ran off the screen (Logs). Below the md breakpoint they show
 * cards instead, like Workers and Devices; on a desktop they keep the table.
 */
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      if (path.startsWith('/admin/dev/accounts')) return [{ username: 'gudang_supervisor', scope: 'admin', language: 'id' }]
      if (path.startsWith('/admin/dev/audit')) return [{ id: 1, at: '2026-12-05T10:00:00Z', actor: 'maint', action: 'account.password_reset', target: 'gudang_supervisor', ok: true }]
      if (path.startsWith('/admin/dev/logs')) return { entries: [{ cursor: '1:0', timestamp: '2026-12-05T10:00:00Z', level: 'ERROR', logger: 'app.sync', message: 'sync pass failed' }], next: null }
      return []
    },
  }),
}))

const views: Record<string, () => Promise<{ default: Component }>> = {
  accounts: () => import('./AccountsView.vue'),
  audit: () => import('./AuditView.vue'),
  logs: () => import('./LogsView.vue'),
}
const shown: Record<string, string> = { accounts: 'gudang_supervisor', audit: 'account.password_reset', logs: 'sync pass failed' }

let host: HTMLElement | null = null
afterEach(() => host?.remove())

async function mount(name: string, mobile: boolean): Promise<HTMLElement> {
  window.matchMedia = ((query: string) => ({ matches: mobile, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
  const view = (await views[name]!()).default
  host = document.createElement('div')
  document.body.append(host)
  const root = defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(view))) })
  createApp(root).use(createPinia()).mount(host)
  for (let i = 0; i < 5; i++) await nextTick()
  await new Promise((r) => setTimeout(r))
  return host
}

describe.each(Object.keys(views))('Dev → %s', (name) => {
  it('shows cards, not a table, on a phone', async () => {
    const el = await mount(name, true)
    expect(el.querySelector('.n-data-table')).toBeNull()
    expect(el.querySelector('.cards')?.textContent).toContain(shown[name])
  })

  it('keeps the table on a desktop', async () => {
    const el = await mount(name, false)
    expect(el.querySelector('.n-data-table')).not.toBeNull()
    expect(el.querySelector('.cards')).toBeNull()
  })
})
