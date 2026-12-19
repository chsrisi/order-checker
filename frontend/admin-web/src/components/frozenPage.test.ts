import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import FrozenPage from './FrozenPage.vue'

/**
 * Frozen lists (docs/UX.md §1.3): every console page with a list keeps its header and footer in
 * place and scrolls only the list. Desktop: the page fills the window and scrolls inside;
 * phone: the header and footer stick.
 */
let host: HTMLElement
let app: App
afterEach(() => {
  app.unmount()
  host.remove()
})

function width(mobile: boolean) {
  window.matchMedia = ((query: string) => ({ matches: mobile, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
}

async function mount(props: { nested?: boolean } = {}, top = 100) {
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(
    defineComponent({
      render: () =>
        h(FrozenPage, props, {
          header: () => h('div', { id: 'toolbar' }, 'toolbar'),
          default: () => h('div', { id: 'rows' }, 'rows'),
          footer: () => h('button', { id: 'more' }, 'more'),
        }),
    }),
  )
  app.mount(host)
  const page = host.querySelector<HTMLElement>('[data-testid="frozen-page"]')!
  page.getBoundingClientRect = () => ({ top }) as DOMRect
  window.dispatchEvent(new Event('resize'))
  await nextTick()
  await nextTick()
  return page
}

describe('FrozenPage', () => {
  it('desktop: ends at the bottom of the window; header, list and footer in their own parts', async () => {
    width(false)
    Object.defineProperty(window, 'innerHeight', { value: 800, configurable: true })
    const page = await mount()
    expect(page.classList.contains('fill')).toBe(true)
    expect(page.style.height).toBe(`${800 - 100 - 20}px`)
    expect(page.querySelector(':scope > .frozen-head #toolbar')).not.toBeNull()
    expect(page.querySelector(':scope > .frozen-body #rows')).not.toBeNull()
    expect(page.querySelector(':scope > .frozen-foot #more')).not.toBeNull()
  })

  it('desktop, nested in a filling page: takes its parent height, measures nothing', async () => {
    width(false)
    const page = await mount({ nested: true })
    expect(page.classList.contains('fill')).toBe(true)
    expect(page.classList.contains('nested')).toBe(true)
    expect(page.style.height).toBe('')
  })

  it('phone: the page scrolls, header and footer stick', async () => {
    width(true)
    const page = await mount()
    expect(page.classList.contains('sticky')).toBe(true)
    expect(page.classList.contains('fill')).toBe(false)
    expect(page.style.height).toBe('')
    expect(page.querySelector(':scope > .frozen-head')).not.toBeNull()
    expect(page.querySelector(':scope > .frozen-foot')).not.toBeNull()
  })
})
