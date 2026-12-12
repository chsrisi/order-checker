import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { redirectParams, redirectSource } from '../lib/redirectAddress'

/**
 * Dev → Marketplaces (was Dev → Shopee): Shopee and TikTok Shop / Tokopedia under one unlock. A
 * redirect that comes back to the page fills the right form; either can be pasted instead.
 */
const calls: { method: string; path: string; body?: unknown; headers?: Record<string, string> }[] = []
const STATUS = { configured: true, service_id_set: true, connected: false, shop_id: null, shop_name: null, shop_region: null, access_days_left: null, authorization_days_left: null }
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push({ method: 'get', path })
      if (path === '/admin/tiktok-connection') return STATUS
      if (path === '/admin/shopee-config') return { access_token: 'a', refresh_token: 'r', current_ip: 'x' }
      return {}
    },
    post: async (path: string, body?: unknown, headers?: Record<string, string>) => {
      calls.push({ method: 'post', path, body, headers })
      if (path === '/admin/shopee-config/unlock') return { token: 'CFG', expires_in: 120 }
      if (path === '/admin/tiktok-connection/connect') return { ...STATUS, connected: true, shop_id: '7000', shop_name: 'Toko', authorization_days_left: 90, access_days_left: 7 }
      return {}
    },
  }),
}))

let app: App | undefined
let host: HTMLElement | undefined
afterEach(() => {
  app?.unmount()
  host?.remove()
  calls.length = 0
})
const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}

async function mount(path: string) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const View = (await import('./DevMarketplacesView.vue')).default
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/dev/marketplaces', name: 'devMarketplaces', component: View },
      { path: '/dev/shopee', redirect: (to) => ({ name: 'devMarketplaces', query: to.query }) },
    ],
  })
  await router.push(path)
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(View))) }))
  app.use(pinia).use(router).mount(host)
  await settle()
  return { root: host, router }
}

function type(root: HTMLElement, test: string, value: string) {
  const input = root.querySelector<HTMLInputElement>(`[data-test="${test}"] input`)!
  input.value = value
  input.dispatchEvent(new Event('input'))
}

describe('redirect addresses', () => {
  it('reads code, state and shop id from a whole address or just its query', () => {
    expect(redirectParams('https://x.example/cb?code=C&state=S')).toEqual({ code: 'C', state: 'S', shopId: null })
    expect(redirectParams('?code=C&shop_id=88')).toEqual({ code: 'C', state: null, shopId: '88' })
    expect(redirectParams('code=C')).toEqual({ code: 'C', state: null, shopId: null })
    expect(redirectParams('https://x.example/cb?state=S')).toBeNull()
    expect(redirectParams('  ')).toBeNull()
    expect(redirectSource({ code: 'C', state: 'S', shopId: null })).toBe('tiktok')
    expect(redirectSource({ code: 'C', state: null, shopId: '88' })).toBe('shopee')
  })
})

describe('Dev → Marketplaces', () => {
  it('shows Shopee and TikTok Shop; the TikTok status loads without the unlock', async () => {
    const { root } = await mount('/dev/marketplaces')
    expect(root.textContent).toContain('Shopee')
    expect(root.querySelector('[data-test="tiktok-card"]')?.textContent).toContain('Not connected')
    expect(calls.some((c) => c.path === '/admin/tiktok-connection')).toBe(true)
    // locked: nothing can be started
    expect(root.querySelector<HTMLButtonElement>('[data-test="tiktok-authorize"]')!.disabled).toBe(true)
    expect(root.querySelector<HTMLButtonElement>('[data-test="tiktok-connect"]')!.disabled).toBe(true)
  })

  it("TikTok's redirect back to the page fills the TikTok form, not Shopee's, and leaves the address bar", async () => {
    const { root, router } = await mount('/dev/marketplaces?code=TTCODE&state=ST')
    expect(root.querySelector('[data-test="tiktok-arrived"]')).not.toBeNull()
    expect(router.currentRoute.value.query).toEqual({})
    const shopeeCode = [...root.querySelectorAll<HTMLInputElement>('input')].find((i) => i.value === 'TTCODE')
    expect(shopeeCode).toBeUndefined()
  })

  it("an old Dev → Shopee link or Shopee's redirect still lands here with the code for Shopee", async () => {
    const { root, router } = await mount('/dev/shopee?code=SHCODE&shop_id=88')
    expect(router.currentRoute.value.name).toBe('devMarketplaces')
    expect([...root.querySelectorAll<HTMLInputElement>('input')].some((i) => i.value === 'SHCODE')).toBe(true)
    expect(root.querySelector('[data-test="tiktok-arrived"]')).toBeNull()
  })

  it('a pasted Shopee address fills the code and the shop', async () => {
    const { root } = await mount('/dev/marketplaces')
    type(root, 'shopee-address', 'https://ops.example/console/dev/marketplaces?code=PASTED&shop_id=4242')
    await settle()
    const values = [...root.querySelectorAll<HTMLInputElement>('input')].map((i) => i.value)
    expect(values).toContain('PASTED')
    expect(values).toContain('4242')
  })

  it('TikTok: unlock, paste the address, Connect sends code and state with the unlock token', async () => {
    const { root } = await mount('/dev/marketplaces')
    const { useShopeeConfig } = await import('../stores/shopeeConfig')
    await useShopeeConfig().unlock('pw')
    await settle()
    type(root, 'tiktok-address', 'https://partner.example/redirect?code=TTCODE&state=ST')
    await settle()
    const connect = root.querySelector<HTMLButtonElement>('[data-test="tiktok-connect"]')!
    expect(connect.disabled).toBe(false)
    connect.click()
    await settle()
    const sent = calls.find((c) => c.path === '/admin/tiktok-connection/connect')!
    expect(sent.body).toEqual({ code: 'TTCODE', state: 'ST', shop_id: null, dev_shop: false })
    expect(sent.headers).toEqual({ 'X-Config-Token': 'CFG' })
    expect(root.querySelector('[data-test="tiktok-status"]')?.textContent).toContain('Toko')
  })
})
