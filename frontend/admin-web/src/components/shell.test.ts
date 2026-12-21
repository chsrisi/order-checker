/* eslint-disable vue/one-component-per-file -- test hosts and stub routes */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { NDialogProvider, NMessageProvider } from 'naive-ui'

/**
 * T19.4: the shell at the size tokens. *Size* sits beside *Theme* in the account menu, the page
 * title is in the top bar on the desktop too (pages drop their own title rows), and the banners
 * are one line until asked for more.
 */
const handoff = vi.hoisted(() => ({ available: false }))
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => (path === '/auth/handoff' ? { available: handoff.available } : []),
    post: async () => ({ token: 't' }),
  }),
}))

let host: HTMLElement | undefined
let app: App | undefined
afterEach(() => {
  app?.unmount()
  host?.remove()
  document.body.innerHTML = ''
  localStorage.clear()
})
const settle = async () => {
  for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}
function width(mobile: boolean) {
  window.matchMedia = ((query: string) => ({ matches: mobile, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
}

async function mount(component: object, setup?: () => void, path = '/orders') {
  const pinia = createPinia()
  setActivePinia(pinia)
  setup?.()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/orders', name: 'orders', component: { render: () => null }, meta: { titleKey: 'nav.orders' } },
      { path: '/', name: 'dashboard', component: { render: () => null }, meta: { titleKey: 'nav.dashboard' } },
      { path: '/:rest(.*)*', component: { render: () => null } },
    ],
  })
  await router.push(path)
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(component))) }))
  app.use(pinia).use(router).mount(host)
  await settle()
  return host
}

describe('AppShell', () => {
  it('desktop: the page title is in the top bar', async () => {
    width(false)
    const root = await mount((await import('./AppShell.vue')).default)
    expect(root.querySelector('[data-test="page-title"]')?.textContent).toBe('Orders')
  })

  it("desktop: the app switcher lights the page's app and draws its strip (T19.7)", async () => {
    width(false)
    const root = await mount((await import('./AppShell.vue')).default)
    const tiles = ['oc', 'wms', 'crm', 'admin'].map((k) => root.querySelector(`[data-test="app-${k}"]`)!)
    expect(tiles.map((el) => el.classList.contains('on'))).toEqual([true, false, false, false])
    expect(tiles[0]!.textContent).toContain('Order Checker')
    expect(root.querySelector('.header')?.getAttribute('data-app')).toBe('oc')
    // a tile leads to its app's overview (step 20)
    expect(tiles[1]!.getAttribute('href')).toBe('/overview/wms')
  })

  it('desktop: on the Dashboard every app is lit and there is no strip', async () => {
    width(false)
    const root = await mount((await import('./AppShell.vue')).default, undefined, '/')
    expect(root.querySelectorAll('[data-test="app-switcher"] .app.on')).toHaveLength(4)
    expect(root.querySelector('.header')?.hasAttribute('data-app')).toBe(false)
  })

  it('phone: the page with its app in brackets; none on the Dashboard', async () => {
    width(true)
    let root = await mount((await import('./AppShell.vue')).default)
    expect(root.querySelector('[data-test="app-switcher"]')).toBeNull()
    expect(root.querySelector('[data-test="page-title"]')?.textContent).toBe('Orders')
    expect(root.querySelector('[data-test="app-crumb"]')?.textContent?.replace(/\s/g, '')).toBe('(OC)')
    app?.unmount()
    host?.remove()
    root = await mount((await import('./AppShell.vue')).default, undefined, '/')
    expect(root.querySelector('[data-test="app-crumb"]')).toBeNull()
  })

  it('the account menu has Size, and choosing one keeps it', async () => {
    width(false)
    const { useSession } = await import('../stores/session')
    const root = await mount((await import('./AppShell.vue')).default, () => {
      useSession().$patch({ accessToken: 'x.eyJzdWIiOiJkZXYxIn0.y' } as never)
    })
    const button = [...root.querySelectorAll<HTMLElement>('.header-right .n-button')].at(-1)!
    button.click()
    await settle()
    const size = [...document.querySelectorAll<HTMLElement>('.n-dropdown-option')].find((o) => o.textContent?.includes('Size'))
    expect(size).toBeTruthy()
    const { sizeMenuOptions } = await import('../lib/size')
    expect(sizeMenuOptions(80).map((o) => o.label)).toEqual(['✓ Small (80 %)', 'Medium (90 %)', 'Large (100 %)'])
    const { useSize } = await import('../lib/size')
    useSize().setSize(90)
    expect(localStorage.getItem('oc.console.size')).toBe('90')
    useSize().setSize(80)
  })
})

