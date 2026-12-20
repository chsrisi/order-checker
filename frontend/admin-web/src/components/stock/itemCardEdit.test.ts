import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia } from 'pinia'
import { NMessageProvider } from 'naive-ui'

/** T22.6: Stock's item card offers *Edit item* to accounts that may change item data. */
vi.mock('../../api', () => ({
  api: () => ({
    get: async () => ({ sku: 'A1', item_name: 'Alpha', console_fields: [] }),
    page: async () => ({ items: [], total: 0 }),
    send: async () => new Response('{}'),
  }),
}))

let app: App
let host: HTMLElement
afterEach(() => {
  app.unmount()
  host.remove()
})

async function mount(perms: string[], bare = false) {
  const card = (await import('./ItemCard.vue')).default
  const { useAccount } = await import('../../stores/account')
  const pinia = createPinia()
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(NMessageProvider, () => h(card, { item: { sku: 'A1', name: 'Alpha', locations: [], total: 0 }, bare })) }))
  app.use(pinia)
  useAccount(pinia).permissions = new Set(perms)
  app.mount(host)
  await nextTick()
}

describe('item card: Edit item (T22.6)', () => {
  it('shows with warehouse.import', async () => {
    await mount(['console', 'warehouse.import'])
    expect(host.querySelector('[data-testid="item-card-edit"]')).not.toBeNull()
  })

  it('shows in the phone tray (bare card) too', async () => {
    await mount(['console', 'warehouse.import'], true)
    expect(host.querySelector('[data-testid="item-card-edit"]')).not.toBeNull()
  })

  it('is hidden without it', async () => {
    await mount(['console'])
    expect(host.querySelector('[data-testid="item-card-edit"]')).toBeNull()
  })
})
