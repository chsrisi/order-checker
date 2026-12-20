import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App as VueApp } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { DEFAULT_SIZE, readSize, saveSize, SIZE_KEY } from './size'
import { cssTokens, naiveOverrides } from './tokens'

/**
 * Console size (T19.4; CONSOLE_COMPACT_DELTA rounds 1 and 3): everything at one factor, 80 % by
 * default (what the operations monitor needed), switchable like the theme.
 */
vi.mock('../api', () => ({ api: () => ({ get: async () => [] }) }))

afterEach(() => localStorage.clear())

describe('the size setting', () => {
  it('is Small (80 %) until chosen, kept per browser, and an unknown value reads as the default', () => {
    expect(readSize()).toBe(80)
    saveSize(100)
    expect(localStorage.getItem(SIZE_KEY)).toBe('100')
    expect(readSize()).toBe(100)
    saveSize(DEFAULT_SIZE) // the default is not stored
    expect(localStorage.getItem(SIZE_KEY)).toBeNull()
    localStorage.setItem(SIZE_KEY, '70') // a choice that no longer exists (delta round 4)
    expect(readSize()).toBe(80)
  })

  it('is Medium (90 %) on a phone until chosen', () => {
    const phone = (q: string) => ({ matches: q.includes('max-width: 767px'), media: q, addEventListener: () => {}, removeEventListener: () => {} })
    vi.stubGlobal('matchMedia', phone)
    try {
      expect(readSize()).toBe(90)
      saveSize(90) // the phone's default is not stored either
      expect(localStorage.getItem(SIZE_KEY)).toBeNull()
      saveSize(80) // a desktop's default, chosen on a phone, is
      expect(localStorage.getItem(SIZE_KEY)).toBe('80')
      expect(readSize()).toBe(80)
    } finally {
      vi.unstubAllGlobals()
    }
  })
})

describe('size tokens', () => {
  it('scales every Naive UI size, text with its fraction, and nothing else', () => {
    const o = naiveOverrides(0.8) as Record<string, Record<string, string>>
    expect(o.common!.fontSize).toBe('11.2px')
    expect(o.common!.heightMedium).toBe('27px')
    expect(o.Menu!.itemHeight).toBe('34px')
    expect(o.Tabs!.tabPaddingMediumLine).toBe('8px 0')
    expect(o.Alert!.iconMargin).toBe('9px 6px 0 10px')
    expect(o.DataTable!.thPaddingSmall).toBe('6px')
    // colours and radii are not sizes to scale; the same overrides serve both themes
    for (const vars of Object.values(o)) {
      for (const [key, value] of Object.entries(vars)) {
        expect(key, key).not.toMatch(/color|borderRadius/i)
        expect(value, key).toMatch(/px/)
      }
    }
  })

  it("is nothing at 100 %: Naive's own sizes", () => {
    expect(naiveOverrides(1)).toBeNull()
  })

  it("gives the console's own sizes as CSS variables", () => {
    expect(cssTokens(0.8)).toMatchObject({ '--oc-bar-h': '38px', '--oc-side-w': '168px', '--oc-pad': '16px', '--oc-font': '11.2px', '--oc-font-note': '10.4px' })
    expect(cssTokens(1)).toMatchObject({ '--oc-bar-h': '48px', '--oc-side-w': '210px', '--oc-pad': '20px' })
  })
})

describe('App', () => {
  let app: VueApp | undefined
  afterEach(() => app?.unmount())

  it('applies the chosen size to the whole page, and a change applies at once', async () => {
    const App = (await import('../App.vue')).default
    const { useSize } = await import('./size')
    setActivePinia(createPinia())
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
    const host = document.createElement('div')
    document.body.append(host)
    app = createApp(defineComponent({ render: () => h(App) }))
    app.use(router).use(createPinia()).mount(host)
    await nextTick()
    const root = document.documentElement.style
    expect(root.getPropertyValue('--oc-bar-h')).toBe('38px')
    useSize().setSize(100)
    await nextTick()
    expect(root.getPropertyValue('--oc-bar-h')).toBe('48px')
    expect(localStorage.getItem(SIZE_KEY)).toBe('100')
    useSize().setSize(80)
    await nextTick()
    host.remove()
  })
})