describe('Open routers (T24.5)', () => {
  async function accountMenu(mobile = false) {
    width(mobile)
    const { useSession } = await import('../stores/session')
    const root = await mount((await import('./AppShell.vue')).default, () => {
      useSession().$patch({ accessToken: 'x.eyJzdWIiOiJkZXYxIn0.y' } as never)
    })
    ;[...root.querySelectorAll<HTMLElement>('.header-right .n-button')].at(-1)!.click()
    await settle()
    return [...document.querySelectorAll<HTMLElement>('.n-dropdown-option')].map((o) => o.textContent?.trim())
  }

  it('is in the account menu when the server offers it', async () => {
    handoff.available = true
    try {
      const options = await accountMenu()
      expect(options[0]).toBe('Open routers')
    } finally {
      handoff.available = false
    }
  })

  it('is in the account menu on a phone too', async () => {
    handoff.available = true
    try {
      expect(await accountMenu(true)).toContain('Open routers')
    } finally {
      handoff.available = false
    }
  })

  it('is not there otherwise', async () => {
    const options = await accountMenu()
    expect(options).not.toContain('Open routers')
    expect(options).toContain('Log out')
  })
})

describe('banners', () => {
  it('Shopee IP: one line with the IP and Copy; the explanation only on Details', async () => {
    const { useShopeeIp } = await import('../stores/shopeeIp')
    const root = await mount((await import('./ShopeeIpBanner.vue')).default, () => {
      useShopeeIp().status = { ip: '203.0.113.7', undeclared_since: '2026-12-12T09:00:00Z' }
    })
    expect(root.querySelector('[data-test="shopee-ip-banner"]')?.textContent).toContain('203.0.113.7')
    expect(root.querySelector('[data-test="shopee-ip-body"]')).toBeNull()
    root.querySelector<HTMLElement>('[data-test="shopee-ip-details"]')!.click()
    await nextTick()
    expect(root.querySelector('[data-test="shopee-ip-body"]')?.textContent).toContain('IP whitelist')
  })

  it('Orders attention: no title row, the title leads the summary', async () => {
    const { useOrderAttention } = await import('../stores/orderAttention')
    const root = await mount((await import('./orders/OrderAttention.vue')).default)
    // after mount: the component loads on start, and the mocked API answers nothing
    useOrderAttention().data = { issues: [{ source: 'shopee', order_sn: 'A', reason: 'x', stored: true, first_seen: '2026-12-12T09:00:00Z' }], unmapped: [], warnings: [] } as never
    await settle()
    const banner = root.querySelector<HTMLElement>('[data-test="attention-banner"]')!
    expect(banner.querySelector('.n-alert-body__title')).toBeNull()
    expect(banner.textContent).toContain('Orders need attention:')
  })
})

describe('useFillHeight', () => {
  it('leaves the content padding token below the page, not a fixed 20 px', async () => {
    document.documentElement.style.setProperty('--oc-pad', '16px')
    try {
      const { useFillHeight } = await import('../lib/useFillHeight')
      const { ref } = await import('vue')
      let height!: ReturnType<typeof useFillHeight>
      Object.defineProperty(window, 'innerHeight', { value: 750, configurable: true })
      host = document.createElement('div')
      document.body.append(host)
      app = createApp(
        defineComponent({
          setup() {
            const el = ref<HTMLElement | null>(null)
            height = useFillHeight(el, ref(true))
            return () => h('div', { ref: el })
          },
        }),
      )
      app.mount(host)
      ;(host.firstElementChild as HTMLElement).getBoundingClientRect = () => ({ top: 54 }) as DOMRect
      window.dispatchEvent(new Event('resize'))
      await nextTick()
      expect(height.value).toBe(750 - 54 - 16)
    } finally {
      document.documentElement.style.removeProperty('--oc-pad')
    }
  })
})
