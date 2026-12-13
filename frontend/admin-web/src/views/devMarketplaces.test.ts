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
const SHOPEE_STATUS = { configured: true, connected: true, reauth_required: false, shop_id: '77', shop_name: 'Toko Shopee', shop_region: 'ID', authorization_days_left: 300.4, refresh_days_left: 29.9, access_days_left: 0.125 }
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push({ method: 'get', path })
      if (path === '/admin/tiktok-connection') return STATUS
      if (path === '/admin/shopee-connection') return SHOPEE_STATUS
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
    expect(redirectParams(' BARECODE ')).toEqual({ code: 'BARECODE', state: null, shopId: null })
    expect(redirectParams('  ')).toBeNull()
    expect(redirectSource({ code: 'C', state: 'S', shopId: null })).toBe('tiktok')
    expect(redirectSource({ code: 'C', state: null, shopId: '88' })).toBe('shopee')
  })
})

describe('time left', () => {
  it('says days, then hours, then minutes, or expired; a dash when unknown', async () => {
    const { leftText } = await import('../lib/connectionTime')
    expect(leftText(11.4)).toBe('11 days left')
    expect(leftText(1)).toBe('1 day left')
    expect(leftText(0.125)).toBe('3 hours left')
    expect(leftText(0.02)).toBe('28 minutes left')
    expect(leftText(0.0001)).toBe('1 minute left')
    expect(leftText(0)).toBe('expired')
    expect(leftText(null)).toBe('—')
  })
})

describe('Dev → Marketplaces', () => {
  it('shows Shopee and TikTok Shop; the TikTok status loads without the unlock', async () => {
    const { root } = await mount('/dev/marketplaces')
    expect(root.querySelector('[data-test="shopee-card"]')?.textContent).toContain('Shopee')
    expect(root.querySelector('[data-test="tiktok-card"]')?.textContent).toContain('Not connected')
    expect(calls.some((c) => c.path === '/admin/tiktok-connection')).toBe(true)
    // locked: nothing can be started
    expect(root.querySelector<HTMLButtonElement>('[data-test="tiktok-authorize"]')!.disabled).toBe(true)
    expect(root.querySelector<HTMLButtonElement>('[data-test="tiktok-connect"]')!.disabled).toBe(true)
    expect(root.querySelector<HTMLButtonElement>('[data-test="shopee-authorize"]')!.disabled).toBe(true)
    expect(root.querySelector<HTMLButtonElement>('[data-test="shopee-connect"]')!.disabled).toBe(true)
  })

  it("TikTok's redirect back to the page fills the TikTok form, not Shopee's, and leaves the address bar", async () => {
    const { root, router } = await mount('/dev/marketplaces?code=TTCODE&state=ST')
    expect(root.querySelector('[data-test="tiktok-arrived"]')).not.toBeNull()
    expect(router.currentRoute.value.query).toEqual({})
    const shopeeCode = [...root.querySelectorAll<HTMLInputElement>('input')].find((i) => i.value === 'TTCODE')
    expect(shopeeCode).toBeUndefined()
  })

  it('both marketplaces use the same card: status, Authorize, address, shop, Connect', async () => {
    const { root } = await mount('/dev/marketplaces')
    for (const id of ['shopee', 'tiktok']) {
      for (const part of ['card', 'authorize', 'address', 'shop', 'connect']) {
        expect(root.querySelector(`[data-test="${id}-${part}"]`), `${id}-${part}`).not.toBeNull()
      }
    }
    expect(root.querySelector('[data-test="shopee-tokens"]')).not.toBeNull()
    expect(root.querySelector('[data-test="tiktok-tokens"]')).toBeNull()
  })

  it('Shopee shows its shop and what is left, loaded without the unlock', async () => {
    const { root } = await mount('/dev/marketplaces')
    const status = root.querySelector('[data-test="shopee-status"]')?.textContent ?? ''
    expect(status).toContain('Toko Shopee (77, ID)')
    expect(status).toContain('300 days left')
    expect(status).toContain('29 days left')
    expect(status).toContain('3 hours left')
    expect(root.querySelector('[data-test="shopee-card"]')?.textContent).toContain('Connected')
  })

  it('Shopee asks to authorize again when the refresh token was refused', async () => {
    Object.assign(SHOPEE_STATUS, { reauth_required: true })
    try {
      const { root } = await mount('/dev/marketplaces')
      const card = root.querySelector('[data-test="shopee-card"]')?.textContent ?? ''
      expect(card).toContain('Authorize again')
      expect(card).toContain('the order sync stopped')
    } finally {
      Object.assign(SHOPEE_STATUS, { reauth_required: false })
    }
  })

  it("an old Dev → Shopee link or Shopee's redirect lands here; Connect exchanges its code and shop", async () => {
    const { root, router } = await mount('/dev/shopee?code=SHCODE&shop_id=88')
    expect(router.currentRoute.value.name).toBe('devMarketplaces')
    expect(root.querySelector('[data-test="shopee-arrived"]')).not.toBeNull()
    expect(root.querySelector('[data-test="tiktok-arrived"]')).toBeNull()
    expect(root.querySelector<HTMLInputElement>('[data-test="shopee-shop"] input')!.value).toBe('88')
    const { useShopeeConfig } = await import('../stores/shopeeConfig')
    await useShopeeConfig().unlock('pw')
    await settle()
    root.querySelector<HTMLButtonElement>('[data-test="shopee-connect"]')!.click()
    await settle()
    const sent = calls.find((c) => c.path === '/admin/shopee-config/exchange')!
    expect(sent.body).toEqual({ code: 'SHCODE', shop_id: 88 })
    expect(sent.headers).toEqual({ 'X-Config-Token': 'CFG' })
  })

  it('a pasted Shopee address brings its shop; a shop that is not a number blocks Connect', async () => {
    const { root } = await mount('/dev/marketplaces')
    const { useShopeeConfig } = await import('../stores/shopeeConfig')
    await useShopeeConfig().unlock('pw')
    await settle()
    type(root, 'shopee-address', 'https://ops.example/console/dev/marketplaces?code=PASTED&shop_id=4242')
    await settle()
    expect(root.querySelector<HTMLInputElement>('[data-test="shopee-shop"] input')!.value).toBe('4242')
    const connect = root.querySelector<HTMLButtonElement>('[data-test="shopee-connect"]')!
    expect(connect.disabled).toBe(false)
    type(root, 'shopee-shop', '42a')
    await settle()
    expect(connect.disabled).toBe(true)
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
