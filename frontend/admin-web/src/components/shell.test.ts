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
vi.mock('../api', () => ({ api: () => ({ get: async () => [], post: async () => ({ token: 't' }) }) }))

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

async function mount(component: object, setup?: () => void) {
  const pinia = createPinia()
  setActivePinia(pinia)
  setup?.()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/orders', name: 'orders', component: { render: () => null }, meta: { titleKey: 'nav.orders' } }],
  })
  await router.push('/orders')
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
