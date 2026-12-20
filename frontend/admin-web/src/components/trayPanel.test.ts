import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref, type App } from 'vue'

/**
 * The console's tray (docs/UX.md §1.1): on a phone it covers everything under the app bar and
 * owns the title row and the ✕; on a desktop it is a drawer on the right.
 */
let app: App | undefined
let host: HTMLElement | undefined
afterEach(() => {
  app?.unmount()
  host?.remove()
  vi.unstubAllGlobals()
})
const settle = async () => {
  for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}
function width(mobile: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: mobile, media: q, addEventListener: () => {}, removeEventListener: () => {} }))
}

async function mountTray() {
  const TrayPanel = (await import('./TrayPanel.vue')).default
  const show = ref(true)
  const closed: number[] = []
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(
    defineComponent({
      render: () =>
        h(TrayPanel, { show: show.value, onClose: () => { closed.push(1); show.value = false } }, { title: () => h('span', 'Title X'), default: () => h('p', { class: 'view' }, 'The view') }),
    }),
  )
  app.mount(host)
  await settle()
  return { show, closed }
}

describe('tray', () => {
  it('phone: under the app bar, the view inside it, its ✕ closes it', async () => {
    width(true)
    const { closed } = await mountTray()
    const tray = document.querySelector<HTMLElement>('[data-test="tray"]')!
    expect(tray.classList.contains('oc-tray')).toBe(true)
    expect(tray.querySelector('.oc-tray-head')!.textContent).toContain('Title X')
    expect(tray.querySelector('.oc-tray-body .view')).not.toBeNull()
    expect(tray.textContent).not.toMatch(/Larger|Perbesar|Smaller|Perkecil/)
    ;(tray.querySelector('[data-test="tray-close"]') as HTMLElement).click()
    await settle()
    expect(closed).toEqual([1])
    expect(document.querySelector('[data-test="tray"]')).toBeNull()
  })

  it('phone: the app bar stays visible (the tray starts below it)', async () => {
    width(true)
    await mountTray()
    expect(document.querySelector<HTMLElement>('[data-test="tray"]')!.style.top).toBe('var(--oc-bar-h)')
  })

  it('desktop: a drawer on the right with the title', async () => {
    width(false)
    await mountTray()
    expect(document.querySelector('.oc-tray')).toBeNull()
    const drawer = document.querySelector('.n-drawer')!
    expect(drawer.textContent).toContain('Title X')
    expect(drawer.textContent).toContain('The view')
  })

  it('one title style on both: the title sits in .oc-tray-title (CODE_RULES §2.4)', async () => {
    for (const mobile of [true, false]) {
      width(mobile)
      await mountTray()
      expect(document.querySelector('.oc-tray-title')?.textContent, mobile ? 'phone' : 'desktop').toBe('Title X')
      app?.unmount()
      host?.remove()
    }
  })
})
