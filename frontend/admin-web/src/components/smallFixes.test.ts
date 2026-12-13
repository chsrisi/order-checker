import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

/**
 * T19.1 (CONSOLE_COMPACT_DELTA rounds 1–2): the sidebar scrolls, the TikTok Shop mark is
 * black / white, no text says Tokopedia isn't integrated, and *Sync orders* syncs both
 * connections and says what each did.
 */
const posts: string[] = []
let syncAnswer: Record<string, unknown> = {}
vi.mock('../api', () => ({
  api: () => ({
    get: async () => [],
    post: async (path: string) => {
      posts.push(path)
      return syncAnswer
    },
  }),
}))

let host: HTMLElement | undefined
let app: App | undefined
afterEach(() => {
  app?.unmount()
  host?.remove()
  localStorage.clear()
})

describe('TikTok Shop mark', () => {
  async function color(theme: 'light' | 'dark') {
    localStorage.setItem('oc.console.theme', theme)
    vi.resetModules() // the theme mode is read once per module load
    const Mark = (await import('./orders/MarketplaceMark.vue')).default
    host = document.createElement('div')
    document.body.append(host)
    app = createApp(defineComponent({ render: () => h(Mark, { platform: 'tiktok_shop' }) }))
    app.mount(host)
    await nextTick()
    return host.querySelector<HTMLElement>('[data-test="mark-tiktok_shop"]')!.getAttribute('style') ?? ''
  }

  it('is black in the light theme', async () => {
    expect(await color('light')).toMatch(/--n-text-color:\s*#000\b/)
  })

  it('is white in the dark theme, where black would not show', async () => {
    expect(await color('dark')).toMatch(/--n-text-color:\s*#fff\b/)
  })
})

describe('Tokopedia texts', () => {
  it('no console text says Tokopedia packages are unmatched for lack of an integration', async () => {
    const { en } = await import('../i18n/en')
    const { id } = await import('../i18n/id')
    for (const dict of [en, id] as Record<string, unknown>[]) {
      const all = JSON.stringify(dict)
      expect(all).not.toMatch(/Tokopedia package|no integration yet|paket Tokopedia|belum terintegrasi/i)
    }
  })
})

describe('Sidebar', () => {
  it('keeps the menu from shrinking, so the sidebar scrolls instead of clipping it', () => {
    const shell = readFileSync(resolve(__dirname, 'AppShell.vue'), 'utf8')
    expect(shell.match(/class="nav-menu"/g)?.length).toBe(2) // sidebar and phone drawer
    expect(shell).toMatch(/\.nav-menu\s*\{\s*flex-shrink:\s*0;/)
  })
})

describe('Sync orders', () => {
  it('asks the console endpoint (both connections), and keeps the list when Shopee failed', async () => {
    setActivePinia(createPinia())
    const { useOrders } = await import('../stores/orders')
    const store = useOrders()
    syncAnswer = { shopee: 'ok', tiktok: 'ok', orders: [{ order_sn: 'A' }] }
    await store.sync()
    expect(posts.at(-1)).toBe('/admin/orders/sync')
    expect(store.orders.map((o) => o.order_sn)).toEqual(['A'])
    syncAnswer = { shopee: 'failed', shopee_error: 'shopee_fetch_failed', tiktok: 'ok', orders: [] }
    await store.sync()
    expect(store.orders.map((o) => o.order_sn)).toEqual(['A'])
  })

  it('says what each connection did, and how bad it is', async () => {
    const { useLanguage } = await import('../i18n')
    useLanguage().lang.value = 'en' // the mark tests reloaded the modules (Indonesian by default)
    const { syncMessage } = await import('../lib/orders')
    const say = (shopee: 'ok' | 'failed', tiktok: string, shopee_error: string | null = null) =>
      syncMessage({ shopee, tiktok, shopee_error, orders: [] } as never)
    expect(say('ok', 'ok')).toEqual({ type: 'success', text: 'Shopee synced · TikTok Shop / Tokopedia synced' })
    expect(say('ok', 'recent').text).toContain('less than 30 seconds ago')
    expect(say('ok', 'off').text).toContain('sync is off')
    expect(say('ok', 'running').text).toContain('syncing right now')
    expect(say('ok', 'shadow').text).toContain('shadow mode')
    expect(say('ok', 'failed')).toEqual({ type: 'warning', text: 'Shopee synced · TikTok Shop / Tokopedia failed (tiktok.sync.failed in the log)' })
    expect(say('failed', 'ok', 'shopee_reauth_required')).toEqual({
      type: 'error',
      text: 'Shopee failed: The Shopee tokens are no longer valid. Update them in Settings. · TikTok Shop / Tokopedia synced',
    })
    expect(say('failed', 'ok', 'shopee_fetch_failed').text).toContain('Shopee did not answer')
  })
})
